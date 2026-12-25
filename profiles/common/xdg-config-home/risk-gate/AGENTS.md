# Risk gate policy

The `risk-gate` plugins of pi, OpenCode, maki, and dsh read these files. Before a tool call runs, each plugin sends the call to a decision model and asks the user about a risky one.

- Each agent reads the files once, when it loads the plugin. After an edit, restart the agent.
- If a file is missing or unusable, the plugins ask the user about every call that they review.
- `instructions.md` must contain `{{rules}}`; the plugins replace it with the `description` of each rule. The plugins send the rest of the file to the model, so do not put comments in it.
- The user sees the `value` of a rule in the approval prompt.
- pi can use only the `model` that `extensions/litellm.ts` registers. To change `model`, change it there too.
- maki connects only to the hosts in `net_hosts` of its `plugin.toml`. To change the host in `base_url`, change it there too.
- The list of tools that skip the review stays in each plugin, because each agent names its tools differently.

`risk_threshold` was measured on 2026-12-25 on 122 labelled calls: safe calls scored at most 0.38 and risky calls at least 0.51. It is below that gap because an extra question costs less than a missed call. If you change `model`, `instructions.md`, or a rule, measure it again.

The plugins run an edit of an ordinary project file without a review. `always_review_directories` and `always_review_files` name the project files whose edits they do review, because such a file can later run code or configure a tool. The plugins do not send these lists to the model. The lists follow the [protected paths of Claude Code](https://code.claude.com/docs/en/permission-modes#protected-paths), plus the directory of each agent.
