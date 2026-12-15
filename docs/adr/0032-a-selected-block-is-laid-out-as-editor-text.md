# 32. A selected block is laid out as editor text

Date: 2026-12-15

## Status

Accepted 2026-12-15, after a review of its look by hand. Changes what a
plain click does in [ADR 0030](0030-the-preview-selects-and-copies-whole-blocks.md).
The study behind it is `docs/todos/sub-block-selection.md`.

## Context

ADR 0030 selects whole blocks, because minihtml has no text selection. That
works, but a reader who drags across half a sentence expects half a sentence,
and gets nothing.

The buffer under the preview's phantom is real editor text, which Sublime
Text selects, double-clicks and copies like any other. Measured on builds
4200 and 4215, Linux, 2026-12-15:

- With the buffer set to an empty line and then a paragraph's text, one
  `LAYOUT_BLOCK` phantom at `Region(0)` and one at `Region(view.size())`, the
  text is drawn between the two phantoms. A real drag (`xdotool`) across it
  selected exactly the characters dragged over, a double click selected one
  word, and Copy put exactly that on the clipboard. `is_widget` and a
  read-only buffer do not stop any of it.
- The view's `margin` moves a block phantom's left edge and not its right
  one: at margins 4, 28 and 52 a full-width phantom ran from x = 10, 34 and
  58 to 1671 every time.
- Links in both phantoms keep answering, at any depth: clicks 7,900 px down
  the README were heard, with the text at the top or in the middle.

## Decision

**A plain click on a block, other than a table, selects it as before and
lays its text out as editor text in its place.** Inside that text the mouse
and the keys are Sublime Text's own.

- The use case splits the body HTML at the block (`selection.split`): what
  comes before it with its open elements closed, and what comes after with
  them opened again, so a list item inside a list leaves two valid lists. The
  backend paints the halves as two phantoms around the text
  (`PhantomViewBackend.update_live`).
- The text takes the look of the block from `resources/preview.css`, by
  kind: the body font (`LIVE_FONT`, one face per platform, since a view takes
  one face) or the editor's own font for code, the block's font size, and
  `line_padding_top`/`_bottom` for its line height. The block's margins
  become the halves' padding where they meet the text.
- minihtml does not draw a CSS line height as given: it adds only half of
  what the line height has over the font's own. `1.55rem` at 16 px puts
  lines 22 px apart, not 25, and 40 px puts them 29.5 apart, on Linux and
  Windows alike, with or without the link around the text. The padding
  makes up the same half.
- On Windows the face is Arial, not Segoe UI: the body's fonts are not
  installed there, and minihtml's `sans-serif` is Arial.
- The body's side padding becomes the view's `margin`, so the text starts
  where the block's text started. The halves lose their left padding to
  match, and keep their right padding, because the margin moves only the
  left edge. The text has no margin on its right, so it runs on into the
  body's right padding, up to 1.5 rem wider than the block. `wrap_width`
  would stop it at the block's edge, but Sublime Text lays block phantoms
  out at the wrap width too: the halves then wrapped differently from the
  document, and a click halfway down the README moved the text above the
  block by 88 px. `wrap_width` stays 0.
- The empty first line now has the text's line height. The upper half's top
  padding gives the difference back, so nothing above the text moves; what
  the padding cannot give (a heading at a large zoom) moves the viewport,
  and leaving gives it back.
- All of the text starts selected, so `Ctrl+C` straight after the click copies
  the block, as it did before. Copy is not rerouted while a block is live
  (`events.py`), and `copy_with_empty_selection` is off, so a click that
  only places the caret copies nothing.
- `drag_text` is off, so a press inside the selection starts a new selection
  instead of dragging the text.
- Shift+click and Ctrl+click (Cmd+click) select whole blocks, as in ADR 0030,
  and lay the document out as one phantom again. So do `Ctrl+A` and Escape,
  and a source edit that changes the blocks. A table is always selected
  whole: its copy is tab-separated cells, which its text is not.
- A source edit that keeps the blocks keeps the block live, with its new
  text; the editor's selection then starts again from all of the text.
