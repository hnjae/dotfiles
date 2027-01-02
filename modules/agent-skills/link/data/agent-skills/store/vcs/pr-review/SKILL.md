---
name: pr-review
description: "House rules for posting comments on a pull request: AI attribution, language, and approval outside the user's repositories. Use whenever you post or edit a review, an inline comment, a reply, or a conversation comment on a pull request. Not a guide to what to review."
---

# Pull Request Comments

Comments go out under the user's account, so each one must say who wrote it.

## Attribution

Choose the form for each comment by where its content came from:

- **You worked it out on your own**: start the comment with this line, then a blank line. Being asked to review, or getting the user's approval to post, does not change this.

  ```markdown
  > Reviewed and written by an AI agent (`claude-code:claude-opus-5.5`), not by the account owner.
  ```

- **The user shaped it**, by raising the point, deciding the position it takes, or revising the draft with you: leave that line out and end the comment with a trailer, after a blank line.

  ```markdown
  Assisted-by: claude-code:claude-opus-5.5
  ```

Write `<harness>:<model>` by the format rules under "AI Assistance Attribution" in the `git-commit` skill. Its rules on when to add the trailer apply only to commits.

Mark every comment, including each inline comment of a review and each reply: readers meet them in separate threads and notifications, without the review body.

## Posting

- Write in English unless the user asks for another language. Invoke the `technical-writing` skill first and follow its rules.
- If the base repository is not owned by the user's account, show the user the full text of the comments and get their approval before you post or edit them. For a pull request from a fork, the base repository is the upstream repository.
