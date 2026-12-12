---
name: generate-commit-message
description: >
  Mandatory whenever I am about to run `git commit` for the user, for ANY repo,
  for ANY reason — not just when the user explicitly asks to "commit this" or
  "commit in small steps". Applies to scaffolding commits, config/agent-file
  changes, docs-only commits, one-off single-file commits, and multi-commit
  splits alike. Governs commit message structure, splitting logically separate
  changes, and the required Signed-off-by trailer. If a task
  involves creating a commit at all, load this skill first, even if committing
  wasn't the main point of the task.
---

# Generate commit message

The rules are in agent-context `commits.md` ("Rules", "Message", "Pushing"). Read it before the
first commit of a session. This skill is the procedure that applies them.

## Workflow

1. Inspect `git status` and `git diff` (or read the new files) before choosing commit
   boundaries. Look at the actual changes, not your memory of the request.
2. Plan the series: an ordered list of `{files, one-line intent}`, one logical change each,
   every commit leaving a working tree.
3. For each commit in order:
   - Stage only its files with `git add <files>`; never `git add -A` or `git add .` when
     unrelated changes are present.
   - Write the message to a file and commit with `-F <file>`.
   - Re-read the body: cut every sentence that only says something was tested or verified
     without a re-runnable result, and every mechanism name that does not explain why.
   - Run the plan-metadata guard on the staged change and the message, and fix any hit:
     `<skill-dir>/plan-metadata/check-plan-metadata.sh --staged` and `... --message <file>`
     (`<skill-dir>` is the directory that holds this SKILL.md). With the guard git hooks
     installed this runs on every commit.
   - Commit with `git commit -s` under the repo's configured `user.name` and `user.email`.
     Never fabricate another identity.
4. Show `git log --oneline` and check that every commit carries `Signed-off-by`.
5. Push per `commits.md` "Pushing".

## Message template

```
<subsystem>: <imperative summary of this one change>

<Problem: what is wrong or missing today, and its impact.>

<Change, in imperative mood. A result only if re-runnable. Wrap at 72.>

Fixes: <12+ char sha> ("<subject of the fixed commit>")   (bug fixes only)

Signed-off-by: <Name> <email>
```

Take the subsystem prefix the area already uses (`git log --oneline -- <path>`).

## Repo-specific rules: Zephyr vs. everywhere else

Detect the repo before committing: run `git remote -v` (or `git config
remote.origin.url`). If the URL points at the upstream Zephyr project
(`zephyrproject-rtos/zephyr`), apply the **strict Zephyr rules**; otherwise
apply the **default rules**. When unsure, ask.

**Everywhere (default rules) — personal repos and forks:**
- Linux kernel message style per the principles above: `subsystem: summary`
  subject in imperative mood, body describing the problem then the change,
  wrapped at 72 cols (omit the body only when the subject is
  self-explanatory).
- `Signed-off-by:` via `git commit -s` on every commit, using the repo's
  configured `user.name`/`user.email`.
- One logical change per commit; each commit builds and passes tests alone.

**Additionally, only when committing into the upstream Zephyr repo:**
- **Body is mandatory even for trivial changes**, wrapped at ~75 cols. It must
  cover what the change does, why this approach, assumptions made, and — as a
  Zephyr requirement — how you know it works (tests run). This overrides the
  default "omit trivial bodies" rule.
- Title prefix names the area, lowercase, colon-separated, nestable
  (`drivers: sensor: …`, `net: ethernet: …`, `doc: …`). Check `git log <file>`
  for the prefix that area uses.
- The human submitter owns and certifies the DCO: the `Signed-off-by:` line is
  their personal certification of the contribution they reviewed. Use a legal
  name and a real email matching the author field — no pseudonyms, no noreply.
- Reference issues with `Fixes <org>/<repo>#<number>`, other material with
  `Link: <url>`. Imported files declare provenance (`Origin:`, `License:`,
  `URL:`, `commit:`, `Purpose:`).
- No fixup or merge commits; rebase and squash intermediate history before
  submitting so the final history reads as a coherent story.
