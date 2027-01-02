-- SPDX-License-Identifier: AGPL-3.0-or-later
-- SPDX-FileCopyrightText: 2026 KIM Hyunjae

-- Pure part of the semble plugin: tool input in, `semble` argv and tool
-- output out. Runs without maki:
--   luajit tests/semble_spec.lua

local M = {}

M.BIN = "semble"

local CONTENTS = { code = true, docs = true, config = true, all = true }

local function append(argv, values)
  for _, value in ipairs(values) do
    argv[#argv + 1] = value
  end
end

local function flags(input)
  local content = input.content or "code"
  if type(content) ~= "string" or not CONTENTS[content] then
    return nil, "content must be one of code, docs, config, all"
  end
  local top_k = input.top_k
  if top_k == nil then
    top_k = 5
  elseif type(top_k) ~= "number" or top_k < 1 or top_k % 1 ~= 0 then
    return nil, "top_k must be a whole number of 1 or more"
  end
  local lines = input.max_snippet_lines
  if lines == nil then
    lines = 10
  elseif type(lines) ~= "number" or lines < 0 or lines % 1 ~= 0 then
    return nil, "max_snippet_lines must be a whole number of 0 or more"
  end
  return {
    -- `--content` takes any number of values, so `--content code <root>`
    -- would take the root as a second content type.
    "--content=" .. content,
    "-k",
    tostring(top_k),
    "--max-snippet-lines",
    tostring(lines),
    "--format=json",
  }
end

--- {root} is the absolute directory to search.
function M.search_argv(input, root)
  local query = input.query
  if type(query) ~= "string" or query:match("^%s*$") then
    return nil, "query is required"
  end
  if query:sub(1, 1) == "-" then
    return nil, "query must not start with -"
  end
  local opts, err = flags(input)
  if not opts then
    return nil, err
  end
  local argv = { M.BIN, "search", query, root }
  append(argv, opts)
  return argv, nil
end

--- {rel} is the file as semble names it: relative to {root}.
function M.related_argv(input, rel, root)
  local line = input.line
  if type(line) ~= "number" or line < 1 or line % 1 ~= 0 then
    return nil, "line must be a whole number of 1 or more"
  end
  local opts, err = flags(input)
  if not opts then
    return nil, err
  end
  local argv = { M.BIN, "find-related", rel, tostring(line), root }
  append(argv, opts)
  return argv, nil
end

--- Both arguments are absolute. Returns the path relative to {root}, or nil
--- plus a message, because `semble find-related` accepts only the path as a
--- search result shows it.
function M.relative(file, root)
  local base = root:gsub("/+$", "")
  if file:sub(1, #base + 1) == base .. "/" and #file > #base + 1 then
    return file:sub(#base + 2)
  end
  return nil,
    file
      .. " is not a file under "
      .. base
      .. "; pass in path the directory to search, which must contain it"
end

--- Formats decoded search results with absolute paths and the score of each.
function M.render(results, root)
  if #results == 0 then
    return "No results."
  end
  local base = root:gsub("/+$", "")
  local out = {}
  for _, result in ipairs(results) do
    local path = result.file_path
    if type(path) ~= "string" then
      return nil, "semble returned a result without a file path"
    end
    if path:sub(1, 1) ~= "/" then
      path = base .. "/" .. path
    end
    out[#out + 1] = string.format(
      "%s:%d-%d  (score %.3f)",
      path,
      result.start_line or 0,
      result.end_line or 0,
      result.score or 0
    )
    if type(result.content) == "string" and result.content ~= "" then
      out[#out + 1] = result.content:gsub("%s+$", "")
    end
    out[#out + 1] = ""
  end
  local text = table.concat(out, "\n")
  return (text:gsub("%s+$", ""))
end

return M
