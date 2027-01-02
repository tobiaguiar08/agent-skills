# agent-skills

Skills, review agents and commands for AI coding agents, kept small and
installed by symlink. The rules they apply live in the companion repo
[agent-context](https://github.com/tobiaguiar08/agent-context); these
files hold procedures and point to those rules instead of restating
them.

## Layout

| Path | Content |
|---|---|
| `skills/<name>/` | `SKILL.md` plus the scripts and references it uses |
| `agents/<name>.md` | Subagent definitions (Claude Code) |
| `commands/<name>.md` | Slash commands (Claude Code) |
| `bin/agent-memory` | Shared memory for all agents, safe for parallel writers |
| `bin/agent-hooks` | Runs the commands behind a session event; installs them into a harness |
| `install.sh` | Links everything into each supported agent |

## Install

Install agent-context first, then:

    git clone https://github.com/tobiaguiar08/agent-skills ~/projects/agent-skills
    cd ~/projects/agent-skills
    ./install.sh

The installer links each item into the agent's config directory. It
never replaces a file or directory it did not create: it reports a
conflict and exits non-zero, so move the old copy away and re-run.
Re-running is safe. Links whose target was removed from the repo are
pruned.

    ./install.sh --uninstall

removes only the links that point into this repo.

## Adapters

| Agent | Installed |
|---|---|
| Claude Code | skills, agents, commands into `~/.claude/` |
| Cline (shared location) | skills into `~/.agents/skills/` |
| Codex, Gemini CLI, OpenCode | not supported yet |

An adapter is added only once its skills directory is confirmed for that
agent. Some skills assume Claude Code: `chat-history` searches its
sessions only, and `plan-implement-review` and `upstream-pr-revision`
expect subagents.

## Shared memory

Facts live in a private git repo of your own, one Markdown file each. On
a new machine, after `./install.sh`:

    agent-memory install git@github.com:<you>/agent-memory.git

It clones to `~/agent-memory` (`AGENT_MEMORY_DIR` overrides). `sync`,
`read`, `save` and `remove` do the rest; see `agent-memory -h`.

`agent-memory brief` is the command for a session start. It syncs inside
a deadline (`--deadline`, 10 s), then prints the index from the local
copy, cut at whole lines to `--max-chars` (9000). Its first line starts
with `agent-memory brief:`. It always exits 0: when origin does not
answer, a `WARNING: not synchronised` line says why, on stdout, where
the model reads it.

`agent-memory lint` checks the local copy and changes nothing: links
between facts that point nowhere, facts without a summary or title,
files the index leaves out, and a `MEMORY.md` that differs from the
index rebuilt from the facts. Findings print one per line and the exit
code stays 0; run `sync` first when freshness matters.

When the lint finds something, `brief` ends with one line,
`memory lint: N findings, run agent-memory lint`. It prints nothing when
the facts are clean, and gives up quietly when time is short.

A fact records when it was created and last updated, its kind (`rule` or
`state`), an optional `expires` date, and the host and agent of the last
save. Update agent-skills on every machine before the first save in the
new format: an older tool rewrites the frontmatter and drops the keys it
does not know, and this one refuses to touch a format it does not know.

Parallel updates cannot overwrite each other: one command at a time per
clone, a change to an existing fact must name the version it read, a
change is built on the origin's head and pushed before the local copy
moves, and `MEMORY.md` is generated, never merged. Two different files
stating the same fact are not detected. Needs Linux, macOS or WSL,
Python 3.11 and `~/.local/bin` on `PATH`.

## Session hook

`agent-hooks run session-start` runs `agent-memory brief` and prints its
text, so a session starts with the memory synchronised and its index in
context. The commands behind an event are one table in `bin/agent-hooks`.
It always exits 0, bounds its time and output, and turns a failing hook
into one line of text.

    agent-hooks status
    agent-hooks install claude
    agent-hooks uninstall claude

`install` is a separate command and `install.sh` never calls it. For
Claude Code it adds one `SessionStart` entry to `~/.claude/settings.json`
(matcher `startup|clear|compact`), keeps every other entry as it was, and
refuses a file it cannot parse. Run it while no Claude Code session is
changing its settings: the write is atomic, but a change made between the
read and the write is lost.

For the Cline CLI, `install` copies `hooks/cline/agent-hooks.ts` to
`~/.cline/plugins/`. A symlinked plugin is not loaded (tried with CLI
3.0.77), so re-run `install` after the file changes. It never touches a
file there that it did not write. The plugin starts the sync when the
session starts and hands the text to the model once. It does not apply to
the VS Code or JetBrains extension. After editing the plugin, run
`hooks/cline/check-types.sh`: it type-checks the file in strict mode against
the SDK types of the installed Cline CLI, with TypeScript fetched into a
temporary directory.

Other harnesses have no adapter: their hook contracts were not confirmed,
and they keep the instruction in `AGENTS.md`. Add an adapter once one is
in use and its contract is read in its docs.

## Dependencies

- Python 3.11 or newer for `chat-history`; `pytest`, `ruff` and `mypy`
  to work on it.
- agent-context, wired into the agent's global instructions. The
  installer warns when it is missing.
- `git`; `gh` for `upstream-pr-revision`; `bash` for the plan-metadata
  guard in `generate-commit-message`.
- After pulling changes to the guard, re-run its `install-hooks.sh` if
  you use the git hooks.

## Local overlay

Machine or personal data never goes in a tracked file. It goes in
`.local/` (ignored by git). A skill that needs a value from there and
does not find it stops and names the missing key. Other local skills
are not part of this repo.

## Credits

`skills/humanizer` is by Siqi Chen, MIT licensed, see its `LICENSE`.
Everything else: MIT, see `LICENSE`.
