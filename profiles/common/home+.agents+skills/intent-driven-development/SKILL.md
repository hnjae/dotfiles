---
name: intent-driven-development
description: Keep `docs/spec/` and `docs/architecture/` as the source of intent while making an implementation change (also called spec-driven development). Use for any implementation change (feature, bug fix, refactor, maintenance) in a repository that has either directory — read the intent docs first, update them when the contract changes, write a failing contract test when the change needs regression coverage, then implement. Not for creating `docs/spec/` or `docs/architecture/` in a repository that lacks them (only when the user asks), and not for a comprehensive review of both trees (that is intent-docs-review, which runs only when the user invokes it; suggest it instead of starting it).
---

# Intent-Driven Development

A repository opts in to this workflow by having `docs/spec/` or `docs/architecture/`. The `writing-docs` skill defines what each tree holds, where a fact belongs, and why neither tree is created unasked.

## Workflow

Apply the steps in order. Steps 1 and 4 always apply; steps 2 and 3 apply only as their conditions say.

1. **Read first.** Invoke the `writing-docs` skill, then read the relevant `docs/spec/` and `docs/architecture/` files. They define intended behavior: when code and docs disagree, the docs win unless the request changes them. If the disagreement is outside the request's scope, report it instead of resolving it.
2. **Update the docs.** If the user-visible contract changes, update `docs/spec/`. If ownership, boundary, identity, or lifecycle intent changes, update `docs/architecture/`. Skip this step when implementing an already documented end state, fixing a bug within documented behavior, narrowing a non-contract API, refactoring within a single owner, or doing maintenance that changes neither runtime behavior nor architecture intent. If the change belongs in a tree the repository lacks, report that instead of creating the tree.
3. **Test first.** If the change needs regression coverage, write a focused contract test before the implementation, and when practical confirm it fails for the expected reason. Skip the new test when existing tests already exercise the changed behavior and would catch its regression, or when the only practical assertions would be incidental (typical for docs, formatting, and mechanical changes); verify those manually. When parser behavior or another documented contract changes, add the test.
    - Assert durable contracts: accepted commands and options, input validation, exit status, machine-readable output formats, documented ordering, error kinds, persisted data schemas. Internal tests may cover durable internal boundaries, never private implementation.
    - Never make incidental or environment-sensitive details the primary assertion: prose, logs, whitespace, wrapping, colors, large snapshots, private names or paths, source patterns, call paths, unspecified ordering, timing outside a performance contract, timestamps, random values, third-party rendering. CLI help tests may check that documented commands and options are visible, not their wording.
4. **Implement and re-review.** Implement, confirm the focused and relevant tests pass, then re-read the intent docs against the result. Fix drift this change introduced; report the rest.

Land the docs, tests, and implementation of one change in one commit, so the default branch never documents behavior that does not exist. On a non-default branch, separate commits merged together are fine when the user asks for docs first.
