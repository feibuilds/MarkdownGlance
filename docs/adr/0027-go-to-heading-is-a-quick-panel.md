# 27. Go to Heading is a quick panel, not a floating table of contents

Date: 2026-12-03

## Status

Accepted. Adds to [ADR 0014](0014-one-contents-panel-for-both-halves.md); the
contents panel is unchanged.

## Context

Browser and VS Code previews can float a table of contents over the page: a
card in a corner that stays put while the document scrolls under it, and
takes no pane of its own. The contents panel is the opposite. It is a tab in
a group beside the preview, so it costs a pane even when you look at it only
now and then.

Sublime Text gives a plugin nothing that floats over a view and stays there:

- The preview is one `LAYOUT_BLOCK` phantom at `Region(0)` of an empty buffer
  ([ADR 0001](0001-presentation-backend.md)). Everything in it scrolls with
  the document, and minihtml has no `position: fixed` or `sticky`.
- `View.show_popup` floats, but it is anchored to a point in the text and
  closes on a click or a focus change. The preview's buffer has only point 0,
  which is off screen once you scroll.
- The quick panel floats over the active group, filters as you type, and
  reports each highlight, but it closes once you choose or press Escape.

## Decision

**A quick panel you call up, beside the contents panel.**
**MarkdownGlance: Go to Heading** lists the rendered document's headings,
indented by depth. It is bound to `Ctrl+R` (`Cmd+R` on macOS) only while a
preview has the focus. In the Markdown source that key is still Sublime
Text's **Goto Symbol**, which lists the same headings.

- **It opens on the section being read.** That is the last heading at or
  above the line `navigate` puts a heading on (a tenth of the way down the
  viewport). The exception is the heading last gone to while it is still on
  screen: a section near the end cannot be scrolled up to that line, and
  going to it would otherwise open the list on the section before.
- **A highlight moves the preview, and only the preview.** The caret stays
  where it is, so Escape has one thing to put back: the preview's scroll.
- **Enter is a `#slug` link click.** The preview goes to the heading, and the
  caret and the contents panel's highlight follow it, as they do for a link
  in the body. That path used to move the caret only when something had
  already scanned the source: an open panel, or an edit. It now scans the
  source when nothing has.

## Consequences

- No pane is spent. The cost is that the list is not always there: a reader
  who wants headings on screen all the time still opens the contents panel.
- The contents panel's preview half still highlights the heading last gone
  to, not the one being read; following the scroll there is separate work.
- `PresentationBackend` gains `viewport_ratios` and `scroll_to_ratio`.
- Covered by the `go_to_heading` scenario, with real keys, on builds 4200 and
  4215.
