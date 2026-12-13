-- SPDX-License-Identifier: AGPL-3.0-or-later
-- SPDX-FileCopyrightText: 2022-2026 KIM Hyunjae

---@type LazySpec[]
return {
  {
    [1] = "lazy.nvim",
    optional = true,
    opts = function()
      vim.g.lazyvim_python_lsp = "ty"
    end,
  },
  {
    [1] = "nvim-lspconfig",
    optional = true,
    -- ---@type lspconfig.options
    opts = {
      servers = {
        basedpyright = { enabled = false },
        pyright = { enabled = false },
      },
    },
  },
  {
    [1] = "conform.nvim",
    optional = true,
    opts = {
      formatters_by_ft = {
        python = {
          -- "ruff_fix"
          [1] = "ruff_organize_imports",
          [2] = "ruff_format",
          stop_after_first = false,
        },
      },
    },
  },
}
