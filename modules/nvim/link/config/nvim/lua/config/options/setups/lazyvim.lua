-- SPDX-License-Identifier: AGPL-3.0-or-later
-- SPDX-FileCopyrightText: 2022-2026 KIM Hyunjae

vim.g.mapleader = " "
vim.g.maplocalleader = "\\"

-- restore to vim's default
vim.opt.clipboard = "" -- do not sync with system clipboard
vim.opt.conceallevel = 0

-- tab's and indent
vim.opt.expandtab = false
vim.opt.tabstop = 8
vim.opt.shiftwidth = 8
vim.opt.shiftround = false -- true: round indent
-- vim.opt.list = false -- show whitespace, tabs, etc
-- vim.o.splitright = false

-- lazyvim config
vim.g.snacks_animate = false
vim.g.lazyvim_picker = "snacks"
-- vim.g.trouble_lualine = true
vim.g.lazyvim_prettier_needs_config = true
vim.g.lazyvim_lua_lsp = "emmylua_ls"
vim.g.lazyvim_python_lsp = "ty" -- the python extra reads this while specs are imported, so a plugin `opts` is too late
-- vim.g.ai_cmp = true

-- vim.g.root_spec = { "lsp", { ".git", "lua" }, "cwd" } -- lazyvim 14.14.0
vim.g.root_spec = { "lsp", { ".envrc", ".gitignore" }, { ".git", "lua" }, "cwd" } -- lazyvim 14.14.0
