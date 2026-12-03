# 28. Find in preview searches the rendered text

Date: 2026-12-04

## Status

Accepted.

## Context

The preview is one `LAYOUT_BLOCK` phantom over an empty buffer
([ADR 0001](0001-presentation-backend.md)). Sublime Text's Find panel searches
the buffer, so in the preview it found nothing: `Unable to find` for a word on
screen.

Putting the text in the buffer does not help. Find would select characters
under or beside the phantom, not the words the reader sees, and the buffer
would have to be hidden. Nothing in the API reports where a piece of text sits
inside a phantom, either: a surface can only be scrolled to a fraction of its
height, which is how headings are reached.

## Decision

**`Ctrl+F` in a focused preview opens Find in Preview, an input panel of its
own.** The rendered text is searched; Sublime Text's Find is untouched in
every other view.

- **The body HTML is the text.** Tags are dropped and entities read, case is
  ignored, and a newline in a paragraph counts as a space. Text either side
  of an inline tag (emphasis, code, a link, a highlighted token) is one run,
  so a match may cross it and is marked in pieces; any other tag ends a run.
- **Every match is marked** with a span that only sets a background, so the
  document keeps its height and the scroll position holds. The current one
  is solid. Marks are added in `_paint`, so an edit, a zoom or a theme change
  under an open Find keeps them.
- **The first match is the first one at or below the top of the viewport,**
  as Sublime Text's incremental find starts at the caret.
- **A match's position is an estimate,** interpolated by text offset between
  the heading positions navigation already uses. The current match is
  scrolled a third of the way down, not to the edge, so an error in the
  estimate still leaves it on screen; one already well inside the viewport
  is not scrolled to.
- **Keys.** `Enter` and Find Next go to the next match, `Shift+Enter` and
  Find Previous to the previous, wrapping at the ends; the panel stays open.
  Find Next and Find Previous are the editor's own keys for them: `F3` and
  `Shift+F3` on Linux and Windows, `Cmd+G` and `Cmd+Shift+G` on macOS, where
  Sublime Text binds no `F3` at all.
  They reach the package through the `mdglance.find_panel` context, a flag
  set on the input panel only while it is this one. `Escape` closes the panel
  and clears the marks; the preview stays where it is. Find Next in a preview
  with no panel open opens it, filled with the last query.
- **Typing is debounced by 150 ms.** Each search is a full minihtml layout.

## Consequences

- The cost of a keystroke is one layout of the whole document, as for an
  edit ([preview-cpu.md](../preview-cpu.md)).
- On a document with large images, diagrams or long code blocks between
  headings, the estimate can be off by part of a screen. The mark is what
  the reader looks for; measuring the real position needs a phantom per
  block, which is separate work.
- Text that is drawn as an image (formulas, Mermaid, SVG) is not searched.
- Covered by `tests/unit/test_find.py` and the `find` scenario, with real
  keys, on builds 4200 and 4215.
