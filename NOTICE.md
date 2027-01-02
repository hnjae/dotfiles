# Third-party notices

This repository is distributed under AGPL-3.0-or-later (see `LICENSE`). This file is an index of the material taken from other projects. The notices that the upstream licenses require sit next to the material, so they travel when a single directory is copied. A directory taken wholesale from one upstream keeps that upstream's `LICENSE`; a directory with modifications or several sources has a `NOTICE.md`; a single file keeps its notice in its header or in a comment, or in its `.license` sidecar when it already has one.

MIT and Apache-2.0 material is included under AGPL-3.0-or-later, which those licenses permit. The rows marked "kept" are not under AGPL-3.0-or-later, because the upstream license does not allow it; their texts are in `LICENSES/`.

| Material | Upstream | License | Notice |
| ------------------------------------------------------------------------------------- | -------------------------------------------- | ------------------- | --------------------------------------------------------- |
| `modules/codex/link/home/.codex/BASE_INSTRUCTIONS.md` | OpenAI Codex | Apache-2.0 | `modules/codex/NOTICE.md` |
| LazyVim excerpts in `modules/nvim/link/config/nvim/` | LazyVim | Apache-2.0 | `modules/nvim/NOTICE.md` |
| `modules/nvim/link/config/nvim/lua/plugins/lang/_.overseer.lua` | overseer.nvim | MIT | `modules/nvim/NOTICE.md` |
| `modules/nvim/link/config/nvim/snippets/` | friendly-snippets | MIT | `modules/nvim/link/config/nvim/snippets/NOTICE.md` |
| `modules/agent-skills/link/data/agent-skills/store/vcs/git-commit/` | github/awesome-copilot | MIT | `modules/agent-skills/link/data/agent-skills/store/vcs/git-commit/NOTICE.md` |
| `modules/agent-skills/link/data/agent-skills/store/herdr-core/` | herdrdev/herdr-core | Apache-2.0 | `modules/agent-skills/link/data/agent-skills/store/herdr-core/SKILL.md.license` |
| `modules/zsh/link/config/zsh/modules/{compinit,direnv,fzf,utilities,zoxide}/` | Zim modules, zim-zoxide | MIT | `NOTICE.md` in each directory |
| `modules/dsh/link/home/.dsh/plugins/direnv/` | madsoftwaredev/opencode-plugins | MIT | `modules/dsh/link/home/.dsh/plugins/direnv/NOTICE.md` |
| `modules/opencode/link/config/opencode/plugins/direnv/` | madsoftwaredev/opencode-plugins | MIT | `modules/opencode/link/config/opencode/plugins/direnv/NOTICE.md` |
| `modules/maki/link/config/maki/lua/plugins/skill/` | tontinton/maki | MIT | `modules/maki/link/config/maki/lua/plugins/skill/NOTICE.md` |
| `modules/nvim/link/config/nvim/syntax/asciidoctor.vim` | vim-asciidoctor | MIT | file header |
| `all` alias in `modules/git/link/config/git/config` | simnalamburt/.dotfiles | MIT | comment in the file |
| `20-no-embedded.conf` in `profiles/desktop-kde/` and `profiles/desktop-linux/` | ArchWiki | GFDL-1.3-only, kept | `20-no-embedded.conf.license` next to each file, `LICENSES/GFDL-1.3-only.txt` |

Note on the kept `20-no-embedded.conf` row:

- The `20-no-embedded.conf` files are unmodified copies from <https://wiki.archlinux.org/title/font_configuration>, whose license is GFDL 1.3 (<https://wiki.archlinux.org/title/ArchWiki:Copyrights>). They are an aggregate with the rest of this repository and stay under GFDL-1.3-only.

The projects pinned in `modules/*/external*.toml` are not part of this repository; each is fetched at install time under its own license.
