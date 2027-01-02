-- SPDX-License-Identifier: AGPL-3.0-or-later
-- SPDX-FileCopyrightText: 2022-2026 KIM Hyunjae

---@type LazySpec[]
return {
  {
    [1] = "conform.nvim",
    optional = true,
    opts = {
      formatters = {
        shfmt_zsh = {
          command = "shfmt",
          args = function(_, ctx)
            local args = { "--language-dialect=zsh", "--filename", "$FILENAME" }

            if vim.bo[ctx.buf].expandtab then
              vim.list_extend(args, { "--indent", ctx.shiftwidth })
            end

            return args
          end,
        },
      },
      formatters_by_ft = {
        zsh = { "shfmt_zsh" },
      },
    },
  },
  {
    [1] = "nvim-lint",
    optional = true,
    opts = {
      linters_by_ft = {
        zsh = { "zsh" },
      },
    },
  },
}
