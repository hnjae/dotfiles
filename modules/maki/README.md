---
date: 2026-11-08T14:24:58+0900
lastmod: 2026-12-26T03:31:01+0900
---

- login to mcp:
    - `maki mcp auth context7`
    - `maki mcp auth exa`

## Lua layout convention

The paths are relative to `link/config/maki/`.

- `lua/plugins/<feature>/`: a feature enabled by one `require` line in `lua/plugins/init.lua`. It owns the feature's state and every registration that exists only for it: tools, slots, providers, commands, keymaps, and autocmds.
- `lua/config/`: surfaces the user always has, with no feature state: `options/`, `keymaps/`, `autocmds/`, and `commands/`.
- `lua/prompts/`: prompt text and the environment checks that decide when it applies.
- `lua/utils/`: shared helpers that register nothing when loaded.

A command, keymap, or autocmd that exists only for a feature belongs in that feature's directory.
