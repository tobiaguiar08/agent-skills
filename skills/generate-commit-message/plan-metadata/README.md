# plan-metadata guard

Makes the "no planning/process metadata in code or history" rule **enforced** rather than
remembered. One pattern set, three enforcement surfaces:

| Surface | File | Catches |
|---|---|---|
| Raw write path | `~/.pi/agent/extensions/plan-metadata-guard.ts` | Leaks in any `write`/`edit`, even files that never get committed |
| Commit content | `templates/git-hooks/pre-commit` | `all`-scope patterns in staged added lines |
| Commit message | `templates/git-hooks/commit-msg` | `all` + `commit`-scope patterns (process ceremony, model names, roadmap refs) |

All three read the **single source of truth**: `patterns.txt`. Edit patterns there once and
every surface picks it up.

## The checker

`check-plan-metadata.sh` is the CLI the git hooks call (and you can run by hand):

```bash
./check-plan-metadata.sh --staged           # added lines of staged files
./check-plan-metadata.sh --message MSGFILE  # a commit message
./check-plan-metadata.sh path/to/file ...   # whole files
```

Exit 0 = clean, 1 = violations, 2 = setup error. Override the pattern file with
`PLAN_METADATA_PATTERNS`.

## Installing the git hooks

Use the `pi-guard-init` alias (defined in `~/.zshrc` / `~/.bashrc`, pointing at
`install-hooks.sh`):

```bash
pi-guard-init                # current repo only (.git/hooks)
pi-guard-init --global       # all repos (via core.hooksPath)
pi-guard-init --global-off   # undo the global install
pi-guard-init --help
```

The installer is idempotent and non-destructive:
- Re-running is a no-op ("already installed").
- An existing hook is *appended* to with a marked block, never clobbered.
- `--global` **reuses** an existing `core.hooksPath` if you already have one
  (installing into that dir) instead of hijacking it; otherwise it creates
  `~/.config/git/hooks` and points `core.hooksPath` there.
- `--global-off` strips only the guard block. It unsets `core.hooksPath` and
  removes the dir only if it was the one this tool created; a `core.hooksPath`
  you set yourself is left in place.

Hooks fail **open** (exit 0) if the checker isn't found, so they won't block
unrelated repos.

> **Global caveat:** while `core.hooksPath` is set, git uses *only* that dir for
> every repo — a repo's own `.git/hooks` will not run. Prefer per-repo
> `pi-guard-init` unless you specifically want one hooks dir everywhere.

The raw template hooks also live in `~/.pi/agent/templates/git-hooks/` if you
prefer to copy them by hand.

## Tuning and limits

- Label patterns match adjacent/joined digits (`Layer-0`, `phase1`, `step_3`) but not
  space-separated prose (`network layer 3`), to keep embedded/hardware wording from
  false-positiving. Adjust in `patterns.txt`.
- Suppress a genuine false positive by adding `plan-metadata-allow` on the line.
- Disable the write-hook with `PLAN_METADATA_GUARD=off`.
- **Honest limit:** regex catches the structured, high-frequency offenders reliably. It does
  **not** catch semantic leaks like "as planned earlier" phrased freely — those still rely on
  the model and the reviewer gate.
