# 26. The preview can open by itself

Date: 2026-12-03

## Status

Accepted. Answers [#16](https://github.com/feibuilds/MarkdownGlance/issues/16).

## Context

A preview opens only when asked for, by **Open Preview to the Side** or
**Toggle Full-Screen Preview**. #16 asked for one that is always there, the way
an editor can be told to open Markdown as a preview. Two attempts came first:
[#18](https://github.com/feibuilds/MarkdownGlance/pull/18) opened a
side-by-side preview from `on_load`, and a proposal in #16 named the setting
`auto_open_preview` and listed what it had to get right: duplicate previews,
the session restore, the focus, and a preview closed by hand.

Measured on build 4215 against #18, the event order is what makes it hard,
and Sublime Text does not document it:

- A file opened from disk is activated while it is still loading, before it
  has a syntax, then loaded. Only the load sees it as Markdown.
- Goto Anything shows the highlighted file in a **transient** view and loads
  it there. Enter keeps the same view and sends only `on_activated`, with no
  second load. Escape closes it.
- A single click in the sidebar opens a *semi*-transient view, which is in
  `window.views()` and loads like any other.
- A file restored at startup, by `hot_exit` or a project, is activated but
  never loaded, and before the plugin is ready to hear it.

#18 opened from the load alone, so it opened during Goto Anything, which made
a view, took the focus and closed the overlay mid-search; it missed the file
Enter then kept; it put the focus in the preview; and opening a file over a
full-screen preview dropped it to side by side. It also asked again on every
load, so a preview closed by hand came back.

## Decision

**One setting, `auto_open_preview`, with three values.** `"off"`, the
default, changes nothing. `"side_by_side"` and `"full_screen"` name the mode a
preview opens in, the way the two open commands do. A boolean would have
fixed the mode to side by side, and the request in #16 is as much for a
preview in the source's place as beside it.

**Once per view, the first time it settles in front.** Every activation and
every load already ends in `_settled`, after the reconcile, the restore and
`follow_focus`; `auto_open` runs last there. It acts on a view that is the
window's active view, Markdown, and not transient, and records the view's id
whether or not a preview opened, so a preview closed by hand stays closed for
that view. Another file brought to the front for the first time opens it
again. The record is per process and is not saved.

**Transient views wait.** A file Goto Anything is only showing is skipped;
the activation that Enter sends is the one that counts. Nothing is made while
the overlay is open, so it is never interrupted. A semi-transient view from a
sidebar click is not skipped: it is a file the user went to.

**The restore goes first.** While a pane a previous process left behind is
still waiting to be filled ([ADR 0018](0018-groups-outlive-the-process-that-made-them.md)),
`auto_open` does nothing; the restore is retried on the next activation and
`auto_open` with it. At startup the container asks once for each window's
active view after its first reconcile, since that view's activation came
before the plugin could hear it.

**Side by side leaves the focus in the source; full screen takes it.** A
side-by-side preview is something to glance at while editing, so the focus is
put back where it was. A full-screen preview stands in for the file, so it is
in front and focused, and **Toggle Full-Screen Preview** from it closes it and
returns to the source, as before.

**A window that already has a preview keeps its mode.** It follows the focus
already, so a new file only changes what it shows. The one addition is in
`"full_screen"`: a full-screen preview is moved into the new file's group and
brought to the front, so that each file opened is first seen as a preview. A
side-by-side preview is never turned into a full-screen one, nor the other way
round.

## Consequences

- With `"full_screen"`, clicking a tab for the first time brings the preview
  to the front of it; the second time, the file stays in front. That is the
  once-per-view rule seen from a window with many tabs restored at startup.
- A new, unsaved buffer is not Markdown when it is activated, and there is no
  load, so a syntax set on it afterwards opens nothing until it is activated
  again.
- A package reload starts a new record, so a preview closed by hand can come
  back for the file in front.
- `_open_surface` now reads the focus before it splits a group off. Splitting
  focuses the new, empty group, so the old order found no view to put the
  focus back on; nothing used `focus=False` with a split until now.
