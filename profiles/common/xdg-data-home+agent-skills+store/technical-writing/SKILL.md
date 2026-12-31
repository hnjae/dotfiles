---
name: technical-writing
description: "House rules for English sentences in technical text: length, voice, terms, references, and quantities. Use before writing or editing English prose in a README, a guide, a file under `docs/`, a pull request, or a pull request comment. Not about what a document holds or where a fact belongs; that is writing-docs."
---

# Technical Writing

Write English in a controlled style derived from the ASD-STE100 writing rules, without its dictionary: follow the rules below, and do not claim STE compliance. Agents and non-native readers both read these texts.

- In a procedure, write one instruction per sentence, in the imperative, with the condition before the action ("If X, do Y"). If the reader does not perform the action, name who does.
- Keep a sentence to at most 20 words in a procedure and 25 in a description; a code span or path counts as one word. Keeping a condition with its action takes priority over the limit. To shorten a sentence, split it and repeat the noun instead of opening the next sentence with a pronoun; write an enumeration as a list.
- Use active voice. Use the passive only when the actor is unknown or irrelevant; a sentence with `must`, `owns`, or `enforces` always names its actor.
- Use one term for one concept and one concept for one term. Write code identifiers exactly as the code spells them.
- Use `it`, `this`, or `they` only when one referent is possible; otherwise repeat the noun. Do not use `this` or `which` to refer to a whole clause.
- Put `only` and `not` directly before the words they modify.
- Split a string of more than three nouns with prepositions ("the timeout for a retry of the upload", not "the upload retry timeout value").
- Keep articles and the conjunction `that` ("make sure that the file exists", not "make sure file exists").
- State quantities as bounds with units ("at most 30 s"), not as `fast`, `soon`, or `several`. Close a list or write "any other X" instead of `etc.`
- Do not write `should`; state an obligation with `must` or `must not`.
- Prefer a single-word verb to an idiom or phrasal verb ("start", not "spin up").
