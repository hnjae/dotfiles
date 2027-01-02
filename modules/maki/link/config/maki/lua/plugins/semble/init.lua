-- SPDX-License-Identifier: AGPL-3.0-or-later
-- SPDX-FileCopyrightText: 2026 KIM Hyunjae

-- Code search over the `semble` CLI. The tools run the binary directly, so
-- they need no MCP server in mcp.toml, and each call returns ranked
-- `file:line` ranges without a model turn of its own.

local cli = require("plugins.semble.cli")
local ToolView = require("maki.tool_view")
local shorten_path = require("maki.shorten_path")
local output_limits = require("maki.output_limits")
local truncate = require("maki.truncate")

-- The first search of a directory also builds its index.
local WAIT_MS = 120000
local MAX_STDERR_LINES = 20

local function view_opts(name, ctx)
  local tol = ctx:tool_output_lines()
  return { max_lines = (tol and tol[name]) or 6, keep = "head" }
end

local function body(name, text, ctx)
  local buf = maki.ui.buf()
  local view = ToolView.new(buf, view_opts(name, ctx))
  for line in (text .. "\n"):gmatch("(.-)\n") do
    view:append(line)
  end
  view:finish()
  buf:on("click", function()
    view:toggle()
  end)
  return buf
end

--- Returns the absolute directory to search.
local function search_root(path)
  if path ~= nil and type(path) ~= "string" then
    return nil, "path must be a directory"
  end
  local root = maki.fs.normalize(path or maki.uv.cwd())
  local meta = maki.fs.metadata(root)
  if not meta or not meta.is_dir then
    return nil, "not a directory: " .. root
  end
  return root, nil
end

