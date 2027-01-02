---
date: 2026-11-18T23:51:14+0900
lastmod: 2026-11-18T23:51:14+0900
---

## Bootstrap

```console
codex mcp login exa
codex mcp login context7
```

## Maintenance

- `link/home/.codex/model-catalog.json` is generated: change `lib/model-catalog.py`, not the file. When the proxy adds, renames, or removes a chat model, or changes its limits or reasoning efforts, run `just models-update` in this directory. The recipe reads the `coding-agents` key file. A model without an entry still runs, but Codex warns about missing metadata, and the model gets no `apply_patch` tool.
- `link/home/.codex/BASE_INSTRUCTIONS.md` is generated: change `rewrite` in `lib/base-instructions.py`, not the file. After a Codex upgrade, run `just instructions-update` in this directory.

`codex doctor` checks the provider, the MCP servers, and the configuration. Its `terminal.env` failure on missing `TERMINFO_DIRS` entries is harmless.
