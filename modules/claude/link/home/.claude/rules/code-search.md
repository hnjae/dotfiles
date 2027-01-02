# Code search

For a question that finds code by intent rather than by an exact string (where something is implemented, how a feature works, what relates to a symbol), delegate the search to OpenCode instead of reading files yourself: its `semble` MCP server searches without spending Claude tokens.

- Call `delegate_task` with `role: "research"` and `target` `{ "providerInstanceId": "opencode", "model": "litellm/deepseek/deepseek-v4.1-flash-1214", "options": { "variant": "medium" } }`. Name the directory to search by absolute path in `task`.
- In `task`, ask for the semble search and find-related tools by name, forbid edits, and ask for an answer of `file:line` locations with one sentence each. It runs in the shared checkout so it sees uncommitted work; check `git status` after it returns.
- Open the locations you rely on before acting on them; a delegated search has reported a line a few lines off.
- Where `delegate_task` is not available (a Claude session outside T3 Code), run the search with the `Agent` tool on `sonnet` instead. Claude Code has no semble MCP server, so ask that agent to run the `semble search` and `semble find-related` CLI through Bash.

Use Grep or Glob directly when you already know the exact string or file name.
