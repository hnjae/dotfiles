-- SPDX-License-Identifier: AGPL-3.0-or-later
-- SPDX-FileCopyrightText: 2022-2026 KIM Hyunjae

-- obsidian
vim.opt_local.shiftwidth = 4 -- sw=4 가 되어야지, ordered list 와 unordered list 가 제대로 indent 됨.
vim.opt_local.expandtab = true

vim.opt_local.colorcolumn = "0"
vim.opt_local.wrap = true
vim.opt_local.linebreak = true -- 단어 중간 wrap 금지
vim.opt_local.list = false

-- use treesitter
-- NOTE: treesitter 의 indent 기준을 모르겠음. autoindent 쓰자. <2024-01-09>
-- vim.opt_local.autoindent = true
-- vim.opt_local.smartindent = false
-- vim.opt_local.cindent = false

---@return TSNode? marker the `#` run of the ATX heading whose section contains the cursor
local function current_heading_marker()
  vim.treesitter.get_parser(0, "markdown"):parse()

  local node = vim.treesitter.get_node({ lang = "markdown" })
  while node do
    local heading = node:type() == "section" and node:named_child(0) or nil
    if heading and heading:type() == "atx_heading" then
      return heading:named_child(0)
    end
    node = node:parent()
  end
end

---@param delta integer
local function shift_heading(delta)
  local marker = current_heading_marker()
  if not marker then
    vim.notify("No ATX heading above the cursor", vim.log.levels.WARN)
    return
  end

  local level = tonumber(marker:type():match("^atx_h(%d)_marker$"))
  local new_level = math.max(1, math.min(6, level + delta))
  local row, end_col = marker:end_()
  vim.api.nvim_buf_set_text(0, row, end_col - level, row, end_col, { ("#"):rep(new_level) })
end

vim.keymap.set("n", "<LocalLeader>=", function()
  shift_heading(1)
end, { buffer = true, desc = "Markdown: Increase Heading Level" }
)
vim.keymap.set("n", "<LocalLeader>-", function()
  shift_heading(-1)
end, { buffer = true, desc = "Markdown: Decrease Heading Level" }
)
