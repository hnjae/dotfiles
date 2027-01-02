-- SPDX-License-Identifier: AGPL-3.0-or-later
-- SPDX-FileCopyrightText: 2026 KIM Hyunjae

local cmd = require("plugins.ast_grep_outline.cmd")
local ToolView = require("maki.tool_view")
local shorten_path = require("maki.shorten_path")
local output_limits = require("maki.output_limits")

local WAIT_MS = 20000
-- A digest line lists every member of one symbol, so it can run for
-- thousands of bytes on a large file.
local MAX_LINE_BYTES = 2000
local MAX_STDERR_LINES = 20

local function view_opts(ctx)
  local tol = ctx:tool_output_lines()
  return { max_lines = (tol and tol.outline) or 5, keep = "head" }
end

local function body(lines, ctx)
  local buf = maki.ui.buf()
  local view = ToolView.new(buf, view_opts(ctx))
  for _, line in ipairs(lines) do
    view:append(line)
  end
  view:finish()
  buf:on("click", function()
    view:toggle()
  end)
  return buf
end

maki.api.register_prompt_hint({
  slot = "tool_usage",
  content = "- Use **outline** to map several files or a whole directory at once, and **index** for a single file.",
})

maki.api.register_tool({
  name = "outline",
  permission = "run",
  kind = "read",
  description = [[
Print a structural map of source files or directories with `ast-grep outline`: top-level declarations (imports, functions, classes, structs, interfaces, modules, enums) with line numbers, and their direct members (fields, methods, enum variants).

- Use this to map several files or a directory at once. For one file, index returns a similar skeleton and needs no ast-grep.
- A file path shows its local structure with a member digest for each symbol; a directory path shows only the exported surface of each file under it, as grouped names.
- Output lines look like `  46: fn load(path: &Path) -> Result<(), Error>`; the number is the line to read with offset.
- Directories are scanned recursively; .gitignore is respected and hidden files are skipped.
- Narrow a large result with items, types or match instead of reading it all.
- With ast-grep 0.51.3 it outlines Python, TypeScript, Go, Rust and Markdown, and finds nothing in Lua, Nix and shell. Use index for a file it does not outline.
- Requires ast-grep on PATH.]],

  schema = {
    type = "object",
    properties = {
      paths = {
        type = "array",
        items = { type = "string" },
        description = "File or directory paths to outline. Directories are scanned recursively.",
        required = true,
      },
      items = {
        type = "string",
        enum = { "auto", "structure", "exports", "imports", "all" },
        description = "Which top-level items to include. auto: structure for a file, exports for a directory.",
      },
      view = {
        type = "string",
        enum = { "auto", "names", "signatures", "digest", "expanded" },
        description = "How much to print, from least to most: names (grouped per file), signatures (one line per item), digest (signatures plus member names), expanded (one line per member). auto: digest for a file, names for a directory.",
      },
      types = {
        type = "array",
        items = { type = "string" },
        description = "Keep only top-level items of these symbol types, such as function, class, struct, enum or interface.",
      },
      match = {
        type = "string",
        description = "Regex matched against item names and signatures. It does not match members.",
      },
      pub_members = {
        type = "boolean",
        description = "Show only public members in member views.",
      },
      lang = {
        type = "string",
        description = "Parse only files of this language, such as rust or typescript.",
      },
    },
    required = { "paths" },
  },

  header = function(input)
    local buf = maki.ui.buf()
    for i, path in ipairs(input.paths or {}) do
      if i > 1 then
        buf:line({ { " ", "dim" } })
      end
      buf:line({ { shorten_path(path), "path" } })
    end
    return buf
  end,

  restore = function(_input, output, _is_error, ctx)
    return ToolView.restore(output, view_opts(ctx))
  end,

  handler = function(input, ctx)
    local argv, err = cmd.build_argv(input)
    if not argv then
      return { llm_output = "error: " .. err, is_error = true }
    end
    if maki.fn.executable(cmd.BIN) ~= 1 then
      return {
        llm_output = "error: " .. cmd.BIN .. " is not on PATH; use index on each file instead",
        is_error = true,
      }
    end

    local max_lines, max_bytes = output_limits.resolve({}, ctx)
    local collector = output_limits.collector(max_lines, max_bytes)
    local stderr = {}
    local id, start_err = maki.fn.jobstart(argv, {
      on_stdout = function(_, line, _, bytes)
        collector:append(line, bytes)
      end,
      on_stderr = function(_, line)
        if #stderr < MAX_STDERR_LINES then
          stderr[#stderr + 1] = line
        end
      end,
      tail = 0,
      max_line_bytes = MAX_LINE_BYTES,
    })
    if not id then
      return { llm_output = "error: " .. tostring(start_err), is_error = true }
    end

    local result, wait_err = maki.fn.jobwait(id, WAIT_MS)
    if not result then
      maki.fn.jobstop(id)
      return {
        llm_output = "error: ast-grep outline did not finish in "
          .. WAIT_MS
          .. " ms ("
          .. tostring(wait_err)
          .. "); pass fewer paths",
        is_error = true,
      }
    end

    local text, is_error = cmd.render({
      exit_code = result.exit_code,
      stdout = collector:result(),
      stderr = table.concat(stderr, "\n"),
      truncated = collector:truncated(),
    })

    local out = { llm_output = text, is_error = is_error }
    if not is_error then
      local lines = {}
      for line in (text .. "\n"):gmatch("(.-)\n") do
        lines[#lines + 1] = line
      end
      out.body = body(lines, ctx)
      out.annotation = #input.paths .. (#input.paths == 1 and " path" or " paths")
    end
    return out
  end,
})
