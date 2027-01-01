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

A figure that cannot be drawn shows "Diagram error" in the page. Before
you call it done, take screenshots in light, dark and at a narrow width,
and look at each one. If the page has steps, take one in the middle of
them, with the transition off so that it does not catch a fade. For a
page that others will read, give the images to the `ui-ux-reviewer` agent.

## Block diagrams

Place each box yourself. The template routes the arrows, with right
angles between facing sides, and puts each label on its arrow.

| Field | Meaning |
|---|---|
| `box` | `[x, y, width, height]` of a node or group, inside `size` |
| `note` | one or more smaller lines below the title |
| `shape: "decision"` | diamond, for a question with labelled exits |
| `tag` | short word on the corner, such as "new" or "ours" |
| `from`, `to` | `id`, `id.side` or `id.side@fraction`, such as `cpu.bottom@0.25` |
| `bend` | where an arrow turns, if the middle of the gap is taken |

- Sketch columns first, then give peers the same size and the same top
  or left edge. Leave 80 or more between columns for the labels.
- Put each box next to the one it talks to, so that most arrows are
  straight. Draw a shared bus or store as one tall box in the middle.
- Give a color one meaning on the whole page and explain it once in a
  key. Use `mark` for the part the page is about, and repeat the
  meaning in a `tag`, for readers who do not see the color.
- Two arrows between the same boxes, such as question and answer, need
  different fractions.
- Name a box in one to three words. Say what it does in the `note`.

A box outside the drawing, an arrow through a box, or a label that does
not fit or covers something else is a "Diagram error". Move the boxes
or the `bend`; do not shorten the text until it says nothing.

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
