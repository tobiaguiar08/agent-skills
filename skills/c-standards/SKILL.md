---
name: c-standards
description: >
  Non-lintable C engineering judgment for embedded/systems C (BARR-C / MISRA / Linux-kernel /
  Zephyr lineage). Use ONLY when writing, editing, or reviewing C code (.c/.h). Covers what a
  formatter and checkpatch cannot: type-safety intent, static/const/volatile semantics, ISR and
  concurrency safety, timing contracts, undefined-behaviour avoidance, and no-alloc-after-init
  discipline. Formatting, brace style, naming, and line length are owned by the repo's
  .clang-format and checkpatch config, not by this skill. Load coding-principles first.
---

# c-standards

The rules live in the agent-neutral repo, not here:

`~/agent-context/languages/c.md`

Read that file in full before writing, editing or reviewing code in this
language, then follow it. Load `coding-principles` first. If the repo's
own tool config conflicts with it, the repo config wins.
