"""Core logic tests for the reasoning-toggle plugin (stdlib only)."""

from __future__ import annotations

import copy
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str):
    spec = importlib.util.spec_from_file_location(
        f"reasoning_toggle_test_{name}", ROOT / f"{name}.py"
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


core = _load("core")


class FakeState:
    def __init__(self, data=None):
        self.data = dict(data or {})

    def get(self, key, default=None):
        return self.data.get(key, default)

    def set(self, key, value):
        self.data[key] = value


class FakeConfig:
    """In-memory stand-in for config.yaml: dotted set/unset on a nested dict."""

    def __init__(self, doc=None):
        self.doc = copy.deepcopy(doc or {})

    def read(self):
        return copy.deepcopy(self.doc)

    def patch(self, *, set_keys=None, unset_keys=()):
        for key, value in (set_keys or {}).items():
            self._set(key, value)
        for key in unset_keys or ():
            self._unset(key)

    def _set(self, key, value):
        parts = key.split(".")
        cur = self.doc
        for part in parts[:-1]:
            nxt = cur.get(part)
            if not isinstance(nxt, dict):
                nxt = {}
                cur[part] = nxt
            cur = nxt
        cur[parts[-1]] = value

    def _unset(self, key):
        parts = key.split(".")
        cur = self.doc
        for part in parts[:-1]:
            nxt = cur.get(part)
            if not isinstance(nxt, dict):
                return
            cur = nxt
        cur.pop(parts[-1], None)


def make(toggle_cls, doc=None, state=None):
    cfg = FakeConfig(doc)
    state = state or FakeState()
    t = toggle_cls(state=state, read_doc=cfg.read, patch=cfg.patch)
    return t, cfg, state


DEFAULT_DOC = {
    "display": {
        "show_reasoning": True,
        "reasoning_full": False,
        "sections": {"thinking": "expanded", "tools": "expanded"},
    },
    "agent": {"reasoning_effort": "ultra"},
}

# The "every bit" config Kevin's profile starts from.
FULL_DOC = {
    "display": {
        "show_reasoning": True,
        "reasoning_full": True,
        "details_mode": "expanded",
        "sections": {"thinking": "expanded", "tools": "expanded", "activity": "expanded"},
    },
    "agent": {"reasoning_effort": "ultra"},
}


def absent(doc, keys):
    return {key: core.get_dotted(doc, key) is core.MISSING for key in keys}


class ToggleTests(unittest.TestCase):
    def test_on_sets_all_four_keys(self):
        t, cfg, state = make(core.ReasoningToggle, DEFAULT_DOC)
        out = t.handle("on")
        self.assertIn("ON", out)
        self.assertIs(cfg.doc["display"]["show_reasoning"], True)
        self.assertIs(cfg.doc["display"]["platforms"]["cli"]["show_reasoning"], True)
        self.assertIs(cfg.doc["display"]["reasoning_full"], True)
        self.assertEqual(cfg.doc["display"]["sections"]["thinking"], "expanded")
        self.assertEqual(state.get("toggle"), {"on": True})

    def test_off_unsets_the_managed_keys(self):
        t, cfg, state = make(core.ReasoningToggle, FULL_DOC)
        t.handle("on")
        out = t.handle("off")
        self.assertIn("OFF", out)
        self.assertTrue(all(absent(cfg.doc, core.LOCAL_KEYS).values()))
        self.assertEqual(state.get("toggle"), {"on": False})

    def test_toggle_round_trip_twice(self):
        t, cfg, state = make(core.ReasoningToggle, DEFAULT_DOC)
        self.assertIn("ON", t.handle(""))
        self.assertTrue(cfg.doc["display"]["reasoning_full"])
        self.assertIn("OFF", t.handle(""))
        self.assertTrue(all(absent(cfg.doc, core.LOCAL_KEYS).values()))
        self.assertIn("ON", t.handle("toggle"))
        self.assertIn("OFF", t.handle("toggle"))
        self.assertTrue(all(absent(cfg.doc, core.LOCAL_KEYS).values()))
        self.assertFalse(state.get("toggle")["on"])

    def test_off_clears_stale_on_config_when_state_is_lost(self):
        # ON keys written, plugin state wiped: `off` must still clean them up.
        t, cfg, _ = make(core.ReasoningToggle, FULL_DOC)
        self.assertIs(cfg.doc["display"]["reasoning_full"], True)
        out = t.handle("off")
        self.assertIn("OFF", out)
        self.assertTrue(all(absent(cfg.doc, core.LOCAL_KEYS).values()))

    def test_on_while_on_reapplies_drifted_keys(self):
        t, cfg, state = make(core.ReasoningToggle, DEFAULT_DOC)
        t.handle("on")
        # somebody flips a key with /reasoning clamp while the toggle says ON
        cfg.doc["display"]["reasoning_full"] = False
        out = t.handle("on")
        self.assertIn("already ON", out)
        self.assertIs(cfg.doc["display"]["reasoning_full"], True)
        self.assertIs(cfg.doc["display"]["platforms"]["cli"]["show_reasoning"], True)
        self.assertEqual(state.get("toggle"), {"on": True})

    def test_effort_and_other_keys_untouched(self):
        t, cfg, _ = make(core.ReasoningToggle, FULL_DOC)
        t.handle("on")
        self.assertEqual(cfg.doc["agent"]["reasoning_effort"], "ultra")
        self.assertEqual(cfg.doc["display"]["details_mode"], "expanded")
        self.assertEqual(cfg.doc["display"]["sections"]["tools"], "expanded")
        t.handle("off")
        self.assertEqual(cfg.doc["agent"]["reasoning_effort"], "ultra")
        self.assertEqual(cfg.doc["display"]["details_mode"], "expanded")
        self.assertEqual(cfg.doc["display"]["sections"]["tools"], "expanded")

    def test_status_reports_state_and_values(self):
        t, cfg, _ = make(core.ReasoningToggle, DEFAULT_DOC)
        before = t.handle("status")
        self.assertIn("OFF", before)
        self.assertIn("display.reasoning_full", before)
        self.assertIn("false", before)
        self.assertIn("ultra", before)
        t.handle("on")
        after = t.handle("status")
        self.assertIn("ON", after)
        self.assertIn("true", after)
        t.handle("off")
        self.assertIn("unset", t.handle("status"))

    def test_unknown_argument_prints_usage(self):
        t, cfg, _ = make(core.ReasoningToggle, DEFAULT_DOC)
        out = t.handle("wat")
        self.assertIn("unknown argument", out)
        self.assertIn("Usage:", out)
        self.assertEqual(cfg.doc, DEFAULT_DOC)

    def test_help_prints_usage(self):
        t, cfg, _ = make(core.ReasoningToggle, DEFAULT_DOC)
        self.assertIn("Usage:", t.handle("help"))

    def test_local_platform_names_use_the_local_key_set(self):
        for surface in ("", "cli", "tui", "desktop", "local"):
            self.assertEqual(core.managed_keys(surface), core.LOCAL_KEYS)
        self.assertNotEqual(core.managed_keys("telegram"), core.LOCAL_KEYS)

    def test_messaging_platform_sets_and_unsets_its_own_key(self):
        t, cfg, _ = make(core.ReasoningToggle, DEFAULT_DOC)
        keys = core.managed_keys("telegram")
        self.assertIn(core.platform_key("telegram"), keys)
        t.handle("on", platform="telegram")
        self.assertIs(cfg.doc["display"]["platforms"]["telegram"]["show_reasoning"], True)
        t.handle("off", platform="telegram")
        self.assertTrue(all(absent(cfg.doc, keys).values()))

    def test_patch_failure_leaves_state_unchanged(self):
        state = FakeState()

        def boom(**_kwargs):
            raise RuntimeError("config locked")

        t = core.ReasoningToggle(state=state, read_doc=lambda: copy.deepcopy(DEFAULT_DOC), patch=boom)
        with self.assertRaises(RuntimeError):
            t.handle("on")
        self.assertNotIn("toggle", state.data)


class LastTests(unittest.TestCase):
    @staticmethod
    def _toggle(reader):
        return core.ReasoningToggle(
            state=FakeState(), read_doc=lambda: {}, patch=lambda **_k: None, read_reasoning=reader
        )

    def test_last_prints_full_stored_reasoning(self):
        text = "\n".join(f"line {i:04d} of the thinking block" for i in range(1, 501))
        calls = []

        def reader(session_id, limit):
            calls.append((session_id, limit))
            return [{"id": 42, "timestamp": 1767225600.0, "text": text}]

        out = self._toggle(reader).handle("last", session_id="local-abc")
        self.assertEqual(calls, [("local-abc", 1)])
        self.assertIn("line 0001", out)
        self.assertIn("line 0500", out)  # nothing is clipped at 240 lines
        self.assertIn("500 lines", out)
        self.assertIn("message 42", out)

    def test_last_counts_default_clamp_and_all(self):
        seen = []

        def reader(session_id, limit):
            seen.append(limit)
            return []

        toggle = self._toggle(reader)
        for arg in ("last", "last 5", "last 999", "last all", "dump 2"):
            toggle.handle(arg, session_id="s")
        self.assertEqual(seen, [1, 5, 20, 20, 2])

    def test_last_invalid_count_reports_usage(self):
        out = self._toggle(lambda s, n: []).handle("last nope")
        self.assertIn("not a count", out)

    def test_last_without_rows(self):
        out = self._toggle(lambda s, n: []).handle("last", session_id="s")
        self.assertIn("no stored reasoning", out)

    def test_last_without_reader(self):
        toggle = core.ReasoningToggle(state=FakeState(), read_doc=lambda: {}, patch=lambda **_k: None)
        self.assertIn("not available", toggle.handle("last"))


class RegisterTests(unittest.TestCase):
    def test_register_registers_the_command(self):
        spec = importlib.util.spec_from_file_location(
            "reasoning_toggle_plugin", ROOT / "__init__.py",
            submodule_search_locations=[str(ROOT)],
        )
        plugin = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = plugin
        spec.loader.exec_module(plugin)

        calls = []

        class Ctx:
            state = FakeState()

            def register_command(self, name, **kwargs):
                calls.append((name, kwargs))

        plugin.register(Ctx())
        self.assertEqual(calls[0][0], "reasoning-toggle")
        self.assertIn("handler", calls[0][1])
        self.assertEqual(calls[0][1]["args_hint"], "[on|off|status|last [N]]")
        self.assertTrue(callable(calls[0][1]["handler"]))

    def test_handler_swallows_config_errors(self):
        spec = importlib.util.spec_from_file_location(
            "reasoning_toggle_plugin2", ROOT / "__init__.py",
            submodule_search_locations=[str(ROOT)],
        )
        plugin = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = plugin
        spec.loader.exec_module(plugin)
        handler = plugin._make_handler(FakeState())
        original = plugin._config_io

        def boom(*_args, **_kwargs):
            raise OSError("disk gone")

        plugin._config_io = boom
        try:
            reply = handler("on")
        finally:
            plugin._config_io = original
        self.assertIn("OSError", reply)
        self.assertIn("disk gone", reply)


if __name__ == "__main__":
    unittest.main()
