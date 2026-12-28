---
name: html-diagrams
description: >
  Diagrams that explain order, state, structure or change over time in an HTML page: timeline,
  sequence and block diagrams drawn from JSON. Use when writing or editing a page that explains a
  race, a bug, a protocol exchange or the parts of a system.
---

# html-diagrams

When a page describes order, state or structure, draw it.

General rules for pages and drawings live in `languages/html.md` and
`languages/graphics.md` in the agent-context repo: the directory that
holds the `AGENTS.md` your global instructions import. Read both first.

## Pick by the reader's question

| Question | Diagram |
|---|---|
| Who runs when, and which state is wrong at that moment? | Timeline: one row per actor, state rows below |
| Who tells whom, in which order? | Sequence diagram |
| What are the parts, and where is the boundary? | Block diagram |
| How does a value change over time? | Time series, see "Charts" in `graphics.md` |

## Use the template

[explanation-diagrams.html](explanation-diagrams.html), next to this
file, draws the first three from JSON data. Copy the style, the script
and the figure you need into the page, then change the data and the list
of steps.

A figure that cannot be drawn shows "Diagram error" in the page. Render
the page and look before you call it done.

## Rules

- For a bug or a race, use the timeline. Put the hidden state (flag,
  lock, copy, register) in rows below, and mark the moment it goes
  wrong.
- If the order matters, let the reader step through it, with one
  sentence per step. Without JavaScript the sentences must still tell
  the whole story.
- Compare "what should happen" and "what happens" one above the other,
  at the same scale.
- Keep to about 6 moments and 4 actors. Split the diagram beyond that.
