# 30. The preview selects and copies whole blocks

Date: 2026-12-15

## Status

Accepted. [ADR 0032](0032-a-selected-block-is-laid-out-as-editor-text.md)
has a plain click lay the block out as editor text, where part of it can
be selected; the rest of this record stands.

## Context

Text in the preview could not be selected, so copying a sentence from it
meant switching to the Markdown, finding the same place and copying the
source with its markup. The preview is one `LAYOUT_BLOCK` phantom over an
empty buffer ([ADR 0001](0001-presentation-backend.md)), and minihtml has no
text selection at all.

A phantom also says almost nothing about the pointer. Measured on build 4215
with real input (`xdotool`), 2026-12-15:

- A press on the phantom runs no `drag_select`, so `on_text_command` never
  hears it, and no `button1` mousemap binding either, with or without a
  modifier. A press beside the text, on the phantom's padding, is not heard
  at all.
- A click on a link in the phantom reaches its `on_navigate` on the release,
  with the `href` and nothing else. Shift, Ctrl and Alt clicks arrive the
  same way, without the modifier. A drag arrives for the link it ends on.

So a click can be heard only through a link, and only which link it was.

## Decision

**Every block's text is a link, and the preview selects and copies whole
blocks.** A block is a paragraph, a heading, a list item, a code block or a
table.

- **The serialiser wraps the inline content of each block** in
  `<a class="mg-t" href="select:N">`, where `N` is the block's index in
  document order (`renderer/selection.py`). The class gives it the colour of
  the text around it and no underline, so the preview is pixel-identical with
  and without the links (see Evidence). A real link, an image and anything
  block-level are left out of the wrapping, since a link must still open and
  minihtml cannot put a block in a link. The text either side of one is
  wrapped separately, under the same index. A code block or a table is one
  block, whatever it is made of. A block with no text, such as a picture or a
  diagram, gets no index.
- **What a block copies as is worked out from the tree** when it is
  serialised: its text with whitespace collapsed as minihtml collapses it, a
  `<br>` as a newline, and an inline formula as `$source$`. A code block
  copies exactly as written, with plain spaces for its indentation. A table
  copies as its cells, a row a line and a tab between cells. Blocks are
  joined by a blank line, and list items by a newline.
- **Gestures.** A click selects the block alone; a second click on the only
  selected block clears it. A second click on the same block within 0.5 s is
  a double click and keeps the block selected. `Shift`+click selects every
  block from the one clicked before. `Ctrl`+click (`Cmd` on macOS) adds or
  removes a block. `Escape` clears.
- **Modifiers come with the click.** Every link on the preview is a `subl:`
  link to a command that wants Sublime's event, which carries the modifier
  keys held ([ADR 0031](0031-links-on-a-surface-are-command-links.md)). As
  first built, this ADR read them from the operating system instead, because
  a phantom's `on_navigate` callback is given only the href.
- **Copy and Select All are the editor's own commands, rerouted.**
  `on_text_command` turns `copy` and `select_all` in a preview into
  `mdglance_copy_selection` and `mdglance_select_all`, so the keys, the Edit
  menu and the context menu all reach them on every platform without a key
  binding. With nothing selected, Copy leaves the clipboard alone and says how
  to select. Before this change it replaced the clipboard with the empty
  buffer's line. `Escape` is a key binding with the
  `mdglance.preview_selection` context, so it is taken only while something
  is selected.
- **The selection is painted**, after any Find marks, by adding `mg-sel` to
  the selected blocks' links. It takes the editor's selection colour from the
  view's style, or the accent at 35% when the scheme names none.
- **It lasts while the document keeps its blocks.** A render that keeps the
  same number of blocks keeps the selection, and the copy reads the new
  text. One that adds or removes a block drops it, as does another document
  coming onto the stage.

## Evidence

Build 4215, Linux, Xvfb, default dark scheme, 2026-12-15.

- **Nothing moves.** Each document was painted with its targets stripped and
  then as shipped, and the two captures of the preview pane were compared
  pixel by pixel: 0 pixels differ for a fixture with a CJK table, ordered,
  nested and task lists, a quote, sup/sub, inline math and highlighted code;
  for `tasklist.md`; for `README.md` at the top and halfway down; and for
  `st4-native-redesign-design.md` 30% down.
- **Layout costs about the same.** `PhantomSet.update` returns before
  minihtml lays the document out, so the cost was read as `sublime_text` CPU
  time across each paint, alternating the two bodies eight times so that
  every paint is a full layout. The CPU clock ticks in 10 ms steps:

  | Document | HTML without → with | CPU per layout, median (mean) |
  | --- | --- | --- |
  | `tests/fixtures/benchmark-100k.md` | 243 → 332 KB | 40 (38.8) → 40 (43.8) ms |
  | `docs/st4-native-redesign-design.md` | 237 → 257 KB | 30 (31.3) → 30 (32.5) ms |

  The benchmark is mostly short paragraphs and list items, a target each,
  which is the worst case for the added bytes.
- **The `select` scenario** clicks, Shift-clicks, Ctrl-clicks, double-clicks
  and presses the keys for real (`xdotool`), and passes on 4200 and 4215.

## Consequences

- Text is selected a block at a time, not a character at a time; part of a
  sentence is copied by copying its paragraph and trimming it. Dragging does
  not select a range: it selects the block it ends on.
- The pointer is a hand over all text in the preview, as it is over any link.
- A real link inside a selected block is copied but not painted selected.
- A click beside the text cannot clear the selection, because it is not
  heard.
- Pictures, diagrams and display formulas cannot be selected; Find does not
  search them either ([ADR 0028](0028-find-in-preview-searches-the-rendered-text.md)).
- Covered by `tests/unit/test_selection.py`, `tests/state/test_selection.py`
  and the `select` scenario, with real clicks and keys, on builds 4200 and
  4215 on Linux. They have not yet been run on macOS or Windows.
