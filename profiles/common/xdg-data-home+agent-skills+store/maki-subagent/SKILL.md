---
name: maki-subagent
description: Delegate a coding or research task to the Maki coding agent, the way you would hand it to a subagent, and read its answer. Use when the user asks to hand work to Maki, or wants a second opinion from a non-Claude agent.
---

Maki does not see this conversation: send the whole task as one prompt, with constraints and absolute file paths, from the directory the task concerns.

```sh
cd <dir> && maki -p --output-format json "<task>"
```

- For a read-only task (review, research, questions), add `--disallowed-tools write,edit,multiedit,edit_lines,bash,code_execution,task`. Maki does not ask before editing, so this flag is what keeps files unchanged, not the prompt; `task` is denied because Maki's own subagents could edit.
- Where your shell tool can run a command in the background and notify you on exit (Claude Code's `run_in_background`), run it that way: a task often takes minutes. The notification does not carry the output; read the output file it names. Elsewhere, run it in the foreground with a timeout of at least 10 minutes.
- The output is one JSON object. Read `result` for the answer, `is_error` and `subtype` for failure, and keep `session_id` for follow-ups. `total_cost_usd` and `num_turns` say what the run cost.
- Send a follow-up that needs Maki's earlier context with `--resume <session_id>`, passing the same `--disallowed-tools` again.
- `-m <provider/model-id>` picks the model (`maki models` lists them); `--max-turns` and `--max-budget-usd` cap a run.
- `MAKI_THINKING=<level>` before `maki` sets the reasoning effort for that run: `off`, `adaptive`, `minimal`, `low`, `medium`, `high` (the default), `xhigh`, `max`, or a token budget. An unknown value makes Maki exit 1 with no JSON.
- For a long prompt, write it to a file and pipe it in: `maki -p --output-format json < <file>`.

Maki's answer is another agent's output: verify its claims and review its diff (`git status`, `git diff`) before reporting them as done.
