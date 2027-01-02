# Neovim configuration

This directory configures Neovim on top of LazyVim. `README.md` holds the owner's notes.

## Plugin specs

`lua/config/lazy.lua` imports the directories under `lua/plugins/` in the order below. Lazy.nvim merges the specs of one plugin in that order, so a later directory overrides an earlier one.

| Directory | Holds |
| --- | --- |
| `overrides/` | Settings of plugins that LazyVim provides, including their appearance |
| `replacements/` | Alternatives to LazyVim defaults, together with the specs that disable those defaults |
| `extends/` | Plugins and features that LazyVim does not provide and that do not belong to one language |
| `lang/` | Settings and plugins for one language, or for several languages if the file name starts with `_.` |
| `final/` | Specs that must see the merged result of every other directory |

Do not use `final/` to override the settings of one plugin. Put such a spec in the directory that describes it.

Lazy.nvim loads only the `.lua` files directly inside these directories. It ignores a file in a subdirectory without a message, unless the subdirectory has an `init.lua`.

The owner keeps disabled specs in such subdirectories, for example `extends/_fix/` and `overrides/_not-in-use/`. Do not move these specs back unless the owner asks.

## Language tools

Mason is disabled. Language servers, linters, formatters, and debug adapters come from the host `PATH`.

If an executable is missing, `lua/plugins/final/executable-gate.lua` turns the feature off without a message. Install the tool on the host to enable the feature.

If the lspconfig `cmd` of an LSP server is a function, add the server to `function_cmd_binaries` in that file. Otherwise the gate cannot see the binary of the server.

## Icons

- Use outline glyphs.
- Avoid the `nf-fa-` and `nf-oct-` sets, because their glyphs render too large.
- Avoid these glyphs from other sets for the same reason:
    -  `nf-seti-github`
    -  `nf-seti-db`
    -  `nf-dev-firefox`
    -  `nf-dev-sqldeveloper`
    - 󰀚 `nf-md-adjust`
    - 󰠆 `nf-md-basketball`
    -  `nf-cod-error`
    -  `nf-cod-circle_slash`
    -  `nf-cod-github`
