---
name: remember
description: Save one fact to the shared memory repo in ~/agent-memory, so later sessions and other agents know it. Use when the user corrects you, decides something, or asks you to remember, note or save a fact for later.
---

# Remember one fact

The memory is a private git repo of Markdown facts in `~/agent-memory`,
shared by every agent and machine. Change it only with `agent-memory`:
never edit, commit or push there yourself, so that parallel writers
cannot overwrite each other.

If `~/agent-memory` is missing, tell the user and continue the task
without saving. Do not run `agent-memory install` unless they ask.

## Never store

Secrets: passwords, tokens, keys, credentials, or private data copied
from a `.env` or credential file. If the fact needs one, say where it is
kept, not what it is. Leave out health and other sensitive personal
details.

## Steps

1. `agent-memory sync`
2. Look for the fact already there: read `~/agent-memory/MEMORY.md`, then
   `grep -rniF '<key word>' ~/agent-memory --include='*.md'`.
3. To change an existing fact, `agent-memory read <path>` prints it and,
   on stderr, its version. Keep what is still true.
4. Save the text (without frontmatter or title) on stdin:

```sh
agent-memory save global/short-title.md --type feedback \
    --title 'Short title' --summary 'the fact in a few words' <<'EOF'
The fact, in plain Markdown.

Why: the reason, when the user gave one.
How to apply: what to do differently.
EOF
```

   Add `--base <version>` when the fact exists. To delete one:
   `agent-memory remove <path> --base <version>`.
5. Tell the user in one line what was saved and where.

## Exit codes

- 0: saved and pushed, or unchanged.
- 3: someone else changed the fact. Read it again, merge your change into
  the new text, save with the new version.
- 1, 2 or 4: show the message to the user and stop. Do not work around
  it with git.

## Paths and types

`global/<topic>.md` holds everywhere. `projects/<project>/<topic>.md` is
about one project, named after its repo folder. Lowercase, hyphenated,
one fact per file.

- `user`: who the user is and what they prefer.
- `feedback`: how the agent should work, from a correction or a
  confirmed choice.
- `project`: ongoing work, goals or limits the repo does not record.
- `reference`: where something is found.

The tool writes the date and regenerates `MEMORY.md`.
