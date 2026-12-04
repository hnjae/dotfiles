# cc-style

An OpenCode V2 TUI plugin that shows what the current session is doing on one line above the prompt: the running tool, thinking state, or subagent it is waiting for, plus elapsed time and output tokens.

It is TUI-only. OpenCode Desktop does not load it, and it has no server part.

## What it shows

While a session runs:

```text
✻ Running npm test… (12s · ↓ 1.2k)
```

The label follows the last assistant part:

- a running tool (`Reading app.ts`, `Searching for TODO`, `Running npm test`)
- `Thinking` while reasoning streams
- `Writing` while text streams
- `Waiting for agent: <title>` while a child session runs
- `Working` otherwise

The line disappears when the session goes idle.

## Install

Add the plugin to `~/.config/opencode/cli.json`, not `opencode.json(c)`:

```jsonc
{
  "plugins": ["./plugins/cc-style"]
}
```

The plugin lives at `~/.config/opencode/plugins/cc-style/` and exports only `./tui`, so OpenCode loads it in the terminal UI and leaves it unloaded in Desktop.

## Options

Pass the object form in `cli.json` to set the first-run defaults:

```jsonc
{
  "plugins": [
    {
      "package": "./plugins/cc-style",
      "options": { "activity": true, "animate": true, "tokens": true }
    }
  ]
}
```

| Option | Default | Effect |
| ---------- | ------- | ------------------------------------------------ |
| `activity` | `true` | Show the line while the session runs |
| `animate` | `true` | Cycle the spinner glyph |
| `tokens` | `true` | Append cumulative output tokens from the session |

The first run copies these values into `context.storage.store`; later `/cc-style` changes persist there.

## Commands

| Command | Effect |
| ----------------------------------------------- | ---------------------------- |
| `/cc-style on`, `/cc-style off` | Toggle the activity line |
| `/cc-style animate on`, `/cc-style animate off` | Toggle the spinner animation |
| `/cc-style tokens on`, `/cc-style tokens off` | Toggle output tokens |
| `/cc-style status` | Show the current settings |
| `/cc-style help` | Show help |

The command is also available in the command palette as `cc-style settings`. It has no default keybind.

## What it cannot do

OpenCode's TUI plugin API has no tool-call renderer. Tool grouping, diffs, thinking rows, and the prompt body are host-rendered, so this plugin does not restyle them. The activity line only uses documented slots, data, keymap, storage, and theme APIs; it never walks or patches host renderables.

The upstream tool renderer proposal is [PR #64669](https://github.com/anomalyco/opencode/pull/64669). Until it lands, the line is the part of a Claude Code-style UI that OpenCode leaves open.

## Development

```sh
bun test
```

The test file covers the pure formatting helpers. The plugin itself is checked by running OpenCode with the config above.
