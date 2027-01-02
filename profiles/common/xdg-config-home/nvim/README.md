---
date: 2025-04-07T17:30:03+0900
lastmod: 2027-01-02T12:33:58+0900
---

디렉토리 구조, 언어 도구, 아이콘 규칙은 `AGENTS.md` 에 있다.

## 같이 보기

- colorscheme:
  <https://vimcolorschemes.com/i/trending/b.light>

## Prerequisites

- `make`: `LuaSnip` 을 위해 필요

## TODO

- [ ] lualine 의 확장성이 너무 안좋다. <https://github.com/rebelot/heirline.nvim> 대체를 고민하자. 2025-04-08
- [ ] bufferline: 이름 없는 탭 닫기

### Neovim 0.11.0

<https://www.youtube.com/watch?v=ZiH59zg59kg>

- <https://x.com/Neovim/status/1898016686097187266>

  > Use ]] / [[ in :terminal to jump to next/previous shell prompt. ":help terminal-osc133" shows how to create signs, too.

### Neovim 0.12.0

- [feat(lsp): support textDocument/documentColor #33440](https://github.com/neovim/neovim/pull/33440)

## Cheat Sheet

### `:map-table`

```help
       *map-table*
         Mode  | Norm | Ins | Cmd | Vis | Sel | Opr | Term | Lang | ~
Command        +------+-----+-----+-----+-----+-----+------+------+ ~
[nore]map      | yes  |  -  |  -  | yes | yes | yes |  -   |  -   |
n[nore]map     | yes  |  -  |  -  |  -  |  -  |  -  |  -   |  -   |
[nore]map!     |  -   | yes | yes |  -  |  -  |  -  |  -   |  -   |
i[nore]map     |  -   | yes |  -  |  -  |  -  |  -  |  -   |  -   |
c[nore]map     |  -   |  -  | yes |  -  |  -  |  -  |  -   |  -   |
v[nore]map     |  -   |  -  |  -  | yes | yes |  -  |  -   |  -   |
x[nore]map     |  -   |  -  |  -  | yes |  -  |  -  |  -   |  -   |
s[nore]map     |  -   |  -  |  -  |  -  | yes |  -  |  -   |  -   |
o[nore]map     |  -   |  -  |  -  |  -  |  -  | yes |  -   |  -   |
t[nore]map     |  -   |  -  |  -  |  -  |  -  |  -  | yes  |  -   |
l[nore]map     |  -   | yes | yes |  -  |  -  |  -  |  -   | yes  |
```

### 유용한 vim 함수

- `vim.list_extend`
- `vim.tbl_filter`
- `vim.tbl_contains`
- `vim.tbl_deep_extend`