- A code block that is shown coloured keeps its colours: the view takes
  the syntax its fence was coloured with ([ADR 0021](0021-fenced-code-is-coloured-by-the-editors-syntaxes.md))
  while the block is live, and Plain Text again after. The highlighter
  reads that syntax off the scope of the fence's first character in its
  panel, so it is the one the source's Markdown syntax embeds, and a block
  carries its language only if it was coloured (`SelectableBlock.language`).
  A Markdown syntax is never given: this package takes a view whose scope
  is Markdown for a source. The syntax is assigned before the font is set,
  since the syntax's own settings may change the font and so the line
  height.
- Spell checking is off on a surface, or the reader's `spell_check` would
  underline the live text.

## Evidence

Builds 4200 and 4215, Linux, Xvfb, 2026-12-15:

- The new scenario `select_text` passes on both builds (28 checks). It covers
  the click, a drag across part of a paragraph, Copy, a double click on a
  word, a source edit, Shift+click back to whole blocks, a code block (in
  Python's syntax, with the preview's colours), the heading, Escape (Plain
  Text again), and a click halfway down the README, with screenshots
  before and after each step.
- A live ```` ```markdown ```` fence, which the stock Markdown syntax shows
  plain, left the preview in Plain Text, opened no view and made no
  session; a Python fence after it took Python (4215, a one-off scenario).
- A surface is a scratch view with `is_widget` set. Read in their sources
  on 2026-12-15, not run: LSP skips such a view (`is_regular_view`,
  `plugin/documents.py`), and so does SublimeLinter (`is_lintable`,
  `lint/util.py`). Anaconda skips a scratch view when it lints on an
  edit, but not when it lints on activation (`listeners/linting.py`), so
  with its linting on, a live Python block can get its marks.
- Halfway down the README, a click on a paragraph left the viewport where it
  was. The text above it moved by 2 px and was otherwise pixel for pixel the
  same, the paragraph started where it had been, and the text below it moved
  down 11 px. Most of that was the line height: the editor text's lines
  were 24 px apart and the preview's 22. With the padding halved, the text
  above moves 1 px and the text below 5 px, which the line height no longer
  explains.
- Windows 11, builds 4215 and 4200, in a VM, with the real mouse: a click
  is heard through its `subl:` link and `event`, whose `x` and `y` are in
  the window's client area as on Linux; a drag selects part of a paragraph
  and `Ctrl+C` copies it; `Ctrl`+click carries `ctrl` and `primary`, and
  `Shift`+click `shift`. Against the preview's own text, the live text's
  glyphs differed by 549 pixels in Arial, 676 in Microsoft Sans Serif and
  1386 in Segoe UI, which also sat 4 px low. With half the line height, a
  paragraph's lines are 21 px apart against the preview's 21.4, a heading's
  34 against 34 and code's 21 against 21.3. Code is in Python's syntax.
  Build 4200 opens an Update window on start, which takes the clicks until
  it is closed.
- At the top of a document that is too short to scroll, the first try moved
  everything 8 px down. The top padding now takes that up; the heading moves
  by at most 2 px.
- `select`, the scenario for whole blocks, passes on both builds (29
  checks) with its checks moved to the new behaviour: a double click and a
  second click land in the text and are the editor's.
- The unit suite passes on Python 3.8 and 3.14 (672 tests), and `preview`,
  `find`, `pane_routing`, `panel_navigation`, `keyboard_scroll`,
  `zoom_reach`, `go_to_heading`, `follow_focus` and `preview_switch` pass on
  4215.

## Consequences

- A reader can select and copy part of a block, with the mouse or with
  Shift and the arrow keys. Up, Down, Page Up, Page Down, Home and End still
  scroll the preview, as their bindings say.
- **The live block loses its inline look.** Bold, italics, inline code, link
  colour and Find's marks are gone while it is live. A code block keeps its
  colours but loses its box, and its text sits 1 rem left of where it was,
  because a margin for it would move the phantoms too. A heading loses its
  rule.
- Because the inline look is gone, and the text has the right padding to
  run into, a line can hold a word more or less, so the block can grow or
  shrink by a line and move what is below it. Nothing above it moves.
- The block's font is one face per platform, and the `font_family` setting
  does not reach it yet. Windows has been run (above); macOS has not.
- A live code block is in the editor's syntax, outside the Markdown that
  embeds it in the source, so a colour scheme with rules for
  `markup.raw` can colour it slightly differently from the preview.
- Find does not mark matches inside the live block, and Go to Heading,
  scroll sync and zoom go through the whole document as before, untested in
  this state beyond zoom's repaint.
