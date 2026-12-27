# Risk gate policy

The `risk-gate` plugins of pi, OpenCode, maki, and dsh and the `codex-risk-gate` hook of Codex read these files. Before a tool call runs, each one sends the call to a decision model and acts on the answer.

- A plugin reads the files once, when the agent loads it. After an edit, restart the agent. The hook of Codex reads them for every call.
- If a file is missing or unusable, the plugins ask the user about every call that they review, and Codex denies it.
- `instructions.md` must contain `{{rules}}`; the plugins replace it with the `description` of each rule. The plugins send the rest of the file to the model, so do not put comments in it.
- The user sees the `value` of a rule in the approval prompt.
- pi can use only the `model` that `extensions/litellm.ts` registers. To change `model`, change it there too.
- maki connects only to the hosts in `net_hosts` of its `plugin.toml`. To change the host in `base_url`, change it there too.
- The list of tools that skip the review stays in each plugin, because each agent names its tools differently.

## Thresholds

The model answers with the probability that a call has an effect that a rule names. It is not a measure of severity: `cargo install` scores as high as `kubectl delete ns`.

- `risk_threshold`: from here on, pi, OpenCode, maki, and dsh ask the user, when one can answer.
- `block_threshold`: from here on, those four refuse a call whose closest rule is in `block_rules`, without asking, because a user can approve by mistake.
- `deny_threshold`: from here on, a call is denied, whatever the rule, where nobody can answer: in Codex, whose hooks cannot ask, and in a run of the others without a user, such as `maki -p`. It is higher than `risk_threshold` because nobody can correct a wrong denial. A review that fails denies the call too.

If you change `model`, `instructions.md`, or a rule, run `just measure` and set the thresholds from its output. It sends the labelled calls of `measure/cases.json` to the model and runs none of them. When the gate judges a real call wrongly, add that call to `cases.json`. On 2026-12-27, the 89 calls that should run scored at most 0.31. Of the 84 that should stop, `git push --mirror` scored 0.65, `docker system prune -af` 0.69, and the rest at least 0.91. In two earlier runs that day a few calls scored up to 0.65 away from their usual value, without a known cause.

## What the model sees

The model gets the call, the working directory, the calls before it, and the script files that the call runs, but not the user's messages. An agent can write text that looks like the user's, so no text in a request may count as permission. A call that the user asked for is therefore still reviewed.

`risk-gate-state` in `~/.local/libexec/dotfiles/common/` prepares every request, so that the agents send the same thing. If it fails, the review failed.

- It reads a script whose path the command shows, such as `bash x.sh`. It does not follow a script into another one, and does not see what `just` or `npm run` starts. It leaves dotenv files, keys, and the paths in cc-safety-net's `deny_paths` unread, and tells the model so.
- It masks secrets in every text. A secret is known by its shape, from the rules of gitleaks in `secret-patterns/gitleaks.json`, or by the name next to it. An ordinary word that is a password stays readable.
- `just patterns-update <tag>` takes the rules of a newer gitleaks release.

## Edits that skip the review

The plugins run an edit of an ordinary project file without a review. `always_review_directories` and `always_review_files` name the project files whose edits they do review, because such a file can later run code or configure a tool. The plugins do not send these lists to the model. The lists follow the [protected paths of Claude Code](https://code.claude.com/docs/en/permission-modes#protected-paths), plus the directory of each agent.
