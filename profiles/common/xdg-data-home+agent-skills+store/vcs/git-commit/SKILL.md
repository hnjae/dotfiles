---
name: git-commit
description: "Create a Conventional Commit from repository changes. Use for any commit you create: the user asks, /commit is invoked, or you commit on your own initiative."
---

# Git Commit with Conventional Commits

## Overview

Create standardized, semantic git commits using the Conventional Commits specification. Analyze the actual diff to determine appropriate type, scope, and message.

## Conventional Commit Format

```text
<type>[optional scope]: <description>

[optional body]

[optional footer(s)]
```

## Commit Types

| Type | Purpose |
| ---------- | ------------------------------ |
| `feat` | New feature |
| `fix` | Bug fix |
| `docs` | Documentation only |
| `style` | Formatting/style (no logic) |
| `refactor` | Code refactor (no feature/fix) |
| `perf` | Performance improvement |
| `test` | Add/update tests |
| `build` | Build system/dependencies |
| `ci` | CI/config changes |
| `chore` | Maintenance/misc |
| `revert` | Revert commit |

## Breaking Changes

```text
# Exclamation mark after type/scope
feat!: remove deprecated endpoint

# BREAKING CHANGE footer
feat: allow config to extend other configs

BREAKING CHANGE: `extends` key behavior changed
```

## When to Commit

- Commit as a professional team would, even when working solo: each commit is one coherent intent that builds and passes tests, so it can be read, reverted, or bisected on its own, and its message says why, not just what. Commit when an intent is complete, not after each step of your own task breakdown. Work that changes no files (investigation, planning, review) gets no commit.
- Commit only in the repository that owns the task's primary change. Leave changes in other repositories uncommitted and report them.
- The check you ran to verify the change and the repository's git hooks back "builds and passes tests": don't run a full build or test suite only to gate a commit, and don't bypass the hooks with `--no-verify`. If a change cannot pass the hooks, its intent is not complete; keep working instead of making a WIP commit.
- A follow-up that refines `HEAD` is amended in (step 5). A new intent gets a new commit; so does a fix to a commit that is not `HEAD`, and say so.

## Workflow

### 1. Analyze Diff

```bash
# If files are staged, use staged diff
git diff --staged

# If nothing staged, use working tree diff
git diff

# Lists untracked files too, which `git diff` never shows
git status --porcelain
```

Changes staged before you began may be the user's. If `git diff --staged` holds changes that are not yours, ask before committing or unstaging them.

### 2. Stage Files (if needed)

If nothing is staged or you want to group changes differently, stage explicit paths that belong to this commit. Do not use globs or `git add -A`; they sweep in unrelated changes.

Stage only your own changes. Check `git diff` of each file before staging it, since it may carry the user's uncommitted edits. If yours can't be staged apart from theirs, ask whether to commit them together.

```bash
git add path/to/file1 path/to/file2
```

**Never commit secrets** (.env, credentials.json, private keys).

### 3. Generate Commit Message

Analyze the diff to determine:

- **Type**: What kind of change is this?
- **Scope**: What area/module is affected?
- **Description**: One-line summary of what changed (imperative, present tense, at most 72 chars)
- **Body**: What changed and why, one paragraph per area, unless the subject already carries it.

Write the message from the diff, not from the session that produced it:

- Name files, commands, configuration keys, and observable behavior. `fix: retry the upload when the server returns 502` says what changed; `chore: sync tooling with the shared template` names a process the repository does not contain.
- The subject is the whole message in `git log --oneline`, so it must convey the change without the body. Read it as the only line a stranger sees a year from now, with no access to this session. `fix: close the review's findings`, `fix: address feedback` and `refactor: second pass` name the process that produced the change, not the change; `fix: make both saved files atomic and the input errors typed` names what moved.
- Drop the session's frame: skill names, "the plan", step numbers, "as discussed", an unexplained ticket number. When the reason comes from outside the repository, state the reason, not its source.

### 4. Execute Commit

Every git command runs non-interactively: pass `-m` or `--no-edit`. A command that opens an editor (`commit` without `-m`, `rebase -i`) hangs until cancelled.

Pass each paragraph as its own `-m`. Add the attribution trailer with `--trailer` (see AI Assistance Attribution) instead of writing it into the message text.

```bash
# No attribution needed
git commit -m "<type>[scope]: <description>" -m "<optional body>"

# Attribution needed (Codex example; use the form for your harness)
git commit -m "<type>[scope]: <description>" -m "<optional body>" \
  --trailer "Assisted-by: codex:gpt-6.2-astra"
```

Before you commit, read the subject alone: it fits in 72 characters, and it makes sense to a reader who has never seen this session. A subject naming a review, feedback, a round, a plan step, or `various` fails the second check, and so does one that needs the body.

### 5. Rewrite the Last Local Commit

