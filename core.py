"""Pure logic for the reasoning-toggle plugin: no Hermes imports, no I/O.

The plugin owns the display keys that decide whether every bit of a model's
reasoning is visible on the local surfaces (classic CLI, Ink TUI, Desktop):

    display.show_reasoning                  stream / show reasoning at all
    display.platforms.cli.show_reasoning    local-surface override for the above
    display.reasoning_full                  post-response recap prints every line (not clamped to 10)
    display.sections.thinking               TUI / Desktop thinking panel ("expanded")

ON writes all four so nothing is hidden or clamped ("show every bit").
OFF removes the same keys from config.yaml, so Hermes' own defaults (the
default reasoning display controls, with no override) apply again. The
reasoning effort level is never touched.

`last [N]` prints the full reasoning that Hermes stored for the last N
assistant messages of this session (state.db `reasoning_content`), bypassing
the TUI thinking-block render cap (240 lines / 16,000 chars).
"""

from __future__ import annotations

import time
from collections.abc import Mapping
from typing import Any

SHOW_REASONING = "display.show_reasoning"
LOCAL_SHOW_REASONING = "display.platforms.cli.show_reasoning"
REASONING_FULL = "display.reasoning_full"
THINKING_SECTION = "display.sections.thinking"
EFFORT_KEY = "agent.reasoning_effort"

LOCAL_KEYS = (SHOW_REASONING, LOCAL_SHOW_REASONING, REASONING_FULL, THINKING_SECTION)

# What ON writes. A messaging surface adds its own show_reasoning key.
ON_VALUES: dict[str, Any] = {
    SHOW_REASONING: True,
    LOCAL_SHOW_REASONING: True,
    REASONING_FULL: True,
    THINKING_SECTION: "expanded",
}

# Surfaces that read the local keys: classic CLI ("cli"), Ink TUI ("tui"),
# Desktop ("desktop"), and the gateway's local-turn platform ("local").
LOCAL_SURFACES = frozenset({"", "cli", "tui", "desktop", "local"})

MISSING = object()

STATE_KEY = "toggle"

LAST_DEFAULT = 1
LAST_MAX = 20

USAGE = (
    "Usage: /reasoning-toggle [toggle|on|off|status|last [N]]\n"
    "  on        show every bit of reasoning: force all reasoning display keys on\n"
    "  off       fall back to Hermes defaults: unset those keys, default controls apply\n"
    "  toggle    flip between on and off (no argument does this)\n"
    "  status    show the current state and the display key values\n"
    "  last [N]  print the full stored reasoning of the last N messages (default 1)\n"
    "            in a pager, past the TUI's 240-line / 16,000-char thinking block cap"
)


def parse_last_count(text: str) -> int | None:
    """A count for `last`: blank=1, `all`=max, else 1..LAST_MAX; None when invalid."""
    raw = (text or "").strip().lower()
    if not raw:
        return LAST_DEFAULT
    if raw == "all":
        return LAST_MAX
    if not raw.isdigit():
        return None
    value = int(raw)
    if value < 1:
        return None
    return min(value, LAST_MAX)


def platform_key(platform: str) -> str:
    """The per-platform show_reasoning key for a messaging surface."""
    return f"display.platforms.{(platform or '').strip().lower()}.show_reasoning"


def managed_keys(platform: str = "") -> tuple[str, ...]:
    """Keys the toggle owns for a surface: the four local keys, plus the
    surface's own show_reasoning key when the command comes from a messaging
    platform."""
    surface = (platform or "").strip().lower()
    if surface in LOCAL_SURFACES:
        return LOCAL_KEYS
    return (*LOCAL_KEYS, platform_key(surface))


def get_dotted(doc: Mapping[str, Any], dotted: str) -> Any:
    """The value at a dotted path, or MISSING when any segment is absent."""
    current: Any = doc
    for part in dotted.split("."):
        if not isinstance(current, Mapping) or part not in current:
            return MISSING
        current = current[part]
    return current


def on_patch(keys) -> dict[str, Any]:
    """The set_keys mapping ON writes for the managed keys."""
    return {key: ON_VALUES.get(key, True) for key in keys}


def off_unsets(keys) -> tuple[str, ...]:
    """The unset_keys mapping OFF writes: every managed key, so defaults apply again."""
    return tuple(keys)


