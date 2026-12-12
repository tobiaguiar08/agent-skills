---
description: "Multi-agent specialist review: spawns seven isolated agents (security, correctness, test quality, SOLID/simplicity, overengineering challenge, style, plan-metadata leakage) over one pinned diff and aggregates them into a single severity-ranked report. Pass --only=<names> to run a cheaper subset instead of all seven. Explicit-invocation only: run this ONLY when the user types /review-team or names it directly. Never infer on your own that a change is 'critical or complex' and proactively run this instead of a lighter review -- that judgment belongs to the user, not to you. For routine diffs the user has not flagged this way, use /code-review or parallel-review instead."
argument-hint: "[--only=vertical,vertical,...] [target]"
allowed-tools: ["Bash", "Glob", "Grep", "Read", "Task"]
---

# Review Team

Run the review-team specialists in parallel over one pinned diff, then produce a single
aggregated, severity-ranked report. All seven run by default; pass `--only=<names>` to run a
cheaper subset when the full seven aren't worth it for this change. Use this for changes you
have already judged critical or
complex -- security-sensitive, architecture-sensitive, or otherwise high-stakes. For routine
diffs, use the lighter `/code-review` command instead. If you specifically need a diff checked
against a Jira ticket or spec, rather than against coding standards, use the `parallel-review`
skill instead or in addition to this one.

**Arguments (optional):** "$ARGUMENTS"

## Step 0 -- Parse arguments

"$ARGUMENTS" may contain, in any order, separated by whitespace:

- an `--only=<list>` flag, where `<list>` is a comma-separated selection from these seven
  vertical names: `security`, `correctness`, `tests`, `solid-simplicity`, `overengineering`,
  `style`, `metadata-leakage`. The full agent name (e.g. `review-security`) is also accepted --
  normalize by stripping a leading `review-` if present.
- a target: a branch, tag, SHA, or commit range.

If a token after normalization is not one of the seven known vertical names and is not a flag,
treat it as the target. If more than one token looks like a target, or an `--only=` value
contains an unrecognized name, stop and tell the user exactly what was invalid -- do not guess.

If no `--only=` flag is given, the selected set is all seven verticals (unchanged default
behavior). `--only` exists to cut cost when running the full seven isn't worth it for this
change -- do not second-guess the user's selection or add verticals they did not ask for.

## Step 1 -- Resolve scope

If a target was given (branch, tag, SHA, or commit range), resolve every endpoint to an explicit
SHA once via `git rev-parse --verify <ref>`. If any ref fails to resolve, stop, report verdict
`NEEDS INFO` naming the bad ref, and do not spawn any agents.

If no target was given, default to a working-tree review:

1. Run `git status --porcelain` to list untracked and modified files.
2. Run `git diff HEAD` to capture the tracked-file diff.
3. Write both, plus the full contents of every untracked file, to one snapshot file using shell
   redirection only (`>` and `>>`), for example `SNAP="/tmp/review-team-$$.txt"`. Do not use the
   Write or Edit tools for this -- this repo has an active PreToolUse hook that denies any
   Write/Edit/MultiEdit whose content contains non-ASCII bytes, and a real diff or file often
   does. Plain shell redirection is not subject to that hook.

Confirm the diff (working-tree or named-target) is non-empty. If it is empty, stop, report
verdict `NEEDS INFO`, and do not spawn any agents.

## Step 2 -- Spawn the selected specialists in parallel

In one turn, spawn every agent in the Step 0 selection via the Agent tool (all seven by default,
or only the ones named in `--only`). Give every one of them the identical scope from Step 1:
either the snapshot file's path (working-tree mode) or the exact resolved `git diff <sha>..<sha>`
command (named-target mode). Tell each one explicitly that the snapshot or pinned command is
authoritative and that any live file reads it makes are for context only. Do not let the spawned
agents share context with each other.

- `review-security`
- `review-correctness`
- `review-tests`
- `review-solid-simplicity`
- `review-overengineering`
- `review-style`
- `review-metadata-leakage`

With no `--only` flag, spawn all seven regardless of what the diff touches -- this command is
reserved for changes already judged critical, so the cost of running all seven every time is
accepted by default rather than adding automatic conditional gating. `--only` is the explicit,
user-requested way to narrow that cost; it is not automatic gating.

## Step 3 -- Aggregate

Collect the reports from whichever specialists ran. Merge findings that describe the same
underlying defect -- same file with an overlapping line range, or the same function/symbol --
into one entry, even when the
exact line numbers differ slightly. A merged entry keeps the highest severity among its
contributors and tags every contributing vertical, with each contributor's reasoning kept as a
short sub-bullet. Do not merge findings from different verticals that merely touch the same file
for unrelated reasons.

Combine every vertical's Strengths section into one, deduplicating overlapping praise. Omit the
whole Strengths section if every vertical came back empty.

## Step 4 -- Verdict and report

Compute the verdict:

- `NEEDS CHANGES` -- any Critical or Major finding exists, in any vertical.
- `PASS` -- only Minor findings, or none.
- `NEEDS INFO` -- Step 1 could not resolve a target or the diff was empty (this case reports and
  stops before Step 2 runs).

Present the report in this shape:

```
# Review Team Report

## Scope
Target: <working tree vs HEAD | resolved SHA range>
Files: <count>
Verticals: <all seven | comma-separated list actually run> (<N> skipped via --only, if any)

## Findings
- **[Critical|Major|Minor]** `file:line` [vertical, vertical] -- one-line summary
  - Why it matters: ...
  - Fix: ...
(most severe first)

## Strengths
(if any)

## Verdict
PASS | NEEDS CHANGES | NEEDS INFO
Findings: N Critical, M Major, K Minor
```
