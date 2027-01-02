-- SPDX-License-Identifier: AGPL-3.0-or-later
-- SPDX-FileCopyrightText: 2026 KIM Hyunjae

-- Tools come from the host PATH; see `plugins/final/_.executable-gate.lua`.
---@type LazySpec[]
return {
  { [1] = "mason-org/mason.nvim", enabled = false },
  { [1] = "mason-org/mason-lspconfig.nvim", enabled = false },
  { [1] = "jay-babu/mason-nvim-dap.nvim", enabled = false },
}
