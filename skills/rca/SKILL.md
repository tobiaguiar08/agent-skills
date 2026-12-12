---
name: rca
description: Fix a bug with a root-cause analysis and an evidence pack (repro test, root cause, fix commit, negative control, before/after logs). Use when the user asks to fix, debug or root-cause a defect that reproduces deterministically, such as a logic error, a NULL dereference, a wrong return value or a bad state transition. Not for races, timing or intermittent bugs.
---

# RCA: fix a bug with evidence

## Scope

Deterministic bugs: the same input gives the same failure every run.
Logic errors, NULL or out-of-bounds access, wrong branch, bad state
transition, wrong error handling.

Out of scope: races, timing, intermittent or field-only failures. If
the bug does not reproduce deterministically, stop and report that,
with what you tried. Do not continue on a guess.

## Steps

1. **Reproduce.** Write the smallest test that fails because of the
   bug, at the lowest layer that shows it (host unit test before
   target). Run it and save the output as `before.log`. A failure for
   any other reason (build error, wrong setup) is not a repro.

2. **Prove it needs a fix.** State the expected behaviour and its
   source: spec, datasheet, API contract, existing test, or the user.
   If the "bug" is correct behaviour, stop and report that.

3. **Find the root cause.** Trace back from the symptom to the first
   place the code made a wrong decision. Instrument and read the real
   state; do not guess from reading code. Then ask: is the state that
   triggered the symptom legitimate?
   - Legitimate: handle it where the code broke.
   - Should never exist: find what produced it. A check at the symptom
     site hides the bug. Guards, retries, clamps and swallowed errors
     are the usual ways to hide one.

   Write the root cause as one sentence: file:line, the wrong
   decision, and why it is wrong.

4. **Attack the premise after two failed fixes.** If two fixes that
   share one assumption fail, stop fixing. Write the assumption down
   as one sentence. Find an observation that would come out
   differently if it were false, and make it. No third fix until that
   is done.

5. **Fix.** The smallest change at the root cause. Search for the same
   fault elsewhere and list each site in the pack. Fix only the ones in
   scope; report the rest.

6. **Verify.**
   - Repro test passes. Save the output as `after.log`.
   - Negative control: revert only the fix, keep the test, rerun. The
     test must fail again, the same way as `before.log`. Save the
     output as `negative-control.log`. If it passes, the test does not
     cover the bug: go back to step 1.
   - The rest of the test suite still passes.

7. **Commit.** Test and fix in one commit, so every commit stays green
   and bisectable (`commits.md`). Use the `generate-commit-message`
   skill, with a `Fixes:` trailer when the commit that introduced the
   bug is known.

## Evidence pack

Write to `.local/rca/<short-slug>/` in the repo root (never committed,
see `project-context.md`):

- `README.md`: the symptom, the repro command, the expected behaviour
  and its source, the root cause sentence, the fix commit SHA, other
  sites with the same fault, and anything not verified.
- `before.log`, `after.log`, `negative-control.log`: raw output, not
  edited.

The pack is complete only when all three logs exist and match the
claims in `README.md`. Report a missing item as unverified.

## Report

Root cause sentence, fix commit SHA, the pack path, and the pass/fail
line from each log. Nothing more.
