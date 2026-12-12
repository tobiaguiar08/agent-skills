---
name: git-structured-fixups
description: >
  Refine branch history after review in any repo, including private and
  non-open-source work, by ingesting review comments into structured records,
  using the model to interpret vague feedback into change groups and
  fixup-vs-new-commit decisions, then creating fixup commits on a
  tmp/rewrite-<branch> branch, previewing and running one autosquash rebase,
  and checking the result with scripts/history_invariants, restarting from a
  backup branch on failure. Use this instead of repeated interactive rebases
  when review comments target already-finished commits. To revise an open PR
  on an upstream or open-source repo, use upstream-pr-revision instead; it
  invokes this skill for the rewrite.
compatibility: >
  Requires git (2.38+ for --no-update-refs), a POSIX shell, and local
  file-writing ability. Writes artifacts under .local/<task>/git-structured-fixups/
  of the outermost repo. Ships scripts/history_invariants. python3 only for the
  optional repo helper scripts in scripts/git_structured_fixups/.
---

# Git Structured Fixups

This skill is for post-review history refinement on a branch that already has a meaningful commit stack.

It is designed to be **orthogonal to RPI**:
- it may read RPI artifacts for context
- it must not take ownership of active unfinished RPI state
- it must not rewrite the active source branch in place by default

## Primary rule

Prefer this skill when the user wants to fold review corrections into existing commits safely.

The default strategy is:
1. require clean git state
2. create `backup/<branch>-<short-old-head>` + `tmp/rewrite-<branch>` branches
3. ingest review comments into structured records
4. use the model to group requests semantically
5. use the model to classify each group as:
   - `fixup`
   - `split-fixup`
   - `new-commit`
   - `needs-decision`
6. map fixup groups to likely owning commits
7. create fixup commits on top of `tmp/rewrite-<branch>`
8. preview the autosquash todo, then run one autosquash rebase
9. check invariants, validate, and summarize

Do **not** use repeated interactive rebases as the primary workflow.

## Required safety rules

Before doing any rewrite work:
- require a clean git worktree
- require an explicit commit range or fixed point
- create a backup branch `backup/<branch>-<short-old-head>`
- create a `tmp/rewrite-<branch>` branch
- record status under `.local/<task>/git-structured-fixups/` (see "Local artifact contract")
- stop if active unfinished RPI work appears to own the branch unless the user explicitly overrides

Do not:
- rewrite the original source branch directly by default
- use blind `git add .` during conflict resolution
- silently choose between materially different reviewer-proposed behaviors
- use ad-hoc `git restore`, manual patch shuffling, or branch-local cleanup on the active `tmp/rewrite-<branch>` branch once structured-fixup mode has started
- attempt merge-commit rewrite flows in v1

Once structured-fixup mode starts on `tmp/rewrite-<branch>`, all restore/edit activity must stay inside the formal fixup creation, autosquash, or backup-lifecycle restart flow. If the branch state is no longer trustworthy, stop, restore through the formal recovery point (the backup branch), and record why; do not improvise side repairs on the live rewrite branch.

## Classification rules

Each model-defined change group must be classified into exactly one bucket:

### 1. `fixup`
Use when:
- the change is narrow
- ownership confidence is high
- the change would naturally belong in an older commit
- scope does not materially expand
- dependency closure is contained inside one candidate commit narrative

### 2. `split-fixup`
Use when:
- one review comment or one group still contains multiple concerns
- different parts belong to different commits
- dependency closure is split across competing plausible commits and one plain fixup would hide that split

### 3. `new-commit`
Use when:
- the change is genuinely new follow-up work
- the change crosses multiple prior commit narratives
- ownership is weak
- required companion work is absent from the historical range
- hiding it in older history would be misleading

### 4. `needs-decision`
Use when:
- the reviewer comment implies a real behavior choice
- the user must choose between materially different options
- ownership ambiguity is too high to proceed safely

## Mapping heuristics

For fixup-eligible groups, prefer candidates based on:
- comment anchor file/hunk/line
- `git blame`
- symbol ownership
- file overlap
- commit message intent
- likely companion test/doc commits

Dependency closure must also be reviewed explicitly before choosing a plain `fixup`. For each group, check whether one candidate commit contains the companion work the comment implies, using these companion categories when relevant:
- `tests`
- `docs`
- `build-config`
- `header-source`

Record the result in `mapping.yaml` as a `dependency_closure` object with:
- `expected_companions`
- `top_candidate_missing`
- `competing_candidate_support`
- `assessment` (`contained | split-required | missing-companion | ambiguous`)