def render(value: Any) -> str:
    """A config value as one short status word."""
    if value is MISSING:
        return "unset"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if value is None:
        return "null"
    return str(value)


class ReasoningToggle:
    """The state machine behind /reasoning-toggle.

    state: object with get(key, default) / set(key, value), such as ctx.state.
    read_doc: callable returning the raw config mapping.
    patch: callable(*, set_keys=None, unset_keys=()) that applies one atomic edit.
    """

    def __init__(self, *, state, read_doc, patch, read_reasoning=None) -> None:
        self._state = state
        self._read_doc = read_doc
        self._patch = patch
        self._read_reasoning = read_reasoning

    def _record(self) -> dict[str, Any]:
        record = self._state.get(STATE_KEY)
        return record if isinstance(record, dict) else {}

    def _is_on(self) -> bool:
        return bool(self._record().get("on"))

    def _remember(self, on: bool) -> None:
        self._state.set(STATE_KEY, {"on": bool(on)})

    def handle(self, raw_args: str = "", platform: str = "", session_id: str = "") -> str:
        arg = (raw_args or "").strip().lower()
        first, _, rest = arg.partition(" ")
        if first in {"last", "dump"}:
            return self._last(session_id, rest)
        if arg in {"", "toggle"}:
            return self._turn_off(platform) if self._is_on() else self._turn_on(platform)
        if arg in {"on", "full"}:
            return self._turn_on(platform)
        if arg in {"off", "default", "defaults"}:
            return self._turn_off(platform)
        if arg in {"status", "state"}:
            return self._status(platform)
        if arg in {"help", "-h", "--help", "?"}:
            return USAGE
        return f"reasoning-toggle: unknown argument {arg!r}\n{USAGE}"

    def _last(self, session_id: str, count_arg: str) -> str:
        count = parse_last_count(count_arg)
        if count is None:
            return (
                f"reasoning-toggle: {count_arg.strip()!r} is not a count. "
                f"Usage: /reasoning-toggle last [N]  (1-{LAST_MAX} or all)"
            )
        if self._read_reasoning is None:
            return "reasoning-toggle: stored reasoning is not available here."
        rows = list(self._read_reasoning(session_id or "", count) or [])
        if not rows:
            return "reasoning-toggle: no stored reasoning for this session yet."
        total = len(rows)
        blocks = []
        for index, row in enumerate(rows, 1):
            text = str(row.get("text") or "").rstrip()
            lines = text.count("\n") + 1
            stamp = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(float(row.get("timestamp") or 0)))
            blocks.append(
                f"--- reasoning {index}/{total} - message {row.get('id')} - {stamp} - "
                f"{len(text):,} chars, {lines:,} lines ---\n{text}"
            )
        return "\n\n".join(blocks)

    def _turn_on(self, platform: str) -> str:
        keys = managed_keys(platform)
        already = self._is_on()
        # Always apply the keys: ON is idempotent, so a config somebody edited (or a
        # /reasoning word that flipped one key) while the toggle says ON goes back to full.
        self._patch(set_keys=on_patch(keys), unset_keys=())
        self._remember(True)
        lead = ("already ON - every reasoning display key re-applied" if already
                else "ON - showing every bit of reasoning")
        return (
            f"reasoning-toggle: {lead} "
            "(show_reasoning true, local show_reasoning true, reasoning_full true, "
            "thinking section expanded). The reasoning effort level is not changed. "
            "/reasoning-toggle off falls back to Hermes defaults."
        )

    def _turn_off(self, platform: str) -> str:
        keys = managed_keys(platform)
        # Always clear the keys, even when the saved state already says OFF: a stale
        # ON config whose state was lost must not survive the command.
        self._patch(set_keys={}, unset_keys=off_unsets(keys))
        self._remember(False)
        return (
            "reasoning-toggle: OFF - the reasoning display keys are unset, so the "
            "default reasoning display controls apply."
        )

    def _status(self, platform: str) -> str:
        keys = managed_keys(platform)
        doc = self._read_doc()
        width = max(len(key) for key in keys)
        lines = [f"reasoning-toggle: {'ON' if self._is_on() else 'OFF'}"]
        for key in keys:
            lines.append(f"  {key.ljust(width)}  {render(get_dotted(doc, key))}")
        lines.append(
            f"  {'reasoning effort'.ljust(width)}  {render(get_dotted(doc, EFFORT_KEY))} (not changed by this plugin)"
        )
        return "\n".join(lines)
