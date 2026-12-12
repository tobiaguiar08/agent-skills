---
name: python-standards
description: >
  Non-lintable Python engineering judgment (PEP 8/20 lineage, modern typed Python). Use ONLY
  when writing, editing, or reviewing Python code (.py). Covers what ruff and mypy cannot judge:
  EAFP vs LBYL, types as a design tool, exception discipline, logging/resource idioms, and
  interface shape. Formatting, naming, import order, line length, and type-strictness flags are
  owned by the repo's pyproject.toml (ruff format + ruff check + mypy), not by this skill.
  Load coding-principles first.
---

# python-standards

The rules live in `languages/python.md` in the agent-context
repo: the directory that holds the `AGENTS.md` your global instructions
import.

Read that file in full before writing, editing or reviewing code in this
language, then follow it. Read `coding-principles.md` from the same repo
first. If the repo's own tool config conflicts with it, the repo config
wins.
