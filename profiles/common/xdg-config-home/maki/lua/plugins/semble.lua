-- SPDX-License-Identifier: AGPL-3.0-or-later
-- SPDX-FileCopyrightText: 2026 KIM Hyunjae

-- A search-only subagent over the semble MCP server. It gets `read` and the
-- MCP tools, and no shell: `[bash] default = "allow"` would otherwise let it
-- run anything, which would make "search-only" a description rather than a
-- constraint. The cost of that choice is that the session inherits every MCP
-- server, not just semble, and the system prompt keeps it on semble.

local SYSTEM =
  [[You are a code-search subagent. You have no shell, no grep, and no editor. Your tools are semble's MCP search and `read`.

Load the semble tools with tool_search("semble") unless they are already listed, then:

- Search with a natural-language question or a symbol name. Keep the default content mode for code, use "docs" for prose and "config" for build and config files.
- Pass a path only when the caller gave one; otherwise search the working directory.
- Use `read` on a hit when the snippet does not answer the question. Read the needed range, never the whole file.
- Use find_related to look for similar code once you have a good hit.
- If a search finds nothing, say what you searched and stop. Do not guess paths or fall back to other tools.

Your entire response is injected into the parent agent's context. Return a concise summary of what the code does with `file_path:line_number` references, grouped by relevance. Never dump code; quote at most a few lines when the wording matters. End the run with that summary as text: a turn that stops on a tool call returns nothing to the caller.]]

local function semble_connected(ctx)
  local tools, err = maki.agent.callable_tools(ctx)
  if not tools then
    return nil, err
  end
  for _, tool in ipairs(tools) do
    if tool.source == "mcp" and tool.name:find("semble", 1, true) then
      return true
    end
  end
  return false
end

maki.api.register_tool({
  name = "semble_agent",
  kind = "search",
  audiences = { "main" },
  description = [[Delegate an exploratory code search to a read-only subagent that searches with the semble MCP server and reads the hits.

Use it for "where is X implemented", "how does Y work", "what calls Z" questions, and for finding similar code. It returns file:line references with a short summary, and its searches do not fill your context. Prefer it over grep and glob for anything semantic; use grep only when you already know the exact text to find.]],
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
    },
  },
  handler = function(input, ctx)
    local connected, conn_err = semble_connected(ctx)
    if not connected then
      local reason = conn_err and (" (" .. conn_err .. ")") or ""
      return {
        llm_output = "error: the semble MCP server is not connected" .. reason,
        is_error = true,
      }
    end

    local tools, tools_err = maki.agent.tools(ctx, {
      audience = "general_sub",
      only = { "read" },
      mcp = true,
    })
    if not tools then
      return { llm_output = "error: " .. tools_err, is_error = true }
    end

    local sess, sess_err = maki.agent.session(ctx, {
      name = "semble-search",
      system = SYSTEM,
      tools = tools,
      mcp = true,
    })
    if not sess then
      return { llm_output = "error: " .. sess_err, is_error = true }
    end

    local message = table.concat({
      "query: " .. input.query,
      "path: " .. (input.path or maki.uv.cwd()),
      "content: " .. (input.content or "code"),
    }, "\n")

    local result, prompt_err = sess:prompt(message)
    -- Some models end on a tool call with no text, which would throw away
    -- searches already paid for. Ask once for the summary before closing.
    if result and result.text == "" then
      result, prompt_err = sess:prompt(
        "Report your findings now: the answer and file:line references. Do not call more tools."
      )
    end
    sess:close()
    if not result then
      return { llm_output = "error: " .. prompt_err, is_error = true }
    end
    if result.text == "" then
      return { llm_output = "The subagent returned no text; treat the search as inconclusive." }
    end
    return { llm_output = result.text }
  end,
})
