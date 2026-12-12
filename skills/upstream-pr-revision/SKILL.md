---
name: upstream-pr-revision
description: >
  Revise an open pull request on an upstream or open-source repo after review:
  pin the PR to the local branch, plan the fixes behind a review gate, fold
  them into their owning commits via git-structured-fixups, check upstream
  drift, hand the force-push command to the user, verify the pushed head, and
  draft one-line review replies. Use when a maintainer or reviewer comments on
  a PR the user opened against someone else's repo. Not for local history
  cleanup or private repos; use git-structured-fixups for those.
compatibility: >
  Requires git (2.38+), gh (authenticated), a POSIX shell, and the
  git-structured-fixups skill. Ships scripts/pr_pin_check. The agent cannot
  push (denied globally); the user runs the push.
---

# Upstream PR Revision

Revise an upstream PR without destroying history, bloating it, or pushing to the wrong branch.
The rewrite mechanics, artifacts, and retry lifecycle belong to `git-structured-fixups`; this
skill adds the PR-specific steps around them. Each step ends with a check; do not start the
next step until it passes.

Rules:
- The agent never pushes or force-pushes (denied globally). Never work around the denial
  (other git invocations, wrappers, `gh`). Hand the user the exact command.
- Never post on the upstream repo (replies, comments, reviews) without explicit user
  instruction in that turn.
- Never rewrite the PR branch in place; work on `tmp/rewrite-<branch>` with
  `backup/<branch>-<short-old-head>`.
- Change only what review asked for. Commit count and subjects stay the same unless the
  approved plan says otherwise.
- Do not rebase onto upstream just because it moved; only on conflicts or at the maintainer's
  request.
- Artifacts go under `.local/<task>/` of the outermost repo, per the `git-structured-fixups`
  artifact contract. Project inputs (remotes, validation commands, No-Go Zones) come from the
  project CLAUDE.md.

`pr_pin_check` is `<skill-dir>/scripts/pr_pin_check <pr-url>`, where `<skill-dir>` is the
directory that holds this SKILL.md. Run it
inside the PR repo with the full PR URL. Exit 0 prints
`remote=<r> branch=<b> head=<oid> base=<baseRefName>`; exit 1 prints `FAIL <what>: expected X,
got Y`; exit 2 is a usage or `gh` error. It checks: PR open, current branch is the PR head
branch, exactly one remote whose raw URL is the PR head repo, `branch.<b>.remote` agrees, the
remote tip and local HEAD both equal the PR `headRefOid`.

## Step 1: Pin the PR
Check out the PR head branch and run `pr_pin_check <pr-url>`. Record its output line in
`.local/<task>/status.md`; `<remote>`, `<branch>`, `<old-head>` (= `head`) come from it. Find
the upstream remote in the project CLAUDE.md, or as the remote whose
`git config --get remote.<r>.url` is the PR base repo. Then `<base>` is
`git merge-base <upstream-remote>/<baseRefName> <old-head>`.
Check: exit 0. On FAIL, stop and report; never guess the branch or remote.

## Step 2: Plan and review gate
For each review comment, find the owning commit: `git log -S'<text>' --oneline <base>..<old-head>`,
`git blame -L <n>,<n> <old-head> -- <file>`. Classify each change per `git-structured-fixups`
(`fixup` / `split-fixup` / `new-commit` / `needs-decision`). Ask the user about every behaviour
choice and anything touching the project's No-Go Zones. Write the plan: per comment, the owning
commit, bucket, exact change, and the draft reply. Run the reviewer subagent on it until
APPROVE with no required changes.
Scope: only what review asked. A new commit, dropped commit, or changed subject must be in the
approved plan; pass it to `history_invariants` via `--subjects`.
Check: reviewer APPROVE recorded; every `needs-decision` item has a user decision.

## Steps 3-7: Rewrite and validate
Run `git-structured-fixups` "Rewrite workflow" steps 1-6 exactly: prepare (3), fixup commits
and pre-autosquash sha (4), todo preview (5), one autosquash (6), invariants and per-commit
build (7). Also run the project validation listed in the project CLAUDE.md (tests, docs,
hardware) on the new head.
Any failure follows the `git-structured-fixups` "Backup lifecycle" unchanged. Its success
branch (move, cleanup) does not apply here: success is deferred to step 9, cleanup to step 11.
Check: invariants exit 0, every commit builds, project validation passes.

## Step 8: Upstream drift
```sh
git fetch <upstream-remote>
git merge-tree --write-tree <upstream-remote>/<baseRefName> tmp/rewrite-<branch>
```
Exit 0 means the PR still merges cleanly; exit 1 lists the conflicting files. Report conflicts
to the user. A needed rebase is its own planned step, with its own range-diff check and user
approval; never fold it into the review fixes.
Check: exit 0, or the user decided how to handle the conflicts.

## Step 9: Hand off and verify the push
Present the range-diff, invariants output, and validation results. Only on the user's say-so,
move the branch (local only):
```sh
git branch -f <branch> tmp/rewrite-<branch>
git switch <branch>
```
Check: `git rev-parse <branch>` equals `git rev-parse tmp/rewrite-<branch>`.
Then give the user the command with real values filled in (full `<old-head>` sha), to run
themselves, e.g. as `! <cmd>`:
```sh
git push --force-with-lease=<branch>:<old-head> <remote> <branch>
```
After they report it ran, run `pr_pin_check <pr-url>`; it must exit 0 with `head=` equal to the
new head. On mismatch, re-run up to 3 times about 10 s apart (GitHub updates `headRefOid` with a
lag).

Failure path: no cleanup; the backup stays. Read the remote tip with
`git ls-remote <remote> refs/heads/<branch>`:
- Still `<old-head>` (lease rejected, or the push never ran): the push did not land. Restore
  and report:
  ```sh
  git switch tmp/rewrite-<branch>
  git branch -f <branch> backup/<branch>-<short>
  ```
  Check: `git rev-parse <branch>` equals `<old-head>`.
- Any other oid, or the check still fails: stop and report. Touch nothing.

## Step 10: Replies
Draft one line per review comment: what changed, and why if non-obvious. No commit hashes, no
"folded into", no process detail. Give the drafts to the user; post nothing without explicit
instruction in that turn.
Check: the user has the drafts.

## Step 11: Cleanup (mandatory)
Only after step 9 verified the push, per the `git-structured-fixups` backup lifecycle:
```sh
git branch -d tmp/rewrite-<branch>
git branch -D backup/<branch>-<short>
git branch --list 'backup/<branch>-*' 'tmp/rewrite-<branch>'   # must print nothing
```
`git branch -D` prompts under the user's permission rules. That is expected; never work around
it. Keep `.local/<task>/` as the record.
