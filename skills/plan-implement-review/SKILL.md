---
name: plan-implement-review
description: >
  The full delivery workflow for real, non-trivial implementation work: plan first, have the
  plan challenged by the reviewer subagent, then implement phase-by-phase with per-phase code
  review before each commit, escalating through model tiers on repeated failure. Use in dev
  mode for any task that is multi-step, will be committed, or is relied on afterwards. Do NOT
  use it for trivial one-liners, quick edits, or throwaway/exploratory work — those skip
  straight to doing the work (with the lightweight implementation-review gate where it applies).
  Supersedes running implementation-review alone for substantial tasks.
---

# Plan → Implement → Review

Real work is delivered as: a reviewed plan, then bisectable phases, each implemented, reviewed,
and committed. Writing code is not "done" when it runs — it's done when a phase passed review
and landed as a clean commit.

## Scope gate (decide this first)

**Use this full workflow when** the task is any of: multi-step, spans more than one or two
files, changes an interface/contract, touches low-level/security-sensitive code, or will be
committed and relied on afterwards.

**Skip it — just do the work directly** when the task is genuinely small or disposable: a
one-line fix, a rename, a config tweak, a one-off debug/exploration script whose output is read
once and discarded. Small kept changes still get the lightweight `implementation-review` gate
before "done"; throwaway work gets nothing. When unsure, err toward the full workflow.

## Phase 1 — Plan

Produce a written plan divided into **self-contained, easy-to-bisect phases**. For each phase
state:

- **What** it does and **why** (the design intent, not restating the diff).
- **Commit?** — whether the phase becomes its own commit, or is explicitly a "no commit" phase
  (e.g. pure investigation, or a step folded into a later commit). Each committed phase must
  leave the tree building and passing tests on its own.
- **Starting model tier** — `low` (haiku), `mid` (sonnet), or `high` (opus). Default `low`.
  A phase that is inherently complex or high-risk may **start** at `mid` or `high`, skipping
  lower rungs.

**Write each phase detailed enough that a low-tier model can implement it mechanically** —
exact files, functions, expected behaviour, and how to verify (build/test commands). If the
overall task is large or complex, say so explicitly and set higher starting tiers accordingly.
The plan is the contract handed to the implementer subagent; underspecification is the main
cause of wasted retries.

Keep planning metadata out of the eventual code and commits (see `coding-principles` and
`generate-commit-message`) — "phase" language lives in the plan only, never in the artifacts.

## Phase 2 — Plan review (mandatory, before any code)

Delegate the plan to the `reviewer` subagent and ask it to **challenge the plan**, not the
code (there is none yet). It should check: are phases genuinely self-contained and bisectable?
Are boundaries right (no feature mixed with unrelated refactor)? Is any phase underspecified
for its assigned tier? Are risks/assumptions surfaced? Is anything missing (tests, docs,
migration)?

Revise the plan until the reviewer's critical/high concerns are resolved. Only then implement.
If plan and reviewer don't converge after ~3 revision rounds, stop and bring the disagreement
to the user rather than looping.

## Phase 3 — Implement each phase (tiered, with retry/escalation)

Set up a per-task scratch dir: `.local/pir-<task>/`, where `<task>` is a short slug for this
task (e.g. `add-uart-driver`). Create it if needed, and confirm `.local/` is actually
git-ignored (`git check-ignore .local`) before writing — it must never be staged or committed.
Failure logs and helper artifacts live here.

For each phase, in order, delegate to the implementer subagent at the phase's current tier:

- `low` → `implementer-low` (haiku)
- `mid` → `worker` (sonnet) — `worker` has no built-in implementer contract, so the task you
  give it must include the same rules the dedicated implementers carry inline: implement the
  phase exactly without expanding scope, stop and report if the spec looks wrong, and end with
  the `SUCCESS`/`STUCK` output format (Completed / Files Changed / Verification / If STUCK).
- `high` → `implementer-high` (opus)

Give the subagent: the phase spec, the relevant `coding-principles` / language-standards rules,
the exact verify commands, and, on any attempt after the first, the accumulated failure log.

**Exception:** a phase that touches a file in `coding-principles`' critical-zones list is not
delegated to any of the above, regardless of its assigned tier. Per `dev-mode`'s confirmation
rule, the orchestrating session (this session) implements it directly, so the required
per-instance confirmation can happen in real time. Phase 4 review still applies unchanged.

Note the intentional asymmetry: a phase that starts at `low` can get up to 9 attempts before
the hard stop; one that starts at `high` gets only 3. That is by design — complex phases get
fewer blind retries, not more.

**A phase attempt FAILS when** it doesn't build/run, its verify tests fail, or it can't satisfy
the per-phase code review's critical/high findings (Phase 4).

**Retry + escalation policy:**

1. Up to **3 attempts per tier**. **Each attempt is a fresh-context subagent** (never reuse a
   stuck context).
2. After every failed attempt, **the orchestrator (this session)** appends a record to
   `.local/pir-<task>/phase-<n>.log`, sourced from the subagent's `## If STUCK` block (the
   only part guaranteed to survive its isolated context): which tier, what was tried, and the
   exact wall hit (build error, failing test, unmet review finding). Add larger artifacts
   (diffs, logs) as separate files under `.local/pir-<task>/` when they'd help the next attempt.
3. Every subsequent attempt — same tier or the next — receives the full cumulative failure log
   as context so it doesn't repeat dead ends.
4. A tier that exhausts its 3 attempts **escalates one tier up** (low → mid → high), carrying
   the log.
5. If the **high tier (opus) exhausts its 3 attempts, STOP** and report to the user: what was
   tried across all tiers, the current wall, and options (re-scope the phase, manual fix,
   relaunch). Do not keep grinding.

## Phase 4 — Per-phase code review (before the commit)

Every **code-producing** phase is reviewed when it is implemented — including phases that will
be folded into a later commit rather than committed immediately. Only pure-investigation /
"no code" phases skip review.

The entry contract is: the implementation builds, and its verify tests pass. If a phase
legitimately has no runnable test (per `coding-principles`, some changes can't be tested), the
contract is build-only plus reviewer confirmation — the implementer must say so rather than
stalling or fabricating a test result.

When that contract is met, delegate the changed files to the
`reviewer` subagent (per the `implementation-review` skill: name the files, the axes
— security / readability / best practices — and ask for severity-ranked findings).

- **Critical / High:** must be fixed before committing this phase. Feed the findings back to
  the implementer as the next attempt (counts against the retry policy above).
- **Medium / Low:** fix if cheap; otherwise note explicitly why deferred. Never silently drop.

## Phase 5 — Commit the phase

Once the phase passes review, commit it per the `generate-commit-message` skill (one logical
change, why-focused body, `-s`, no planning metadata). "No commit" phases are
skipped here. Then move to the next phase.

When the work revises an existing PR or branch history, it adds no commits unless the approved
plan says otherwise: fold changes into their owning commits via `git-structured-fixups` (or
`upstream-pr-revision` for an upstream PR).

## Finishing

When all phases are landed, summarise to the user: the phases delivered, any deferred
Medium/Low findings, any tier escalations that happened, and anything that stopped short. Leave
`.local/pir-<task>/` in place for reference; it is git-ignored and safe to delete.
