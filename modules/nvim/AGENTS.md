# Neovim configuration

This module configures Neovim on top of LazyVim. The paths below are relative to `link/config/nvim/`. `README.md` holds the owner's notes.

## Plugin specs

`lua/config/lazy.lua` imports the directories under `lua/plugins/` in the order below. Lazy.nvim merges the specs of one plugin in that order, so a later directory overrides an earlier one.

| Directory | Holds |
| --- | --- |
| `overrides/` | Settings of plugins that LazyVim provides, including their appearance |
| `replacements/` | Alternatives to LazyVim defaults, together with the specs that disable those defaults |
| `extends/` | Plugins and features that LazyVim does not provide and that do not belong to one language |
| `lang/` | Settings and plugins for languages |
| `final/` | Specs that must see the merged result of every other directory |

Do not use `final/` to override the settings of one plugin. Put such a spec in the directory that describes it.

Lazy.nvim loads only the `.lua` files directly inside these directories. It ignores a file in a subdirectory without a message, unless the subdirectory has an `init.lua`.

The owner keeps disabled specs in such subdirectories, for example `extends/_fix/` and `overrides/_not-in-use/`. Do not move these specs back unless the owner asks.

### File names

Name a file `<category>.<plugin>[.<part>].lua`, for example `editor.aerial.lua` or `ui.snacks.dashboard.lua`. Separate the segments with `.` and the words in a segment with `-`.

- `<category>` is the name of the LazyVim file or directory that defines the plugin, such as `coding`, `editor`, `ui`, or `lsp`. The name then shows which upstream spec to compare. If LazyVim does not define the plugin, use the closest of these names. Do not invent a category.
- `<plugin>` is the plugin whose settings change, without `.nvim` and with `-` for any other `.` (`mini.pairs` becomes `mini-pairs`). In `replacements/` and `extends/`, the name of the feature can replace the name of the plugin (`coding.ime-autoswitch.lua`).
- `<part>` exists only if the settings of one plugin need more than one file. It names a module (`picker`), a topic (`keymaps`), or the plugin to integrate with (`overseer`).
- In `lang/`, name a file `<language>[.<part>].lua`. Use the name from `extras/lang/` of LazyVim, or the Neovim filetype if LazyVim has no such extra.
- Use `_.` in place of the category or the language if the file covers several plugins or languages, or configures LazyVim or lazy.nvim itself (`_.conditional.lua`).

Lazy.nvim reads the files of a directory in name order. If several files append to one list, declare the list in `opts_extend` in a file that sorts before all of them (`overrides/_.opts-extend.lua`). Otherwise the first entries are lost without a message.

## Language tools

Mason is disabled. Language servers, linters, formatters, and debug adapters come from the host `PATH`.

If an executable is missing, `lua/plugins/final/_.executable-gate.lua` turns the feature off without a message. Install the tool on the host to enable the feature.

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
