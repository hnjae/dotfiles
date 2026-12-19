# Code search

For a question that finds code by intent rather than by an exact string (where something is implemented, how a feature works, what relates to a symbol), delegate the search to Maki with the `maki-subagent` skill instead of reading files yourself: Maki's `semble_search` and `semble_find_related` tools search without spending Claude tokens.

- Run it read-only (the skill's `--disallowed-tools` list) with `MAKI_THINKING=medium`, from the directory to search.
- Ask for `semble_search` or `semble_find_related` by name, and for an answer of `file:line` locations with one sentence each.
- Open the locations you rely on before acting on them; Maki has reported a line a few lines off.

Use Grep or Glob directly when you already know the exact string or file name.