--- Returns the text for the model and how many results it holds.
local function run(name, argv, root, ctx)
  if maki.fn.executable(cli.BIN) ~= 1 then
    return nil, "the " .. cli.BIN .. " binary is not on PATH"
  end

  local stdout = output_limits.collector(nil, nil)
  local stderr = {}
  local id, start_err = maki.fn.jobstart(argv, {
    on_stdout = function(_, line, _, bytes)
      stdout:append(line, bytes)
    end,
    on_stderr = function(_, line)
      if #stderr < MAX_STDERR_LINES then
        stderr[#stderr + 1] = line
      end
    end,
    tail = 0,
  })
  if not id then
    return nil, tostring(start_err)
  end

  local result, wait_err = maki.fn.jobwait(id, WAIT_MS)
  if not result then
    maki.fn.jobstop(id)
    return nil, "semble did not finish in " .. WAIT_MS .. " ms (" .. tostring(wait_err) .. ")"
  end
  if result.exit_code ~= 0 then
    local detail = table.concat(stderr, "\n"):gsub("%s+$", "")
    return nil,
      (detail ~= "" and detail) or ("semble exited with status " .. tostring(result.exit_code))
  end

  local data = maki.json.decode(stdout:result())
  if type(data) ~= "table" or type(data.results) ~= "table" then
    return nil, "semble returned no parseable results"
  end
  local text, render_err = cli.render(data.results, root)
  if not text then
    return nil, render_err
  end

  local max_lines, max_bytes = output_limits.resolve({}, ctx)
  return truncate(text, max_lines, max_bytes), #data.results
end

local function finish(name, text, count, ctx, annotation)
  return {
    llm_output = text,
    body = body(name, text, ctx),
    annotation = annotation or (count .. (count == 1 and " result" or " results")),
  }
end

local function fail(err)
  return { llm_output = "error: " .. err, is_error = true }
end

local function header(spans)
  local buf = maki.ui.buf()
  buf:line(spans)
  return buf
end

maki.api.register_prompt_hint({
  slot = "tool_usage",
  content = "- To find where code, a symbol or a setting lives, call **semble_search**; from a hit you already have, call **semble_find_related**. Do not run rg, grep, find, fd, ast-grep or git grep in bash to search the codebase. Use **grep** only for an exact text you already know, **glob** for a file-name pattern, and a search in bash only to filter the output of a command you just ran.",
})

maki.api.register_prompt_hint({
  slot = "efficient_tools",
  content = "semble",
})

maki.api.register_tool({
  name = "semble_search",
  permission = "run",
  kind = "search",
  description = [[
Search a codebase with semble for where something is implemented. A natural-language question or a symbol name returns the files and line ranges that best match, with a short snippet of each.

- Use this first to find where code lives: "where is X handled", "how does Y work", "what sets Z". It matches meaning, so it finds code that has none of the words you would guess for grep.
- Each result starts with `path:start-end (score s)`. Open that range with read, using offset. Results are ranked, and a query that matches nothing still returns low-scoring results, so check that the snippet answers the question.
- `path` is the directory to search and defaults to the working directory. Result paths are absolute.
- Use `content` to search prose or config files instead of code.
- Requires the semble binary on PATH. The first search of a directory builds its index and takes longer.]],

  schema = {
    type = "object",
    properties = {
      query = {
        type = "string",
        description = "What to find, in natural language or as a symbol name.",
        required = true,
      },
      path = {
        type = "string",
        description = "Directory to search. Defaults to the working directory.",
      },
      content = {
        type = "string",
        enum = { "code", "docs", "config", "all" },
        description = "What to search. Defaults to code.",
      },
      top_k = {
        type = "integer",
        description = "How many results to return. Defaults to 5.",
      },
      max_snippet_lines = {
        type = "integer",
        description = "Lines of source to show per result. Defaults to 10; 0 shows locations only.",
      },
    },
    required = { "query" },
  },

  header = function(input)
    local spans = { { (input.query or ""), "tool" } }
    if input.path then
      spans[#spans + 1] = { " in ", "dim" }
      spans[#spans + 1] = { shorten_path(input.path), "path" }
    end
    return header(spans)
  end,

  restore = function(_input, output, _is_error, ctx)
    return ToolView.restore(output, view_opts("semble_search", ctx))
  end,

  handler = function(input, ctx)
    local root, root_err = search_root(input.path)
    if not root then
      return fail(root_err)
    end
    local argv, err = cli.search_argv(input, root)
    if not argv then
      return fail(err)
    end
    local text, count = run("semble_search", argv, root, ctx)
    if not text then
      return fail(count)
    end
    return finish("semble_search", text, count, ctx)
  end,
})

maki.api.register_tool({
  name = "semble_find_related",
  permission = "run",
  kind = "search",
  description = [[
Find code similar to one known location with semble. Pass a file and line, and it returns the chunks most related to that one.

- Use it to find other implementations of an interface, other callers of a function, or other tests like one you have.
- `file_path` and `line` come from a semble_search result or a file you have read.
- `path` is the directory to search and defaults to the working directory. The file must be inside it.
- Each result starts with `path:start-end (score s)`, as in semble_search.]],

  schema = {
    type = "object",
    properties = {
      file_path = {
        type = "string",
        description = "File the known location is in.",
        required = true,
      },
      line = {
        type = "integer",
        description = "Line number of the known location, 1-based.",
        required = true,
      },
      path = {
        type = "string",
        description = "Directory to search. Defaults to the working directory.",
      },
      content = {
        type = "string",
        enum = { "code", "docs", "config", "all" },
        description = "What to search. Defaults to code.",
      },
      top_k = {
        type = "integer",
        description = "How many results to return. Defaults to 5.",
      },
      max_snippet_lines = {
        type = "integer",
        description = "Lines of source to show per result. Defaults to 10; 0 shows locations only.",
      },
    },
    required = { "file_path", "line" },
  },

  header = function(input)
    return header({
      { shorten_path(input.file_path or ""), "path" },
      { ":", "dim" },
      { tostring(input.line or ""), "line_nr" },
    })
  end,

  restore = function(_input, output, _is_error, ctx)
    return ToolView.restore(output, view_opts("semble_find_related", ctx))
  end,

  handler = function(input, ctx)
    if type(input.file_path) ~= "string" or input.file_path == "" then
      return fail("file_path is required")
    end
    local root, root_err = search_root(input.path)
    if not root then
      return fail(root_err)
    end
    local rel, rel_err = cli.relative(maki.fs.normalize(input.file_path), root)
    if not rel then
      return fail(rel_err)
    end
    local argv, err = cli.related_argv(input, rel, root)
    if not argv then
      return fail(err)
    end
    local text, count = run("semble_find_related", argv, root, ctx)
    if not text then
      return fail(count)
    end
    return finish("semble_find_related", text, count, ctx)
  end,
})
