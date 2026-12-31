# hermes-reasoning-toggle

A Hermes Agent plugin that adds one slash command:

```
/reasoning-toggle [toggle|on|off|status]
```

- **`on`**: show every bit of reasoning. Forces all four reasoning display keys on.
- **`off`**: fall back to Hermes' default controls. Unsets those same keys so the
  built-in defaults (and any `/reasoning` setting you make later) apply again.
- **no argument / `toggle`**: flip between the two.
- **`status`**: print the current state, the display keys, and the reasoning effort
  level (which this plugin never changes).

It never changes `agent.reasoning_effort`, tools, or any other config key.

## Why four keys

Hermes already ships `/reasoning show|hide|full|clamp`. Those words touch
different keys for different surfaces, so "show me everything" is spread across:

| Config key | Surface | ON value | Hermes default |
| --- | --- | --- | --- |
| `display.show_reasoning` | TUI, Desktop, gateway default | `true` | `true` |
| `display.platforms.cli.show_reasoning` | classic CLI, Desktop local overlay | `true` | unset |
| `display.reasoning_full` | classic CLI recap box (10 lines vs all) | `true` | `false` |
| `display.sections.thinking` | TUI / Desktop thinking panel | `expanded` | unset |

`/reasoning-toggle on` sets all four in one atomic config write.
`/reasoning-toggle off` unsets all four, which is exactly "falling back to the
default controls": Hermes' own defaults apply with no override left behind.

If the command is run from a messaging platform (Telegram, Discord, Slack, ...),
the plugin also sets and clears `display.platforms.<platform>.show_reasoning`.

## Install

From GitHub (public repo, no catalog entry):

```bash
hermes plugins install KevinOBytes/hermes-reasoning-toggle --enable
```

Or copy/symlink the directory into your plugin folder by hand:

```bash
git clone https://github.com/KevinOBytes/hermes-reasoning-toggle \
  ~/Projects/hermes-reasoning-toggle
ln -s ~/Projects/hermes-reasoning-toggle ~/.hermes/plugins/reasoning-toggle
hermes plugins enable reasoning-toggle
```

Check it loaded:

```bash
hermes plugins list | grep reasoning-toggle
hermes chat -q "/reasoning-toggle status"
```

## Usage

```
/reasoning-toggle            # flip
/reasoning-toggle on         # every bit of reasoning
/reasoning-toggle off        # back to Hermes defaults
/reasoning-toggle status
```

`on` is idempotent: running it while already ON re-applies all four keys, so a
key you changed by hand (or with `/reasoning clamp`) goes back to full. `off`
is idempotent too: it always unsets the keys.

Example status output:

```
reasoning-toggle: ON
  display.show_reasoning                true
  display.platforms.cli.show_reasoning  true
  display.reasoning_full                true
  display.sections.thinking             expanded
  reasoning effort                      ultra (not changed by this plugin)
```

## Showing more than 240 lines (`last`)

The TUI renders one thinking block up to 240 lines / 16,000 characters
(`LIVE_RENDER_MAX_LINES` / `LIVE_RENDER_MAX_CHARS` in
`ui-tui/src/config/limits.ts`, compiled into the TUI bundle; no config key
changes them), and it keeps only the last 60,000 characters of a long reasoning
turn in memory. Hermes does store the whole reasoning in `state.db`
(`messages.reasoning_content`), so the command can print it past the cap:

```
/reasoning-toggle last        # full reasoning of the latest assistant message
/reasoning-toggle last 3      # last three messages that have reasoning
/reasoning-toggle last all    # up to 20 messages
```

The reply is a normal command output, so a long one opens in the TUI pager,
which has no line cap. The read is read-only over the public persistence
reader. The only way to make the thinking block itself show more than 240
lines is a local patch of the TUI constants plus a TUI rebuild (core code, not
a plugin).

## Timing and surfaces

- The Ink TUI, Desktop and the classic CLI read the config file. The TUI
  re-reads it on its config poll (about every 5 seconds), so a toggle shows up
  within a few seconds; a `hermes` CLI process reads the display keys at
  startup, so the change lands on the next launch (or run `/reasoning show` /
  `/reasoning full` in the current one).
- A live TUI session that ran `/reasoning hide` keeps its per-session
  `show_reasoning` flag until `/reasoning show` or a new session; the plugin
  writes config, not another client's in-memory session state.
- `off` unsets keys you may have set yourself with `/reasoning full` or
  `/verbose details`. That is intentional: the off state is Hermes' default
  display, not "the values I had before". Run `on` to force everything again.

## Compatibility

- Requires Hermes Agent `>= 1.1.0` (checked by `requires_hermes`).
- A legacy `register(ctx)` plugin: it imports the public `hermes_cli.config`
  module (`ConfigStore`) to read and patch config. Hermes 1.1.x has no
  `hermes_sdk` call that writes display config, so an SDK-only plugin cannot do
  this yet. That also means it is not eligible for the Hermes plugin catalog as
  written.
- Manifest version 2, no tools, no hooks, no middleware, no network, no
  dependencies, no environment variables.

## Security

The command only reads and writes the display keys listed above, through
`ConfigStore.patch_keys` (one atomic, comment-preserving write; managed or
locked keys are refused by Hermes and the refusal is shown to the user). It
registers nothing that the model can call.

## Tests

```bash
hermes --run-module unittest discover -s tests      # 14 tests
hermes plugins validate .                            # admission checks
hermes plugins doctor --ci .                         # discovery/import/register
```

## License

MIT. See [LICENSE](LICENSE).
