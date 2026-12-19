# pstack model configuration

Per-role model overrides for pstack skills. Each pstack SKILL.md names its defaults in a Models section; the values here override those defaults. Delete a line to fall back to the skill default. A value of `inherit-parent` or `auto` runs that role on the parent session's model (the `Agent` call omits `model`); an alias entry in a panel list still counts toward that panel's fan-out. A model may carry a reasoning effort, as in `opus @xhigh` (levels: low, medium, high, xhigh, max); the role's subagent then runs at that level, each entry of a panel list on its own. `default effort` sets the level for a value without one; `session` uses the runtime's platform mapping to start from the parent session's effort. `session hook: off` stops the pstack routing hook from injecting the poteto-mode mandate; any other value, or no line, leaves it on.

`maki` is not an `Agent` model slug: never pass it as `model`. A role or panel seat whose value is `maki` is dispatched through the `maki-subagent` skill instead of the `Agent` tool. Its brief keeps the poteto kickoff (first line `Read <poteto-mode skill folder>/worker.md before anything else.`, then the goal and the task), runs from the directory or worktree the task owns, and runs in the background. A `@<level>` suffix on `maki` becomes `MAKI_THINKING=<level>` on the `maki` command instead of the `Agent` effort field. In a panel each `maki` entry is its own seat; the two differ only by effort, so count them as one model family when judging diversity. Review its result and diff as you would a subagent's.

`fable` runs only when the user names it for the task: it sits in no panel, and two failed xhigh runs do not escalate to it.

This sheet lives in `~/.claude/rules/` so it loads in every Claude session without an import line in the `CLAUDE.md` shared with other agents. Rerunning `/setup-pstack` writes a second sheet at `~/.claude/pstack-models.md` without the `maki` lines; edit this file instead.

feature, refactoring: maki @xhigh
bug-fix: opus
perf-issue: opus
hillclimb: opus
judgment and prose: opus
strongest judgment: fable
arena runners: opus, maki @xhigh, maki @medium
arena cross-judge pool: opus, maki @xhigh, maki @medium
swarm workers: opus
interrogate reviewers: opus, maki @xhigh, maki @medium
thermos reviewers: opus
no-comments reviewer: opus

default effort: session
session hook: on
