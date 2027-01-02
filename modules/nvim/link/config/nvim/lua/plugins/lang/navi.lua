-- SPDX-License-Identifier: AGPL-3.0-or-later
-- SPDX-FileCopyrightText: 2027 KIM Hyunjae

local function grammar_dir()
  -- Every file is its own link, so the directory itself does not lead to the repository.
  local init = vim.fn.resolve(vim.fs.joinpath(vim.fn.stdpath("config"), "init.lua"))
  local modules = vim.fn.fnamemodify(init, ":h:h:h:h:h")
  return vim.fs.joinpath(modules, "navi", "tree-sitter")
end

vim.api.nvim_create_autocmd("User", {
  pattern = "TSUpdate",
  callback = function()
    require("nvim-treesitter.parsers").navi = {
      install_info = {
        path = grammar_dir(),
      },
    }
  end,
})

---@type LazySpec[]
return {
  {
    [1] = "nvim-treesitter",
    optional = true,
    opts = { ensure_installed = { "navi" } },
  },
}
