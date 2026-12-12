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

Turn a set of changes (new files, edits, deletions) into a sequence of small,
reviewable commits with meaningful messages and a sign-off trailer, instead of
one large commit.

## Principles

- **One logical change per commit.** A commit should do one thing: add a
  script, add its output/sample, add a doc, wire up a config. If a change is
  large, split it along natural seams (scaffolding vs. logic vs. generated
  output vs. docs) rather than committing everything from a task in one shot.
- **Order commits so each one leaves the tree in a working, sensible state.**
  Don't commit a script that references a file added three commits later.
- **Follow the Linux kernel commit message guidelines** (sections 2, 3 and
  14 of https://www.kernel.org/doc/html/v4.17/process/submitting-patches.html)
  as the default style for every repo:
  - **Subject: `subsystem: summary phrase`**, imperative mood, no trailing
    period, at most 70-75 chars (aim for <= 72). The summary must say what
    the change does and hint at why it is needed. Use the subsystem prefix
    the area already uses (`git log --oneline -- <path>`); in a repo with no
    prefixes, name the directory or component (`extra:`, `sandbox:`,
    `docs:`). E.g. `extra: add RP2350 RISC-V machine timer timing provider`,
    not `adds timer stuff`, `Added X` or `WIP`.
  - **Describe the problem first, then the change.** Every change has an
    underlying problem that motivated it (a bug, a missing capability, a
    maintenance burden); state it and its user-visible impact before saying
    what the commit does about it.
  - **Imperative mood in the body too**, as if giving orders to the codebase:
    "Add X", "Remove the local copy", "Start thread B after thread A". Never
    "This commit/patch adds...", "I changed...", or third-person "adds X".
  - **Self-contained description.** A reader of `git log` must understand
    the change without the issue tracker, chat history, or review thread.
  - **Referencing other commits:** use at least the first 12 characters of
    the SHA-1 plus the one-line subject, e.g.
    `commit e21d2170f366 ("video: remove unnecessary platform_set_drvdata()")`.
    For a bug fix, add a `Fixes: e21d2170f366 ("subject")` trailer.
  - **Wrap the body at 72 columns** (never beyond the kernel's 75).
  - **Separate each logical change into its own commit**, and the tree must
    build and run after each one. Anything tacked on with "Also ..." in a
    body is a sign the commit should be split.
- **The body exists to convince the reader WHY the change is needed**, with a
  clear and concise explanation — the design decision, the constraint being
  worked around, the rejected alternative. It is not a log of what was done
  (the diff shows that) or how it was done. Skip the body when the subject is
  fully self-explanatory (e.g. a pure scaffold commit adding a dir + README).
- **Strip implementation technicalities out of the body; keep only the
  reason.** Naming the specific mechanism used (a particular library/object
  target, a specific linker flag, a specific struct or function, a specific
  toolchain triple, "whole-archive", etc.) is restating the diff in prose —
  the reader can already see that by opening the file. Bad: "adds a
  cmrx_quirks OBJECT library and whole-archives hello_world ahead of
  cmrx/stdlib in the link line". Good: "the RISC-V port still needs a few
  Pico SDK files CMRX doesn't build yet, and the application archive must
  be linked ahead of the kernel or its registration symbols get dropped" —
  same reasoning, no mechanism names. The exception is narrow: only name a
  specific technical detail when, without it, an average reader genuinely
  cannot understand *why* the change is needed or correct — not merely
  when the detail is interesting or adds color (e.g. a datasheet erratum
  number that explains an otherwise-baffling workaround, a specific
  incompatible API whose name IS the constraint). For small-to-medium
  changes — which is most changes — the plain-language reason is
  sufficient on its own and no implementation detail is needed at all;
  reach for this exception rarely, not as a default. When unsure whether a
  detail earns its place, cut it — the diff is the record of *how*, the
  message is the record of *why*. Apply the same standard to code comments introduced by
  the same change: a comment that only asserts "I checked/verified this
  against <source>" is the comment-level version of this same mistake (see
  `coding-principles`) — state the fact/invariant itself if it's load-bearing,
  don't narrate that a check was performed.
- **Ban process/meta ceremony from the body.** Never write which tools,
  models, or subagents were used, or phrases like "validated with X and Y",
  "reviewed by subagent", "used tool Z", "ran the linter". That noise adds no
  value to a future maintainer. Do not add AI attribution
  trailers either.
- **Test evidence is the exception, not the default.** Include a concrete,
  reproducible result only for non-obvious or complex changes where the WHY
  alone doesn't convince the reader the change is correct (e.g. "all 42 driver
  tests pass on qemu_cortex_m3", "produced 14 chunks from a 1300-page input").
  Keep it to substantive proof, not ritual — the rule of thumb: it's evidence
  only if a reader could re-run it and get the same result/number. Never invent
  a result that didn't happen; if it wasn't run, don't imply it was.
- **Don't narrate that verification happened — only state falsifiable
  results, and only when they clear the bar above.** Sentences like
  "configured and built locally against a real X, producing a working
  image with no errors" or "verified this works"/"tested and confirmed"
  are process narration, not evidence: they assert trust-me confidence
  without giving the reader a number, command, or artifact to check. A
  reader can't tell a real build from an invented claim either way, so
  the sentence adds zero information beyond "I believe this works" —
  which is not worth a line in permanent history. If validation is worth
  mentioning at all, it must carry the specific, re-runnable substance
  (exact command, exact count, exact target) per the bullet above;
  otherwise omit it entirely rather than writing a vaguer version of it.
  Before finalizing any body, re-read it and cut every sentence whose only
  content is "I did X to check/verify/validate this" with no re-runnable
  specifics attached.
- **Group strictly by concern, not by chronology.** If, while building
  feature A, an unrelated typo fix or config tweak was made, that goes in its
  own commit, not folded into A's commit.
- **No planning metadata in history (hard rule).** Never bake plan/session
  scaffolding into commit subjects or bodies: no "phase1", "step 3", "part 2",
  "as planned", no current-machine/disk/RAM state, no roadmap labels. Name and
  describe changes by what they are/do, not by when or under what plan they
  were written. This mirrors the same ban in `coding-principles` for code,
  comments, and identifiers. A future reader with no memory of this
  conversation must understand the history without that context.

## Workflow

1. Inspect the full diff / new files with `git status` and `git diff` (or
   read the new files directly) before deciding on commit boundaries. Do not
   guess boundaries from memory of what was asked; look at the actual changes.
2. Propose a commit plan: an ordered list of `{files, one-line intent}`
   before running any `git add`/`git commit`, so the grouping can be sanity
   checked (by the user or by re-reading the diff) before it's baked into
   history.
3. For each commit in order:
   - `git add <specific files>` — never `git add -A`/`git add .` when the
     working tree has unrelated changes mixed in; stage precisely the files
     for that commit.
   - Write the commit message to a temp file or use `git commit -F -`/heredoc
     rather than a long inline `-m` string, to keep quoting/newlines correct.
   - Re-read the drafted body against the "don't narrate verification"
     and "strip implementation technicalities" rules above before
     committing — cut any sentence that only asserts testing/validation
     happened without a concrete, re-runnable result, and cut any
     mechanism-naming detail that isn't essential to the WHY.
   - Before committing, run the plan-metadata guard on the staged changes and the
     drafted message; fix any hit before committing (don't rely on memory for the
     no-metadata rule — let the check enforce it):
     `<skill-dir>/plan-metadata/check-plan-metadata.sh --staged` (`<skill-dir>` is the
     directory that holds this SKILL.md) and, with the
     message written to a file, `... --message <file>`. If the repo has the guard git hooks
     installed, this runs automatically on commit.
   - Sign off using the repo's configured identity: `git commit -s` (relies on
     `user.name`/`user.email` already being set — check `git config user.name`
     and `git config user.email` first; do not fabricate a different author).
4. After all commits, show `git log --oneline` (and `git log -p` on request)
   for confirmation rather than assuming the plan was followed correctly —
   explicitly check that the sign-off is present, don't just assume it.

## Commit message template

```
<subsystem>: <imperative summary of this one change>

<Problem: what is wrong or missing today, and its impact.>

<Change, in imperative mood: what this commit does about it. Add any
concrete result only if something was actually run. Wrap at 72 cols.
Omit the body only if the subject is fully self-explanatory.>

Fixes: <12+ char sha> ("<subject of the fixed commit>")   (bug fixes only)

Signed-off-by: <Name> <email>
```

`Signed-off-by` is mandatory and must match the repo's configured
`user.name`/`user.email` — verify the trailer ended up in the final commit
(`git log -1`) before considering the commit done, don't just assume `-s` or
a hand-written trailer worked.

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

## What not to do

- Don't squash unrelated changes into one "misc" commit for convenience.
- Don't write commit messages describing intended future work as if it's
  already done.
- Don't sign off with an identity other than the repo's configured
  `user.name`/`user.email` unless the user explicitly asks for a different
  author.
