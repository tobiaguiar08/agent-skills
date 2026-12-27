---
name: remember
description: Save one fact to the shared memory repo in ~/agent-memory, so later sessions and other agents know it. Use when the user corrects you, decides something, or asks you to remember, note or save a fact for later.
---

# Remember one fact

The memory is a private git repo in `~/agent-memory`:

- `MEMORY.md`: the index, one line per fact, under 200 lines.
- `global/<topic>.md`: facts that hold everywhere.
- `projects/<project>/<topic>.md`: facts about one project. `<project>`
  is the name of its repo folder.

If `~/agent-memory` is missing, tell the user and continue the task
without saving. Never create it.

## Never store

Secrets: passwords, tokens, keys, credentials, or private data copied
from a `.env` or credential file. If the fact needs one, say where it is
kept, not what it is. Leave out health and other sensitive personal
details.

## Steps

Stop at the first failing command, show its output, and tell the user.
Do not retry, merge, rebase or force.

1. `git -C ~/agent-memory status --short` must print nothing. If it does
   not, an earlier save is unfinished: report it and stop.
2. `git -C ~/agent-memory pull --ff-only`
3. Look for the fact already there: read `MEMORY.md`, then
   `grep -rniF '<key word>' ~/agent-memory --include='*.md'` with a few
   key words.
4. Update the file that covers it, or write a new one. One fact per
   file, lowercase hyphenated name.
5. Add or correct its line in `MEMORY.md`. If the index would reach 200
   lines, stop and ask the user what to drop or merge.
6. `git -C ~/agent-memory add <the file> MEMORY.md`, then commit with
   the subject `memory: <what the fact is about>`.
7. `git -C ~/agent-memory push`

Then tell the user in one line what was saved and where.

## File format

```markdown
---
type: feedback
date: 2026-01-31
---

# Short title

The fact, in plain Markdown.

Why: the reason, when the user gave one.
How to apply: what to do differently.
```

`type` is one of:

- `user`: who the user is and what they prefer.
- `feedback`: how the agent should work, from a correction or a
  confirmed choice.
- `project`: ongoing work, goals or limits the repo does not record.
- `reference`: where something is found.

`date` is today. `Why` and `How to apply` belong to `feedback` and
`project`. Link another fact with an ordinary relative Markdown link.

## Index line

```markdown
- [Short title](global/short-title.md): the fact in a few words
```
