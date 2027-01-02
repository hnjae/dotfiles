-- SPDX-License-Identifier: AGPL-3.0-or-later
-- SPDX-FileCopyrightText: 2027 KIM Hyunjae

local function grammar_dir()
  local config = vim.fn.resolve(vim.fn.stdpath("config"))
  local root = vim.fn.fnamemodify(config, ":h:h:h:h")
  return vim.fs.joinpath(root, "lib", "tree-sitter-navi")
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
