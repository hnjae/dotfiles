# Agent Guidelines

This repo has one user, so make clean breaks: skip migrations, shims, and legacy support unless explicitly requested.

## Profile directory names

Under `profiles/<profile>/`, a link source is named `<anchor>[+<subpath>][@<mode>]`.

- Its children are symlinked into the target by a `glob: true` entry in that profile's `install.conf.yaml`, so adding a child needs no yaml edit.
- `anchor` is `home`, `xdg-config-home`, `xdg-data-home`, or `xdg-bin-home`. `subpath` is the path below the anchor with `/` written as `+`, keeping dots literal (`home+.omp+agent` → `~/.omp/agent`).
- `@seed` copies once. `@sync` copies on every install and wins over the target when content or mode differs; it never deletes target-only files. Below the anchor, synced files are `0600` (`0755` for `xdg-bin-home`) and directories are `0700`; use it only when the target must be a real file or directory, such as ai-jail's trusted config. A directory starting with `_` is not a link source (`_install` holds scripts run by `install.conf.yaml`).
- Give a target its own link source only when the target must stay a real directory because programs write runtime files into it (`xdg-data-home+agent-skills+store/` → `~/.local/share/agent-skills/store/`, where `agent-skills.py restore` installs third-party skills). Otherwise put the directory under its anchor so the whole directory is one symlink (`xdg-config-home/nvim/` → `~/.config/nvim`).

## Helper programs

A program that only hooks, units, or other programs run goes in `~/.local/libexec/dotfiles/<owner>/`, not in `~/.local/bin`, which holds the commands the user types.

- `<owner>` is the name of the Ansible role or the profile that installs the file, spelled as in the repository (`user_hermes`, `common`). Only that owner writes to the directory; any other role or profile may run a program in it.
- A profile ships its helpers in `profiles/<profile>/home+.local+libexec+dotfiles/<profile>/`, so its directory is one symlink. A role builds its directory path from `user_env_dotfiles_libexec_home` and creates the directory itself.

## Ansible

`ansible/` manages the hosts in `ansible/inventory/hosts.yaml` from a control node; `install.sh` never runs it. Its own rules are in `ansible/AGENTS.md`.

- The `user_env` role owns `~/.config/env.d/`, `~/.config/environment.d/`, and `~/.profile`. Add a shared environment variable to `user_env_variables` in `ansible/roles/user_env/defaults/main.yaml`. Do not ship files to those paths from `profiles/` or export the same variables in shell configuration: the XDG lines in `.zshenv` are fallbacks for a host without `env.d`.

## Secret files

A secret that a tool needs as a file lives outside the repository at `$XDG_CONFIG_HOME/secrets/<service>/<kind>/<name>`, for example `secrets/1password/service-accounts/dotfiles`.

- `<service>` is the provider, `<kind>` the credential type in the plural, and `<name>` the scope the credential grants (its purpose), not a person or host, so several credentials of one kind never collide.
- Directories are `0700` and files `0600`. A file holds only the value; readers strip trailing whitespace.
- Only the `ansible/secrets.yaml` playbook deploys these files, with values it reads from 1Password at run time. Nothing under `profiles/`, and no role in `ansible/site.yaml`, creates, copies, or links them.
- When a tool is hard to set up to read its secret from `secrets/`, for example because its path is fixed or it wants the value inside a larger file, deploy the file straight to the path the tool reads, with the same modes and no copy or link under `secrets/`. `user_secrets_forge` does this for `fj` and `tea`.

## Install scripts

Anything under `profiles/<profile>/_install/` runs on every `install.sh` and `just update-dotfiles`, so it must be idempotent. A second run with nothing to do changes no file, link, or state, and reports that nothing changed instead of rewriting: compare before writing, and make a removal conditional on what is actually there.

Source `lib/sh/log.sh` for the `log` function, `lib/sh/state.sh` for skip-if-unchanged steps (`hash_file`, `hash_tree`, `state_is_current`, `state_save`), and `lib/sh/anchor.sh` to resolve a link source name to its target, instead of copying them into a script. `lib/seed-files.sh <profile-dir>` applies a profile's `@seed` sources.

## Directory checks

A profile justfile owns the checks the root cannot run: those that need the directory's cwd (a tool that reads its config there), its package, or a binary installed for it. A check the root already runs over the same files stays out of the directory. Tag every such recipe `[group('ci')]`, and only recipes without side effects; `just verify` runs each tagged recipe in its own directory, and `just ci` includes it.

## Coding agents

Every coding agent configured here (Claude Code, Codex, OpenCode, pi, Maki, dsh) must meet these requirements. Use the agent's built-in feature when it meets the requirement; otherwise write a hook or plugin. Confirm each one by observing its effect: a setting that is present can still do nothing.

- **Guard**: cc-safety-net checks every shell command and every file path before the tool runs. If cc-safety-net cannot check an agent's file tools, that agent's own guard must deny the same paths as `deny_paths` in the policy. Claude Code runs a second cc-safety-net hook with `permission_mode` rewritten to `dontAsk`, because the plugin's hook prompts for a command it cannot analyze and a prompt stalls an unattended run; remove it once cc-safety-net has a setting that denies instead of asking.
- **Risk review**: a decision model reviews each tool call that can have a lasting effect, and the user answers for a risky one. Claude Code uses its auto mode. Every other agent reads its rules from `profiles/common/xdg-config-home/risk-gate/`; change them there, not in a plugin. Codex runs without its sandbox and approvals, and its hooks cannot ask, so its hook denies a risky call.
- **Sleep**: the system does not suspend while a request or a background command runs, and the lock ends with the work or the agent. Take logind's `sleep` lock in `block` mode: KDE ignored `idle` and `block-weak` (measured 2026-12-25). Where logind is unavailable, do nothing and do not fail.
- **Notification**: the user is told when a run ends, fails, or waits for an answer. Use a terminal escape sequence only for an agent whose user looks at that terminal; otherwise use D-Bus.
- **Model access**: models come from the LiteLLM proxy, with the key read from its file under `secrets/litellm/api-keys/`. Claude Code is exempt.
- **Runtime files**: a directory where the agent writes credentials or state must not be a link into this repository.

