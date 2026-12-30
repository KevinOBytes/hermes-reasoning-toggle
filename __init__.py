"""reasoning-toggle: /reasoning-toggle shows every bit of reasoning, or restores your controls.

    /reasoning-toggle            flip between on and off
    /reasoning-toggle on         show every bit: force every reasoning display key on
    /reasoning-toggle off        fall back to Hermes defaults: unset those keys
    /reasoning-toggle status     show the state and the current key values

Only display keys are written, the same ones the built-in /reasoning command
writes: display.show_reasoning, display.platforms.cli.show_reasoning,
display.reasoning_full and display.sections.thinking. The reasoning effort
level is never changed.

This is a legacy register(ctx) plugin because Hermes 1.1.x has no hermes_sdk
call that writes display config; it imports the public hermes_cli.config
module instead.
"""

from __future__ import annotations

from .core import ReasoningToggle

COMMAND = "reasoning-toggle"
DESCRIPTION = (
    "Toggle showing every bit of reasoning: force the full reasoning display on, "
    "or fall back to Hermes' default reasoning display controls."
)
ARGS_HINT = "[on|off|status]"


def _config_io():
    """(read_doc, patch) bound to the active profile's config.yaml."""
    from hermes_cli.config import ConfigStore

    store = ConfigStore.active()

    def read_doc():
        return store.read_unbuffered()

    def patch(*, set_keys=None, unset_keys=()):
        store.patch_keys(set_keys=dict(set_keys or {}), unset_keys=tuple(unset_keys))

    return read_doc, patch


def _make_handler(state):
    """Build the slash-command handler around one plugin state object."""

    def handle(raw_args: str = "", *, platform: str = "") -> str:
        try:
            read_doc, patch = _config_io()
            toggle = ReasoningToggle(state=state, read_doc=read_doc, patch=patch)
            return toggle.handle(raw_args, platform=platform or "")
        except Exception as exc:  # a config failure must not crash the session
            return f"reasoning-toggle: {type(exc).__name__}: {exc}"

    return handle


def register(ctx) -> None:
    """Register /reasoning-toggle. No filesystem I/O at registration."""
    ctx.register_command(
        COMMAND,
        handler=_make_handler(ctx.state),
        description=DESCRIPTION,
        args_hint=ARGS_HINT,
    )
