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

- `model-catalog.json` is maintained by hand. When the default model changes or the proxy gains a model to use here, add an entry whose `slug` is the proxy's model name. A model without an entry still runs, but Codex warns about missing metadata, and the model gets no `apply_patch` tool. Leave `base_instructions` empty, because `model_instructions_file` supplies the prompt.
- `BASE_INSTRUCTIONS.md` is generated: change `rewrite` in `lib/base-instructions.py`, not the file. After a Codex upgrade, run `just instructions-update` in this directory.

`codex doctor` checks the provider, the MCP servers, and the configuration. Its `terminal.env` failure on missing `TERMINFO_DIRS` entries is harmless.
