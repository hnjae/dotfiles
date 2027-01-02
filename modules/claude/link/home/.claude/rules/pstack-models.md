# pstack model configuration

Per-role model overrides for pstack skills. Each pstack SKILL.md names its defaults in a Models section; the values here override those defaults. Delete a line to fall back to the skill default. A value of `inherit-parent` or `auto` runs that role on the parent session's model (the `Agent` call omits `model`); an alias entry in a panel list still counts toward that panel's fan-out. A model may carry a reasoning effort, as in `opus @xhigh` (levels: low, medium, high, xhigh, max); the role's subagent then runs at that level, each entry of a panel list on its own. `default effort` sets the level for a value without one; `session` uses the runtime's platform mapping to start from the parent session's effort. `session hook: off` stops the pstack routing hook from injecting the poteto-mode mandate; any other value, or no line, leaves it on.

`opencode` is not an `Agent` model slug: never pass it as `model`. A role or panel seat whose value is `opencode` runs as a T3 Code child through `delegate_task` instead of the `Agent` tool, with `target` `{ "providerInstanceId": "opencode", "model": "litellm/deepseek/deepseek-v4.1-flash-1214" }`. A `@<level>` suffix becomes `target.options.variant` (`low`, `medium`, or `high`) instead of the `Agent` effort field; `@xhigh` and `@max` map to `high`, and a value with no suffix omits `variant`.

- Its `task` keeps the poteto kickoff (first line `Read <poteto-mode skill folder>/worker.md before anything else.`, then the goal and the task) and names the directory it works in by absolute path: the child sees nothing of this conversation.
- A seat that only reads (a reviewer, a judge) passes `isolation: "worktree"` when the work it reads is committed. T3 runtime modes pause for human approval rather than blocking writes, so a separate checkout is what keeps the parent's files unchanged. A worktree starts from the parent commit without uncommitted edits, so for uncommitted work run it in the shared checkout, forbid edits in `task`, and check `git status` after it returns.
- A seat the skill gives its own checkout (an arena runner) passes `isolation: "worktree"`.
- T3 keeps a child's worktree and its `t3/*` branch after the child finishes, even after the child thread is deleted (seen 2026-12-20). Once you have the result, remove both with `git -C <repo> worktree remove <path>` and `git -C <repo> branch -d <branch>`, but only when the worktree's `git status` is empty and its branch has no commits missing from the parent branch; otherwise list the path and branch in your reply and leave them. In a repository with submodules `worktree remove` needs `--force`, which is safe only after that check.
- In a panel each `opencode` entry is its own seat; the two differ only by effort, so count them as one model family when judging diversity. Review its result and diff as you would a subagent's.
- Where `delegate_task` is not available (a Claude session outside T3 Code), run the seat with the `Agent` tool on `sonnet` at the same effort.

`fable` runs only when the user names it for the task: it sits in no panel, and two failed xhigh runs do not escalate to it.

This sheet lives in `~/.claude/rules/` so it loads in every Claude session without an import line in the `CLAUDE.md` shared with other agents. Rerunning `/setup-pstack` writes a second sheet at `~/.claude/pstack-models.md` without the `opencode` lines; edit this file instead.

feature, refactoring: opencode @high
bug-fix: opus
perf-issue: opus
hillclimb: opus
judgment and prose: opus
strongest judgment: fable
arena runners: opus, opencode @high, opencode @medium
arena cross-judge pool: opus, opencode @high, opencode @medium
swarm workers: opus
interrogate reviewers: opus, opencode @high, opencode @medium
thermos reviewers: opus
no-comments reviewer: opus

default effort: session
session hook: on
