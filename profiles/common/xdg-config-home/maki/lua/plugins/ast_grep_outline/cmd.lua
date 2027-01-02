-- SPDX-License-Identifier: AGPL-3.0-or-later
-- SPDX-FileCopyrightText: 2026 KIM Hyunjae

-- Pure part of the ast_grep_outline plugin: tool input in, `ast-grep outline`
-- argv and tool output out. Runs without maki:
--   luajit tests/ast_grep_outline_spec.lua

local M = {}

M.BIN = "ast-grep"

local ORDER = { "auto", "structure", "exports", "imports", "all" }
local ITEMS = { structure = true, exports = true, imports = true, all = true }
local ORDER_VIEWS = { "auto", "names", "signatures", "digest", "expanded" }
local VIEWS = { names = true, signatures = true, digest = true, expanded = true }

local function string_list(value, label, no_dash)
  if type(value) ~= "table" or #value == 0 then
    return nil, label .. " must be a non-empty array of strings"
  end
  for _, item in ipairs(value) do
    if type(item) ~= "string" or item == "" then
      return nil, label .. " must be a non-empty array of strings"
    end
    if no_dash and item:sub(1, 1) == "-" then
      return nil, label .. " must not start with -, which ast-grep reads as an option"
    end
  end
  return true
end

local function enum(value, allowed, order, label)
  if value == nil or value == "auto" then
    return nil, nil
  end
  if type(value) ~= "string" or not allowed[value] then
    return nil, label .. " must be one of " .. table.concat(order, ", ")
  end
  return value, nil
end

--- Returns the argv to spawn, or nil plus a message the model can act on.
function M.build_argv(input)
  local ok, err = string_list(input.paths, "paths", true)
  if not ok then
    return nil, err
  end

  local items, items_err = enum(input.items, ITEMS, ORDER, "items")
  if items_err then
    return nil, items_err
  end
  local view, view_err = enum(input.view, VIEWS, ORDER_VIEWS, "view")
  if view_err then
    return nil, view_err
  end
  local types = nil
  if input.types ~= nil and #input.types > 0 then
    local types_ok, types_err = string_list(input.types, "types")
    if not types_ok then
      return nil, types_err
    end
    types = table.concat(input.types, ",")
  end

  local argv = { M.BIN, "outline", "--color", "never" }
  if input.lang ~= nil then
    argv[#argv + 1] = "--lang"
    argv[#argv + 1] = input.lang
  end
  if items then
    argv[#argv + 1] = "--items"
    argv[#argv + 1] = items
  end
  if types then
    argv[#argv + 1] = "--type"
    argv[#argv + 1] = types
  end
  if input.match ~= nil then
    argv[#argv + 1] = "--match"
    argv[#argv + 1] = input.match
  end
  if input.pub_members then
    argv[#argv + 1] = "--pub-members"
  end
  if view then
    argv[#argv + 1] = "--view"
    argv[#argv + 1] = view
  end
  for _, path in ipairs(input.paths) do
    argv[#argv + 1] = path
  end
  return argv, nil
end

--- Turns a finished job into `llm_output, is_error`.
function M.render(job)
  local stdout = job.stdout or ""
  local stderr = (job.stderr or ""):gsub("%s+$", "")
  if job.exit_code ~= 0 then
    return "error: ast-grep outline exited with status "
      .. tostring(job.exit_code)
      .. (stderr ~= "" and (": " .. stderr) or ""),
      true
  end
  if stderr ~= "" then
    return "error: " .. stderr, true
  end
  if job.truncated then
    stdout = stdout
      .. "\n[output truncated: pass fewer paths, or narrow with match, types or items]"
  end
  return stdout, false
end

return M