Interpretation rules:
- choose plain `fixup` only when ownership is strong **and** `dependency_closure.assessment == contained`
- choose `split-fixup` when required companion work is split across competing plausible commits
- choose `new-commit` when the required companion work is absent from the range or would stretch one old commit narrative too far
- choose `needs-decision` when wording or behavior choices still leave materially different valid outcomes open

Negative signals:
- broad cross-cutting scope
- unrelated files required
- clear behavior expansion
- broad cleanup smell

Use both:
- **ownership confidence**
- **narrative fit**
- **dependency closure**

If any of those are weak, prefer split, ask, or new commit.

## Rewrite workflow

Placeholders: `<branch>` is the source branch, `<base>` the fixed point below the stack,
`<old-head>` the full sha of `<branch>` before the rewrite, `<short>` its
`git rev-parse --short` form, `<artifacts>` the absolute path of
`.local/<task>/git-structured-fixups/`. Each step ends with a check; do not start the next
step until it passes. A failed check in steps 4-6 is a failed attempt (see "Backup lifecycle").

### Step 1: Prepare
```sh
git status --porcelain                                        # must print nothing
git branch --list 'backup/<branch>-*' 'tmp/rewrite-<branch>'  # must print nothing
git branch backup/<branch>-<short> <old-head>
git switch -c tmp/rewrite-<branch> <old-head>
```
Record `<base>`, `<old-head>`, and the backup branch name in `<artifacts>/status.md`.
Check: `git rev-parse backup/<branch>-<short> tmp/rewrite-<branch>` prints `<old-head>` twice.

### Step 2: Create fixup commits
For each fixup-eligible group (one fixup per target for `split-fixup`):
```sh
git add <exact paths>
git diff --cached                  # review: only this group's hunks
git commit --fixup=<target-sha>
```
Check: `git log -1 --format=%s` is exactly `fixup! <target subject>`.

To also reword the target, write a msgfile `<artifacts>/amend-<target-short>.txt`, blank lines
exact:
```text
amend! <target subject, verbatim>

<new subject>

<new body>

<every trailer of the target, verbatim>
```
Then run `git commit -F <msgfile>` with the group's changes staged, or
`git commit --allow-empty -F <msgfile>` when only rewording. The new message replaces the old one
whole and no hook adds trailers to an `amend!` message, so copy all original trailers from
`git log -1 --format='%(trailers:only,unfold)' <target-sha>`. git 2.43 rejects
`--fixup=amend:<sha>` combined with `-F`/`-m`, hence the plain commit with an `amend!` subject.
Check: `git log -1 --format=%B` equals the msgfile.

For new follow-up work (`new-commit`, only when the approved plan allows the count change):
- create a normal commit

### Step 3: Record the pre-autosquash sha
Write `git rev-parse HEAD` into `status.md` as the pre-autosquash sha. Record the sha, never a
branch name: the branch moves in step 5.
Check: the recorded sha equals `git rev-parse tmp/rewrite-<branch>`.

### Step 4: Preview the todo
```sh
GIT_SEQUENCE_EDITOR="sh -c 'cp \"\$1\" <artifacts>/todo-preview.txt; exit 1' --" git -c rebase.instructionFormat=%s rebase -i --autosquash --no-update-refs <base>
```
The editor copies the todo and exits 1, so git stops before replaying anything; the non-zero
exit is expected. `rebase.instructionFormat=%s` fixes the todo line format regardless of user
config. Checks:
- `git rev-parse HEAD` still equals the pre-autosquash sha, and `git status` shows no rebase in
  progress.
- `grep -E '^pick [0-9a-f]+ (fixup|amend|squash)! ' <artifacts>/todo-preview.txt` prints nothing
  (every fixup found a target).
- Read the file: each `fixup` / `fixup -C` line sits directly under its intended target.
  Autosquash falls back to subject-prefix matching, so a fixup can land under the wrong commit
  without any error.

### Step 5: Run one autosquash rebase
```sh
GIT_SEQUENCE_EDITOR=: git rebase -i --autosquash --empty=keep --no-update-refs <base>
```
- `--no-update-refs`: with `rebase.updateRefs=true` in any config, the rebase force-moves every
  other branch pointing into the range, including `<branch>` and the backup.
- `--empty=keep`: a commit that becomes empty on replay stays visible, so step 6 fails on it,
  instead of silently vanishing.

Checks: exit 0, no rebase in progress, and `git rev-parse <branch> backup/<branch>-<short>`
prints `<old-head>` twice. A conflict stop, or a stop saying a fixup "would make it empty" (the
fixup reverts its target entirely), is a failed attempt. Never guess a conflict resolution.

### Step 6: Check invariants
```sh
<skill-dir>/scripts/history_invariants <base> <old-head> tmp/rewrite-<branch> <pre-autosquash-sha> > <artifacts>/invariants.txt 2>&1; echo "exit=$?"
```
Add `--subjects <file>` (expected subjects, oldest first, one per line) only when the approved
plan changes the commit count or subjects. Checks:
- `exit=0`, every check `PASS`. An empty commit fails here; dropping it is a planned count
  change and needs a user decision.
