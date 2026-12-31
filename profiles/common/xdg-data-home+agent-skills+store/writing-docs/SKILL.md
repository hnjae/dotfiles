---
name: writing-docs
description: What belongs in a README, a guide, or a file under `docs/`, and how `docs/spec/` and `docs/architecture/` divide intent. Use before writing or editing any of them, including in a repository without `docs/`. The intent-driven-development and intent-docs-review skills read it first.
---

# Writing Docs

## Any documentation

READMEs, guides, and `docs/` hold only what a reader cannot get from the code, `--help`, a spec, or another doc. In `docs/` files, use Mermaid for diagrams. When you write or edit English text in any of them, invoke the `technical-writing` skill first: it holds the rules for sentences.

- Keep: the purpose and boundaries, the rationale and rejected alternatives, contracts callers depend on, one-time manual steps (bootstrap) the code cannot perform, and gotchas that are costly to rediscover.
- Drop: option, flag, mount, port, or dependency lists, what a module does line by line, diagrams of code flow, and generic steps (deploy, rollback, status checks).
- Give a guide one purpose: teach by example, give the steps to a goal, list facts for lookup, or explain why. Put content with another purpose in its own document and link to it.
- State a fact once and link to it elsewhere. Before deleting a section, search for code comments that point at it.

## Intent docs

Intent docs carry intent across sessions: future agent sessions and the user read them instead of reconstructing intent from code. A repository opts in by having `docs/spec/` or `docs/architecture/`. Never create either unless asked: creating one opts the repository into intent-driven development for every later change, and that choice belongs to its owner.

### What each tree holds

- `docs/spec/`: user-facing specs, one file per subject. Its `README.md` indexes them and does not aggregate them. Specs state what the product must guarantee externally: user and API behavior, requirements, permissions, states, errors, validation, limits, constraints, edge cases, and acceptance criteria.
- `docs/architecture/`: the durable structural contracts that enforce those guarantees: ownership and responsibility boundaries, dependency direction, cross-component flows, lifecycle, persistence, transactions, consistency, concurrency, idempotency, ordering, infrastructure boundaries, authorization enforcement, security, observability, operations, failure handling, and recovery. Leave mechanisms (class or module decomposition, internal data flow, value representation, event wiring, dependency-injection style, test-harness structure) to implementation unless the mechanism is itself a cross-component constraint. Leave out a rule that a compiler, type, or lint check already enforces, such as a forbidden import between directories; if such a check is possible but missing, write the rule and propose the check.
- Architecture is a normative contract for future implementation, not a description of existing code. State its rules with terms such as `must`, `must not`, `owns`, `is responsible for`, `only through`, `guarantees`, and `enforces`.
- Intent docs constrain only what callers or other components durably depend on; everything else stays free to change.
- Both trees describe the intended end state, never current implementation, progress, milestones, migration phases, or partial plans, because readers treat these docs as the definition of intended behavior and would read progress or plans as intent.

### Placing a fact

What the product must guarantee externally is spec. The durable structural contract that enforces a guarantee is architecture. When a fact is both, spec states the guarantee and architecture states what enforces it. If neither, it belongs in code, not in docs.
