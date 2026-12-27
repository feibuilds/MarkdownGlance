# 33. Chinese and Japanese lines break at a space too small to see

Date: 2026-12-27

## Status

Accepted.

## Context

A line of Chinese in the preview ran past the right edge and was cut off
([#23](https://github.com/feibuilds/MarkdownGlance/issues/23)). Chinese and
Japanese are written without spaces, and a browser may break a line between
almost any two characters. minihtml breaks a line at a plain space and nowhere
else, so a sentence was one long word. The part past the edge could not be
reached at all: a preview does not scroll sideways.

Measured on builds 4200 and 4215, Linux, 2026-12-27, a sentence of 76
characters in a group that fits about 42:

| Between the characters | Result |
| --- | --- |
| nothing, U+200B, U+00AD, U+3000 | one line, cut off |
| each character in a `<span>` of its own | one line, cut off |
| `<wbr>` | nested without end; the second line starts at the right edge |
| `<wbr></wbr>` | the rest of the document is not drawn |
| a plain space in an element with `font-size: 0` | wraps, and takes no width |

Windows reads `font-size: 0` as no size given, and draws the space at the
default size. The same two builds there, 2026-12-27, width of one such space:

| `font-size` | 16 px sans-serif | 16 px monospace | Linux, both faces |
| --- | --- | --- | --- |
| `0` | 4 px | 9 px | 0 |
| `0.001px`, `0.01px` | 0.05 px | 0.05 px | 0 |
| `0.1px` | 0.05 px | 0.11 px | 0 |
| `1px` | 0.32 px | 0.58 px | 0 and 1 px |

A clicked block did not have the problem, because it becomes editor text
([ADR 0032](0032-a-selected-block-is-laid-out-as-editor-text.md)), which
Sublime Text wraps by its own rules.

## Decision

**Every place where a line of Chinese or Japanese may break gets `<u> </u>`,
a space too small to see, as the HTML goes to the surface.**

- `renderer/breaks.py` adds them, called from `stylesheet.represent`. Both
  the preview and the contents panel are painted through it, after Find has
  placed its marks by offset
  ([ADR 0028](0028-find-in-preview-searches-the-rendered-text.md)) and after
  the selection has cut the body in two. So `PreviewDocument.body_html` never
  has a break in it, and Find, the selection and Copy did not change.
- The size is `0.01px`, in `resources/preview.css`, and not `0`, which opened
  a gap between all characters on Windows. A unit test keeps it that way.
- The tag is `u`. minihtml documents it, the serialiser never writes it, and
  there is one per character, so a short one matters: `<span class="…">` made
  the HTML twice as large. A document's own `<u>` is dropped by the serialiser
  as before. If `u` is ever allowed there, the break needs another tag.
- Where a line may break is the part of UAX #14 this text needs. A break may
  go either side of a Chinese or Japanese character, Latin beside it
  included. It may not go before closing punctuation, a small kana, a length
  mark or a combining mark, nor after opening punctuation.
- Characters either side of an inline tag are neighbours. A list such as
  `` `a`、`b`、`c` `` has no other place to break. The break goes outside the
  elements, so an inline code box is never split at its padding.
- **Code blocks get breaks too.** They have no horizontal scrollbar, so a
  long comment was as unreachable as a long sentence.
- **Tables do not.** Their rows are already cut to the preview's width
  ([ADR 0007](0007-table-rendering-under-minihtml.md)).
- **Korean does not.** It has spaces between its words, and it wrapped
  correctly before.

## Evidence

Linux, Xvfb, 2026-12-27, builds 4200 and 4215:

- The new scenario `cjk_wrap` passes on both. Its fixture is painted with its
  breaks, then without them, which shows the bug: the document is 200 px
  shorter by the lines that were cut off. Find marks each match once, across
  the breaks, and the document keeps its height. 1,000 characters with a break
  after each are no taller than with a break after every second one, which
  fails when a break takes room; tried with a break of 16 px, it does.
- A document whose lines all fit is the same with and without breaks, pixel
  for pixel, with inline code, bold, a link, a list, a quote and a code
  block in it.
- The break costs layout time. 60 KB of Chinese with 9,606 breaks took about
  13 ms of `sublime_text` CPU a paint without them and 36 to 50 ms with them
  (8 paints each, first one left out).
- Adding them takes 8 to 11 ms on the UI thread for a 78 KB document with
  12,700 breaks, on Python 3.8 and 3.14, and 3 ms to find that a 300 KB one
  needs none.

Windows 11 VM, 2026-12-27, builds 4200 and 4215:

- The text of #23 is cut off without breaks, as in the report, and wraps with
  them, with no gaps and with its punctuation in place. The fixture of
  `cjk_wrap` does too, and the two builds draw it the same, pixel for pixel.
- The short document has the same height with and without breaks. 926 pixels
  differ, all in the smoothing of the characters, since each break moves the
  text after it by 0.05 px.

macOS runner on GitHub, 2026-12-27, builds 4200 and 4215:

- The fixture of `cjk_wrap` is cut off without breaks and wraps with them, in
  the preview and in the contents panel, with no gaps. 1,000 characters with a
  break after each are no taller than with half the breaks. The short document
  keeps its height, and 598 pixels differ in the smoothing.

## Consequences

- Chinese and Japanese wrap at the edge of the preview and of the contents
  panel, by the usual rules for punctuation.
- A long Latin word, such as a URL, still runs past the edge and is cut off.
  A browser does not break one either.
- Thai, Lao, Khmer and Burmese are also written without spaces, but may break
  only between words, which takes a dictionary. They still break at spaces
  only.
- Text between straight quotes, as in `或"a"或"b"或"c"`, does not break beside
  a quote, since the character does not say whether it opens or closes.
- Covered by `tests/unit/test_breaks.py` and the `cjk_wrap` scenario, which is
  in the default list of the **Sublime Text on macOS** workflow.