- Every commit builds with the project's build command: `git checkout --detach <sha>` for each
  commit of `<base>..tmp/rewrite-<branch>`, build, then `git switch tmp/rewrite-<branch>` and
  confirm with `git branch --show-current`.
- The range-diff and `diff --stat` printed after the checks show only planned hunks.

## Backup lifecycle

The backup branch exists only as the restart point for retries.

- Attempt: the whole rewrite, from `tmp/rewrite-<branch>` at the backup through step 6. At most
  3 attempts.
- Failure: a preview check failure, a conflict stop, a "would make it empty" stop, an invariant
  `FAIL`, or a build failure.
- On failure:
  1. Snapshot evidence into `<artifacts>/conflicts/attempt-<n>/`: `git status`,
     `git diff --name-only --diff-filter=U` (unresolved files), `git diff` (conflicting diff),
     or the failing check or build output.
  2. Append to `.local/<task>/attempts.md`: attempt number, pre-autosquash sha (the fixup stack
     stays reachable through it), what was tried, where it broke, what the next attempt changes.
  3. Run `git rebase --abort` if a rebase is in progress.
  4. Run `git switch -C tmp/rewrite-<branch> backup/<branch>-<short>` to discard the failed tmp
     branch and recreate it from the backup. Check: `git rev-parse HEAD` equals `<old-head>`.
- The next attempt reads `attempts.md` first and must not repeat a recorded dead end.
  Retargeting a fixup, splitting it, turning it into a new commit, or dropping a commit is
  `needs-decision`: ask the user. Attempts 2 and 3 therefore usually need a user decision.
- Success (local task): step 6 passes and the user confirms. Then:
  ```sh
  git branch -f <branch> tmp/rewrite-<branch>
  git switch <branch>
  git branch -d tmp/rewrite-<branch>
  git branch -D backup/<branch>-<short>
  ```
  `git branch -D` prompts under the user's permission rules. That is expected; never work
  around it. A caller may defer success and cleanup (upstream-pr-revision defers them until
  the push is verified) and then owns them.
- Final failure (3 failed attempts, or the user stops): check that `git rev-parse <branch>`
  equals `git rev-parse backup/<branch>-<short>` (the source branch never moves before
  success), then:
  ```sh
  git switch <branch>
  git branch -D tmp/rewrite-<branch>
  git branch -D backup/<branch>-<short>
  ```
  Keep `attempts.md`. Stop and report to the user with the lessons log and options.
- Cleanup check after success or final failure:
  `git branch --list 'backup/<branch>-*' 'tmp/rewrite-<branch>'` prints nothing. Keep
  `.local/<task>/` as the record.

## Local artifact contract

Artifacts live under `.local/` at the root of the outermost repo (for a submodule inside a
workspace, the workspace root). From that root, check `git check-ignore -q .local/`; only if it
fails, run `echo .local/ >> "$(git rev-parse --git-path info/exclude)"`. Never edit a tracked
`.gitignore` for this, and use no other in-tree tool directory.

```text
.local/<task>/
  attempts.md
  git-structured-fixups/
    status.md            base, old head sha, backup name, pre-autosquash sha
    request.md
    mapping.yaml
    amend-<short>.txt
    todo-preview.txt
    invariants.txt
    conflicts/attempt-<n>/
```

## Trigger examples

Use this skill when the user says things like:
- "apply these review comments to the right commits"
- "clean up this branch history after review"
- "turn these corrections into fixups"
- "refine commits X..Z with reviewer feedback"
- "autosquash these review fixes safely"

## Recommended helper scripts

This skill ships, in `scripts/` under this skill's directory (`<skill-dir>`, the directory
that holds this SKILL.md):
- `history_invariants [--subjects <file>] <base> <old-head> <new-head> <pre-autosquash-sha>`:
  checks ancestry, no merges, subjects and count, no autosquash leftovers, no empty commits,
  tree equal to the fixup stack, and trailers intact; then prints `git range-diff` and
  `git diff --stat`. Exit 0 pass, 1 any `FAIL`, 2 usage error or bad rev.

This repo may include helper scripts for mechanical support such as:
- `scripts/git_structured_fixups/parse_comments.py`
- `scripts/git_structured_fixups/map_fixup_targets.py`
- `scripts/git_structured_fixups/snapshot_rebase_conflict.py`
- `scripts/git_structured_fixups/record_empty_commit.py`

Use them when available for ingestion, owner-ranking, and artifact generation. Do not treat them as the authoritative source of nuanced semantic interpretation.
