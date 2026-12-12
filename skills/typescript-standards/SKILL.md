---
name: typescript-standards
description: >
  Non-lintable TypeScript engineering judgment (strict-mode practice). Use ONLY when writing,
  editing, or reviewing TypeScript code (.ts/.tsx). Covers what tsconfig and eslint cannot
  judge: modelling absence/failure in the type system, avoiding escape hatches, immutability,
  async correctness, and runtime validation of external data. Compiler flags, formatting, and
  lint rules are owned by the repo's tsconfig.json + eslint + prettier, not by this skill.
  Load coding-principles first.
---

# typescript-standards

The rules live in `languages/typescript.md` in the agent-context
repo: the directory that holds the `AGENTS.md` your global instructions
import.

Read that file in full before writing, editing or reviewing code in this
language, then follow it. Read `coding-principles.md` from the same repo
first. If the repo's own tool config conflicts with it, the repo config
wins.