## Agent instructions

`profiles/common/home+.agents/AGENTS.md` holds the rules every coding agent shares; each agent's global instruction file is a symlink to it. Put a rule that only one agent can use in that agent's own native slot for extra instructions, which it loads alongside the shared file (Claude Code: `home+.claude/rules/`), so other agents never receive it. Where an agent has no such slot, use its in-file import; generate a combined file only for an agent that has neither, and only for that agent.

## Agent skills

Third-party and authored skills share one store, `~/.local/share/agent-skills/store/`, and differ by ownership:

- Authored skills live in `profiles/common/xdg-data-home+agent-skills+store/<name>/` and are linked into the store by dotbot.
- Third-party skills are pinned in `profiles/common/home+.agents/skills.toml` (live: `~/.agents/skills.toml`): one block per repository with a commit hash, a `skills` selection (`"*"`, a list, or `{ exclude = [...] }`), and optionally a `path` for repositories whose skills live outside the discoverable layout. Never commit their content: the pinned commit is the record, and `restore` refetches the content from it.
- The package lives in `lib/agent-skills/` (src layout) and is stdlib-only; `profiles/common/_install/agent-skills.py` is a launcher that runs it from source with host Python 3.11+. It owns `restore` (fetch each block at its commit and prune store directories the manifest dropped), `sync` (apply the manifest's agent targets), `list <agent>` (print an agent's effective set), `pool` (list unexposed skills), and `verify` (check that manifest, store, and exposure agree). Run its tests with `just agent-skills-test`.
- `install.sh` runs the launcher, so a fresh clone needs host `python3` 3.11+ and `bunx`; it must not depend on the dev shell or a Nix-built `agent-skills` binary.
- Exposure is defined in `~/.agents/skills.toml`: `[defaults] agents` is the base, `[[authored]]` groups cover local skills (an optional `path` names the store subdirectory), and each `[[source]]` or skill entry can override `agents`. `agents = "*"` means every agent; a list is an allowlist; `{ include = [...], exclude = [...] }` refines it. `sync` links skills targeting every standard agent (opencode, maki, pi, codex, dsh) into `~/.agents/skills/` (all of them read it), Claude targets into `~/.claude/skills/`, and subset targets into their own agent directories. Per-agent directories exist only for subset targets. OpenCode also scans `~/.claude/skills`, so a Claude addition is visible to it too; `verify` prints that note. Maki reads only `~/.config/maki/skills` and `~/.agents/skills` (a vendored copy of its bundled skill plugin, see `profiles/common/xdg-config-home/maki/lua/plugins/skill/`), so a Claude or OpenCode addition is not visible to it. A skill with `agents = []` is installed but not exposed; `pool` lists it. A `skills` selection follows the same shapes: `"*"` and `{ exclude = [...] }` select every skill the block offers. An excluded skill stays installed but unexposed, so removing the exclusion needs no refetch, and an excluded name the source does not offer is a manifest error (exit 2) instead of being ignored. Manifest errors exit 2; runtime failures exit 1.
- Keep third-party store entries under the reserved `sources/` namespace, one directory per skill: `<store>/sources/<owner>/<repo>/[<path>/]<name>/SKILL.md`. Authored skills stay at `<store>/<name>/SKILL.md` or `<store>/<group>/<name>/SKILL.md`, and an authored group may not be named `sources`. `sync` links each skill by name into the flat agent directories, so the agent sees the skill at the top level. (`~/.claude/skills/synced/` is Claude's own account bucket; leave it alone.)
- `~/.claude/skills/synced/`, Paseo's `paseo*` skills, and Codex's `.system` skills are outside the lists; `verify` reports them as unmanaged.
- Add a skill with `agent-skills.py add <owner/repo> -s <name> [--ref <tag>]`, which installs it and appends the block. The new block inherits `[defaults].agents`, so edit its `agents` when it should not go everywhere, then run `sync`. Bump a repository with `agent-skills.py update [<owner/repo>]` followed by `restore`. The same skill name may come from more than one block when no agent can see both copies; a name that any single agent would see twice makes `sync` and `restore` print a warning and `verify` exit 2.

## Licensing

The repo is `AGPL-3.0-or-later` and REUSE-compliant; the `reuse lint` pre-commit hook rejects a file with no license information. The `reuse-compliance` skill holds the full rules.

- Declare license information closest to the file: an SPDX header (license line first, copyright lines directly after with no spacer line, `2026 KIM Hyunjae`), else a `<file>.license` sidecar, else a glob in the default table of `REUSE.toml`, which is only for formats that cannot hold a header. Do not put license identifiers anywhere else in `REUSE.toml`.
- Put a header below shebangs and first-line directives (`# shellcheck shell=`, `--- @sync entry`, modelines). Never put one in JSON, frontmatter, generated files, or files an application rewrites: the comment would break parsing or be lost on the next rewrite.
