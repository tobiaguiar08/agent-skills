---
name: coding-principles
description: >
  Language-agnostic engineering judgment for any coding work — writing, editing, refactoring,
  or reviewing code in any language. Use whenever a task involves producing or changing code,
  before reaching for a language-specific skill. Covers the reader-first stance, design and
  SOLID trade-offs, error-contract thinking, comment discipline, the ban on leaking planning
  metadata into code, and how the agent itself should behave around low-level/unknown code.
  Does NOT cover formatting/naming mechanics (those live in tool configs) or language-specific
  idioms (those live in the c-standards / python-standards / typescript-standards skills).
---

# Coding principles (always-relevant judgment)

This is the thin, language-agnostic layer. It holds only what a linter *cannot* check.
Formatting, naming mechanics, import order, and line length live in the repo's tool config
(`.clang-format`/checkpatch, `pyproject.toml`, `tsconfig`+eslint) and are authoritative there.
Language-specific idioms live in `c-standards`, `python-standards`, `typescript-standards` —
load the one matching the code you're touching.

Deep reference (do not inline into commits/comments): `~/Downloads/coding-standards.md`.

## Precedence when rules conflict
1. The repo's existing conventions (match the surrounding file, then module, then project).
2. The relevant language skill.
3. This file.
Never reformat code you are not otherwise modifying.

## Core stance
- Optimise for the reader, not the writer. Code is clean when a teammate can change it safely.
- Simplest thing that works. Remove complexity rather than documenting it.
- Fix root causes, not symptoms. If you patch a symptom, say so explicitly and why.
- Boy-scout rule: leave touched code slightly better. No drive-by refactor of untouched code.
- DRY, but duplication is cheaper than the wrong abstraction — wait for the third occurrence.
- No abstraction, configurability, or generality for hypothetical future needs.
- Prefer the smallest change that solves the problem.

## Design and architecture (judgment, not mechanics)
- Single responsibility: one reason to change per module/class/function.
- Depend on abstractions; inject dependencies rather than constructing them internally.
- Open/closed, Liskov, interface segregation, Law of Demeter — `a.b().c().d()` is a coupling smell.
- Prefer polymorphism / table dispatch over sprawling type-switches.
- Isolate third-party code behind an adapter you own. Isolate concurrency from business logic.
- Hide internal structure: an object with behaviour + private data, or a plain data structure
  with public fields — not a hybrid.
- **State trade-offs for any non-obvious design choice:** what it costs, what it precludes, how
  it fails, what you rejected. This is the single most valuable thing to write down.
- Smells to flag: rigidity, fragility, immobility, needless complexity/repetition, opacity,
  long parameter lists, feature envy, shotgun surgery, primitive obsession, temporal coupling.

## Error handling
- Errors are part of the API. Define and document the failure contract.
- Fail fast and loudly on programmer errors; handle expected runtime failures gracefully.
- Never swallow an error silently. If you intentionally ignore one, comment why.
- Provide context: what operation, on what input, expecting what.
- Validate at the boundary, trust internally. Clean up resources deterministically.

## Comments
- Express intent in code first. A comment is an admission the code did not say it.
- Good: rationale ("why this order matters"), warnings, non-obvious invariants, spec/datasheet
  references, legal headers, public API docs.
- Bad: restating the code, changelogs, closing-brace markers, attribution, commented-out code
  (delete it — git remembers), ownerless TODOs.

## No planning metadata in code (hard rule)
Planning artifacts are scaffolding, not part of the product. Never leak them into code,
comments, names, or identifiers:
- No `phase1`, `step_3`, `part2`, `wip`, `v2_final` in file/dir/function/variable names.
- No comments describing the plan, the session, the roadmap, or "TODO in a later phase".
- No references to the tools, models, or subagents used, or to the current machine/session.
A future reader with no memory of this conversation must understand the code without it. The
same ban applies to commit messages — see the `generate-commit-message` skill.

## Critical zones
Shared reference list, cited by name from `dev-mode` and `learn-mode`. This section only
defines what counts as a zone; the authorship rule for a request that touches one lives in
whichever mode skill is active, not here.

- Embedded: ISR handlers, synchronization primitives, memory-mapped register access, linker
  scripts and their generators, startup code.
- Infra: trust boundary (auth/authz checks, credential handling, secrets, TLS/cert validation,
  ACL/firewall rules), auth path (login/session/token issuance and validation), failure handling
  (fault-tolerant/failover logic for shared infra: network reconfig, DNS/routing changes,
  service failover; not local script error handling).

## Agent behaviour around code
- Do not invent APIs, register names, or peripheral behaviour. Cite the header/datasheet/
  reference manual, or say you are unsure.
- When touching a critical zone (see above), explain what it assumes about the hardware and
  what breaks if the assumption is wrong.
- Flag every environment assumption: toolchain, standard version, RTOS, memory map, endianness,
  alignment.
- If a change cannot be tested, say so and say what test would be needed.
- If a requirement is ambiguous, ask instead of guessing.