Amend only when the user asks, or when a follow-up request refines the change in the commit at `HEAD` (same intent, such as adding an item to a list that commit introduced, or fixing a slip in it). Rewrite the message so it describes the combined change. Amend only a commit that is your own, unpushed (`git log @{u}..HEAD` lists it), and `HEAD`; if it was already pushed, ask before rewriting history.

```sh
# Keep the message, add the trailer
git commit --amend --no-edit --trailer "Assisted-by: codex:gpt-6.2-astra"

# Change the body or an existing trailer
git commit --amend -m "<subject>" -m "<body>" -m "Assisted-by: codex:gpt-6.2-astra"
```

`--trailer` appends: amending a commit that already carries the trailer with a different value leaves both lines. To change a trailer, rewrite the message with `-m`.

## Best Practices

- One logical change per commit
- Imperative present tense: "add" not "added", "fix bug" not "fixes bug"
- Reference issues: `Closes #123`, `Refs #456`

## AI Assistance Attribution

Disclose LLM assistance with an `Assisted-by:` trailer, following the Linux kernel's coding-assistant guidance (<https://docs.kernel.org/process/coding-assistants.html>). Never use `Co-authored-by:` for an AI: the model is a tool, not an author.

When to add it:

- Add it when the agent edited files that are part of this commit during the current session (code, docs, config). A commit that mixes agent and human edits counts.
- Omit it when the agent did not write any of the committed changes, e.g. the user made them by hand and the agent only stages, writes the message, and commits.

Format: `Assisted-by: <harness>:<model> [<tool> ...]`, e.g. `Assisted-by: claude-code:claude-opus-5.5`.

| Harness | `<harness>` |
| ------- | ----------- |
| Claude Code | `claude-code` |
| Codex | `codex` |
| Maki | `maki` |
| OpenCode | `opencode` |
| Pi | `pi` |
| Vibe | `vibe` |

- `<harness>` identifies the tooling, not the model's vendor; never change it per model. For any other harness, use the name its own instructions specify; if none, ask the user instead of inventing one.
- `<model>` is the model's upstream ID with its version written in dots, made portable across providers: not a display name, and not a verbatim copy of whatever the serving provider reports. Normalize in three steps.
  1. Drop the provider or router namespace: `zai-coding-plan/glm-5.3-flash` becomes `glm-5.3-flash`, `us.anthropic.claude-opus-5-5` becomes `claude-opus-5-5`, `deepseek/deepseek-v4.1-flash-1017` becomes `deepseek-v4.1-flash-1017`.
  2. Join the version numbers with dots, whether the upstream or the serving provider writes them with dashes: `claude-opus-5-5` becomes `claude-opus-5.5`, and `deepseek-v4-1-flash-1017` becomes `deepseek-v4.1-flash-1017`. Only the version segment changes. A date or revision block, any numeric block of four or more digits, keeps its dash: `claude-haiku-4-5-20251001` becomes `claude-haiku-4.5-20251001`.
  3. Drop a serving-tier suffix, which selects speed or queue priority rather than a different model. A provider that lists both `deepseek-v4.1-flash` and `deepseek-v4.1-flash-fast` serves one model twice, so the trailer names `deepseek-v4.1-flash`; the same holds for `-highspeed` (`Kimi-K2.7-Code-Highspeed` → `Kimi-K2.7-Code`) and `-ultraspeed` (`mimo-v2.6-pro-ultraspeed` → `mimo-v2.6-pro`). Confirm the tier by finding the provider's listing of the bare ID; if no such listing exists, the suffix may be part of the model's name and stays. Family words that describe the model stay wherever they sit: `flash`, `flashx`, `lite`, `mini`, `code`.
- Convert only the dashes inside the version segment; the dashes between name parts stay. Shortening a name is not normalization: keep every version and revision component (`deepseek-v4.1-flash-1017`, not `deepseek-v4.1-flash`). Dropping a serving tier (step 3) is the one exception, because the tier is not part of the model.
- When you cannot tell how the upstream spells the ID, check another provider's config for the same model, the harness model catalog, or the vendor's docs. If none of those settles it, ask the user instead of guessing.
- List a `<tool>` only for a specialized analysis tool the agent ran to produce the change (e.g. `coccinelle`, `sparse`). Never list basic tooling such as git, compilers, editors, or test runners; usually the trailer has no tools.
- Place it in the footer (the last paragraph) of the commit message. `--trailer` does this.
- Never add `Signed-off-by` on behalf of the AI; DCO certification is human-only (the Linux kernel's AI coding assistant guidance says the same).

## Git Safety Protocol

- NEVER update git config
- NEVER run destructive commands (--force, hard reset) without explicit request
- NEVER skip hooks (--no-verify) unless user asks
- NEVER force push to main/master
- If a hook rejects the commit, no commit was created: fix the problem, re-stage, and run `git commit` again. Do not `--amend`; that would rewrite the previous commit.
