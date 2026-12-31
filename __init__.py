"""reasoning-toggle: /reasoning-toggle shows every bit of reasoning, or restores your controls.

    /reasoning-toggle            flip between on and off
    /reasoning-toggle on         show every bit: force every reasoning display key on
    /reasoning-toggle off        fall back to Hermes defaults: unset those keys
    /reasoning-toggle status     show the state and the current key values
    /reasoning-toggle last [N]   print the full stored reasoning of the last N messages

ON/OFF write only display keys, the same ones the built-in /reasoning command
writes: display.show_reasoning, display.platforms.cli.show_reasoning,
display.reasoning_full and display.sections.thinking. The reasoning effort
level is never changed.

`last [N]` reads the reasoning Hermes stored for this session's assistant
messages (state.db reasoning_content) and returns it whole; the TUI opens a
long reply in its pager, which has no 240-line / 16,000-char thinking-block cap.
The read goes through the public persistence reader (open_persistence_reader),
read-only.

This is a legacy register(ctx) plugin because Hermes 1.1.x has no hermes_sdk
call that writes display config; it imports the public hermes_cli.config
module instead.
"""

from __future__ import annotations

from .core import ReasoningToggle

COMMAND = "reasoning-toggle"
DESCRIPTION = (
    "Toggle showing every bit of reasoning (force full display on / fall back to defaults), "
    "and print the full stored reasoning of the last messages with 'last [N]'."
)
ARGS_HINT = "[on|off|status|last [N]]"

# Rows read from the session transcript per `last` call; enough for 20 reasoning
# messages unless a turn is packed with hundreds of tool-result rows.
_LAST_ROW_WINDOW = 600


def _config_io():
    """(read_doc, patch) bound to the active profile's config.yaml."""
    from hermes_cli.config import ConfigStore

    store = ConfigStore.active()

    def read_doc():
        return store.read_unbuffered()

    def patch(*, set_keys=None, unset_keys=()):
        store.patch_keys(set_keys=dict(set_keys or {}), unset_keys=tuple(unset_keys))

    return read_doc, patch


def _read_reasoning(session_id: str, limit: int):
    """The last *limit* stored assistant reasoning texts of a session (oldest first)."""
    if not session_id or limit < 1:
        return []
    from hermes_constants import get_hermes_home
    from persistence.conversation.messages import TranscriptRead
    from persistence_assembly import open_persistence_reader

    with open_persistence_reader(get_hermes_home()) as reader:
        rows = reader.messages.read_transcript(
            session_id, TranscriptRead(limit=_LAST_ROW_WINDOW, latest=True)
        )
    picked = []
    for row in rows:
        if getattr(row, "role", "") != "assistant":
            continue
        text = getattr(row, "reasoning_content", None) or getattr(row, "reasoning", None)
        if text and str(text).strip():
            picked.append({
                "id": getattr(row, "id", None),
                "timestamp": getattr(row, "timestamp", 0) or 0,
                "text": str(text),
            })
    return picked[-limit:]


def _make_handler(state):
    """Build the slash-command handler around one plugin state object."""

    def handle(raw_args: str = "", *, platform: str = "", session_id: str = "") -> str:
        try:
            read_doc, patch = _config_io()
            toggle = ReasoningToggle(
                state=state, read_doc=read_doc, patch=patch, read_reasoning=_read_reasoning
            )
            return toggle.handle(raw_args, platform=platform or "", session_id=session_id or "")
        except Exception as exc:  # a config or store failure must not crash the session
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
