-- SPDX-License-Identifier: AGPL-3.0-or-later
-- SPDX-FileCopyrightText: 2026 KIM Hyunjae

--[[
  NOTE:
    - Skip LSP servers, linters, and formatters whose executable is not in PATH, without any message.
    - Imported last (see `config/lazy.lua`) so that `opts` functions here see every entry the other specs added.
--]]

---@param command unknown
---@return boolean
local function is_missing(command)
  return type(command) == "string" and vim.fn.executable(command) == 0
end

-- Servers whose lspconfig `cmd` is a function (it may pick a project-local binary), so the binary cannot be read from `cmd`.
local function_cmd_binaries = {
  cssls = "vscode-css-language-server",
  eslint = "vscode-eslint-language-server",
  jsonls = "vscode-json-language-server",
  yamlls = "yaml-language-server",
}

---@type LazySpec[]
return {
  {
    [1] = "nvim-lspconfig",
    optional = true,
    opts = function(_, opts)
      for server, server_opts in pairs(opts.servers or {}) do
        if server ~= "*" and server_opts then
          server_opts = server_opts == true and {} or server_opts
          local cmd = server_opts.cmd or (vim.lsp.config[server] or {}).cmd
          local binary = type(cmd) == "table" and cmd[1] or function_cmd_binaries[server]
          if is_missing(binary) then
            opts.servers[server] = vim.tbl_extend("force", server_opts, { enabled = false })
          end
        end
      end
    end,
  },
  {
    -- rustaceanvim raises an error on every Rust buffer when rust-analyzer is missing.
    [1] = "mrcjkb/rustaceanvim",
    optional = true,
    enabled = function()
      return vim.fn.executable("rust-analyzer") == 1
    end,
  },
  {
    [1] = "nvim-lint",
    optional = true,
    opts = function(_, opts)
      local lint = require("lint")
      opts.linters = opts.linters or {}

      local function gate(name)
        local own = opts.linters[name]
        if type(own) == "table" and own.condition then
          return
        end

        local ok, builtin = pcall(function()
          return lint.linters[name]
        end)
        if not (type(own) == "table" or (ok and type(builtin) == "table")) then
          return
        end

        opts.linters[name] = vim.tbl_extend("force", type(own) == "table" and own or {}, {
          condition = function()
            local linter = lint.linters[name]
            local cmd = type(linter) == "table" and linter.cmd or nil
            if type(cmd) == "function" then
              cmd = cmd()
            end
            return not is_missing(cmd)
          end,
        })
      end

      for _, names in pairs(opts.linters_by_ft or {}) do
        for _, name in ipairs(names) do
          gate(name)
        end
      end
    end,
  },
  {
    [1] = "conform.nvim",
    optional = true,
    opts = function(_, opts)
      -- LazyVim formats with `quiet = false`, so conform warns on every save about each unavailable formatter.
      local conform = require("conform")

      local function missing(name)
        local override = opts.formatters and opts.formatters[name]
        local command = type(override) == "table" and override.command or nil
        if command == nil then
          local config = conform.get_formatter_config(name)
          command = config and config.command
        end
        return is_missing(command)
      end

      for _, names in pairs(opts.formatters_by_ft or {}) do
        if type(names) == "table" then
          for i = #names, 1, -1 do
            if missing(names[i]) then
              table.remove(names, i)
            end
          end
        end
      end
    end,
  },
}
