---
name: coding-principles
description: >
  Language-agnostic engineering judgment for any coding work — writing, editing, refactoring,
  or reviewing code in any language. Use whenever a task involves producing or changing code,
  before reaching for a language-specific skill. Covers the reader-first stance, design and
  SOLID trade-offs, error-contract thinking, comment discipline, the ban on leaking planning
  metadata into code, and how the agent itself should behave around low-level/unknown code.
  Does NOT cover formatting/naming mechanics (those live in tool configs) or language-specific
  idioms (those live in the c-standards / python-standards / typescript-standards skills).
---

# Coding principles

The rules live in `coding-principles.md` in the agent-context
repo: the directory that holds the `AGENTS.md` your global instructions
import.

Read that file in full before writing, editing or reviewing code, then
follow it. Its section names (Core stance, Design and architecture,
Error handling, Comments, No planning metadata in code, Critical zones,
Agent behaviour around code) are the ones other skills and agents cite.
