---
name: pull-request
description: "House rules for writing a pull request: language, title format, the repository's template, AI attribution, and approval outside the user's repositories. Use whenever you create or edit a pull request."
---

# Pull Request

- Write the title and body in English unless the user asks for another language. Apply the `writing-docs` rules for what a text holds and how its prose reads. Skip its rules about which documents a repository keeps and where each fact is filed.
- Write the title in the Conventional Commit format that the `git-commit` skill uses.
- If the repository has a pull request template, fill in the body with that template.
- When an agent edited any change in the pull request, end the body with the `Assisted-by:` line that the `git-commit` skill defines for commits. Never credit an AI as a co-author.
- If the base repository is not owned by the user's account, show the user the title and body and get their approval before you open or edit the pull request. For a pull request from a fork, the base repository is the upstream repository.
