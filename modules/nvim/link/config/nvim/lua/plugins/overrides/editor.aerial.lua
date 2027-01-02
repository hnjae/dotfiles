-- SPDX-License-Identifier: AGPL-3.0-or-later
-- SPDX-FileCopyrightText: 2022-2026 KIM Hyunjae

local icons = require("globals").icons

-- Buffer-local, to replace the `[[` and `]]` that ftplugins such as python set.
-- A buffer where aerial has no backend keeps its own section motion.
-- Operator-pending mode is left alone: aerial jumps to the symbol's name, so
-- `d]]` would cut a definition line in half.
---@param bufnr integer
local function map_section_motion(bufnr)
  vim.keymap.set({ "n", "x" }, "]]", function()
    require("aerial").next(vim.v.count1)
  end, { buffer = bufnr, desc = "symbol-next (aerial)" })
  vim.keymap.set({ "n", "x" }, "[[", function()
    require("aerial").prev(vim.v.count1)
  end, { buffer = bufnr, desc = "symbol-prev (aerial)" })
end

-- LazyVim's `editor.aerial`

---@type LazySpec[]
return {
  {
    [1] = "aerial.nvim",
    optional = true,
    opts = {
      backends = { "lsp", "treesitter", "markdown", "asciidoc", "man" },
      lazy_load = false, -- lazy_load is being managed by lazy.nvim

      on_attach = function(bufnr)
        map_section_motion(bufnr)
        -- `:edit` runs the ftplugin again, which restores its own mapping.
        vim.api.nvim_create_autocmd("FileType", {
          group = vim.api.nvim_create_augroup("aerial_section_motion_" .. bufnr, { clear = true }),
          buffer = bufnr,
          callback = function()
            map_section_motion(bufnr)
          end,
        })
      end,

      highlight_on_hover = true,
      autojump = true,

      layout = {
        max_width = { 29 }, -- default: 40, 0.2
        -- min_width = 10,

        attach_mode = "global",
        default_direction = "right", -- default: prefer_right
        placement = "edge", -- default: window
      },
      --   switch_buffer - close aerial when you change buffers in the source window
      -- close_automatic_events = { "switch_buffer" },
      --   unfocus       - close aerial when you leave the original source window
      -- close_automatic_events = { "unfocus" },
      open_automatic = function(bufnr)
        local aerial = require("aerial")

        return vim.api.nvim_buf_line_count(bufnr) > 80
          and aerial.num_symbols(bufnr) > 4
          and not aerial.was_closed()
          and (
            vim.fn.winwidth(0)
              - (vim.bo.textwidth ~= 0 and vim.bo.textwidth or 80) -- textwidth
              - 8 -- statuscolumn
              - 10 -- min aerial width
            -- - math.min(20, math.floor(vim.o.columns * 0.2))
            >= 0
          )
      end,
    },
    keys = {
      {
        [1] = "<leader>cs",
        [2] = function()
          require("aerial").toggle({ focus = false })
        end,
        desc = "Aerial (Symbols)",
      },

      -- `gO` (vim.lsp.document_symbol)
      {
        [1] = "gO", -- default:
        [2] = function()
          require("aerial").open({ focus = true, direction = "float" })
        end,
        desc = "Aerial (Symbols)",
      },

      -- NOTE: `<cmd>Aeri` 이나 `:<C-u>Aeri` 로 맵핑하지 않는 이유는, `[count]AerialNext` 와 같이 사용하기 위함 <2025-04-23>
      -- mimic neovim's `[t`
      { [1] = "]t", [2] = ":AerialNext<CR>", desc = "symbol-next (aerial)", silent = true },
      { [1] = "[t", [2] = ":AerialPrev<CR>", desc = "symbol-prev (aerial)", silent = true },
    },
    specs = {
      {
        [1] = "mini.icons",
        optional = true,
        opts = {
          filetype = {
            aerial = { glyph = icons.symbol, hl = "MiniIconsPurple" }, -- default: 󱘎
          },
        },
      },
    },
  },
}
