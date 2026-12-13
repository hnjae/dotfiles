---
title: NOTE
date: 2025-04-07T17:30:03+0900
lastmod: 2026-01-05T15:20:25+0900
---

## 같이 보기

- colorscheme:
  <https://vimcolorschemes.com/i/trending/b.light>

## Prerequisites

- `make`: `LuaSnip` 을 위해 필요

### Language tools

Mason is disabled. Language servers, linters, formatters, and debug adapters come from the host `PATH`.

If an executable is missing, `lua/plugins/final/executable-gate.lua` turns the feature off without a message. Install the tool on the host to enable it.

An LSP server whose lspconfig `cmd` is a function needs an entry in `function_cmd_binaries` in that file, or the gate cannot see its binary.

## TODO

- [ ] lualine 의 확장성이 너무 안좋다. <https://github.com/rebelot/heirline.nvim> 대체를 고민하자. 2025-04-08
- [ ] bufferline: 이름 없는 탭 닫기

### Neovim 0.11.0

<https://www.youtube.com/watch?v=ZiH59zg59kg>

- <https://x.com/Neovim/status/1898016686097187266>

  > Use ]] / [[ in :terminal to jump to next/previous shell prompt. ":help terminal-osc133" shows how to create signs, too.

### Neovim 0.12.0

- [feat(lsp): support textDocument/documentColor #33440](https://github.com/neovim/neovim/pull/33440)
