# pstack model configuration

Per-role model overrides for pstack skills. Each pstack SKILL.md names its defaults in a Models section; the values here override those defaults. Delete a line to fall back to the skill default. A value of `inherit-parent` or `auto` runs that role on the parent session's model (the `Agent` call omits `model`); an alias entry in a panel list still counts toward that panel's fan-out. A model may carry a reasoning effort, as in `opus @xhigh` (levels: low, medium, high, xhigh, max); the role's subagent then runs at that level, each entry of a panel list on its own. `default effort` sets the level for a value without one; `session` uses the runtime's platform mapping to start from the parent session's effort. `session hook: off` stops the pstack routing hook from injecting the poteto-mode mandate; any other value, or no line, leaves it on.

`maki` is not an `Agent` model slug: never pass it as `model`. A role or panel seat whose value is `maki` is dispatched through the `maki-subagent` skill instead of the `Agent` tool. Its brief keeps the poteto kickoff (first line `Read <poteto-mode skill folder>/worker.md before anything else.`, then the goal and the task), runs from the directory or worktree the task owns, and runs in the background. In a panel it is one seat from a non-Claude model family. Review its result and diff as you would a subagent's.

This sheet lives in `~/.claude/rules/` so it loads in every Claude session without an import line in the `CLAUDE.md` shared with other agents. Rerunning `/setup-pstack` writes a second sheet at `~/.claude/pstack-models.md` without the `maki` lines; edit this file instead.

feature, refactoring: maki
bug-fix: opus
perf-issue: opus
hillclimb: opus
judgment and prose: opus
strongest judgment: fable
arena runners: opus, fable, maki
arena cross-judge pool: opus, fable, maki
swarm workers: opus
interrogate reviewers: opus, fable, maki
thermos reviewers: opus
no-comments reviewer: opus

default effort: session
session hook: on
