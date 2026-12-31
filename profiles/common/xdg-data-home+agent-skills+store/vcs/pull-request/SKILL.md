---
name: pull-request
description: "House rules for writing a pull request: language, title format, branch name, body length, the repository's template, AI attribution, and approval outside the user's repositories. Use whenever you create or edit a pull request."
---

# Pull Request

- Write the title and body in English unless the user asks for another language. Apply the `writing-docs` rules for what a text holds and how its prose reads. Skip its rules about which documents a repository keeps and where each fact is filed.
- Write the title in the Conventional Commit format that the `git-commit` skill uses.
- Name the head branch `<type>/<short-description>`: the Conventional Commit type of the title, then two to five lowercase words joined by hyphens that name the change, e.g. `fix/daemon-identity-errors`. If the repository documents another scheme, use that one.
- If a tool generated the branch name (e.g. `t3/...`), rename the branch with `git branch -m` before the first push. If the branch is already pushed, keep its name: a rename can close or orphan an open pull request.
- Write the body as a briefing that a reviewer can read in under a minute. Do not paste logs, commit lists, or metric tables; link to them.
- If the repository has a pull request template, fill in the body with that template.
- When an agent edited any change in the pull request, end the body with the `Assisted-by:` line that the `git-commit` skill defines for commits. Never credit an AI as a co-author.
- If the base repository is not owned by the user's account, show the user the title and body and get their approval before you open or edit the pull request. For a pull request from a fork, the base repository is the upstream repository.
