# 29. Files open beside the source, not in the preview's or the panel's pane

Date: 2026-12-04

## Status

Accepted.

## Context

Reported on 2026-12-04: with a preview and the contents panel open, files
opened later "sometimes open in the table-of-contents pane", and closing them
left a blank column on the right.

Sublime Text opens a file in the **active group**. Focusing the preview or the
panel makes its group the active one, and nothing in this package moved a file
that landed there. Measured on build 4215 with the `pane_routing` scenario
before the change, with the panel focused: `open_file` (what the sidebar and
File > Open do), Goto Anything followed by Enter, and `Ctrl+N` all put the file
in the panel's group. With the preview focused, the file went into the
preview's group. A file there hides the surface behind it. When the Markdown
file was closed with such files still open, `LayoutOwner.release` kept the
group, because it was not empty. Once those files were closed as well, nothing
owned the group any more, and the window was left with **three empty groups**.

The reader did not even have to click anything. A panel opened by a render
read the focus *after* `acquire_panel` had split its group off, and splitting
focuses the new, empty group. So it read nothing, gave nothing back, and
`new_file` left the focus on the panel. Right after a preview opened with
`enable_toc` on, the active group was the panel's.

Clicking a heading in the panel is not a cause: measured with a real click, it
navigates and leaves the focus on the source. Clicking the preview,
`Ctrl+Shift+B` and keyboard scrolling do focus a surface, and they have to
([ADR 0020](0020-keys-scroll-a-surface.md)).

## Decision

**A view being opened in a group this package made is moved to the source's
group.** `LayoutOwner.home_group` walks left from the group, past every group
the owner made, to the first one it did not make. That is the mirror of the
walk in `acquire_panel`. `Container.place` runs from `on_new` and `on_load`.
It puts the view after the active tab of that group, and gives it the focus
again if it had it. It acts only when a view is *opened*, never when one is
activated, so a tab the user drags into the preview's pane stays there, as
[ADR 0018](0018-groups-outlive-the-process-that-made-them.md) promises.

The panel also reads the focus before it splits, so a panel nobody asked for
no longer keeps it.

The two kinds of temporary view are handled separately, because moving either
one turns it into a permanent tab (measured on 4215):

- **Goto Anything's transient view** is left where it is while the user types.
  Moved at that point, it became a tab, and Escape no longer closed it. Enter
  keeps the same view and activates it again
  ([ADR 0026](0026-the-preview-can-open-by-itself.md)). `place` remembers the
  view, and `place_kept` moves it on that activation, once it has stopped
  being transient. Escape closes the view, and `on_pre_close` forgets it.
  Steering the focus before Goto Anything opens would have been better, but
  `show_overlay` from its key binding is not reported to `on_window_command`.
- **A sidebar single click's semi-transient view** is moved, and becomes a
  permanent tab. The API cannot open a semi-transient view in another group:
  `open_file` with `SEMI_TRANSIENT` gives a permanent view, and with
  `TRANSIENT | SEMI_TRANSIENT` it gives a transient one. Only the first click
  after the preview or panel had the focus pays this cost. The focus is beside
  the source afterwards, so the next click opens a normal preview tab there.
  This was checked with a real pointer.

## Consequences

- The preview's and the panel's groups hold their surfaces and nothing else,
  so the panel keeps the narrow width `fit` gives it. Closing the Markdown file
  takes both groups away again, with no empty pane left.
- With the focus in the preview or the panel, Goto Anything shows the file
  being browsed in that pane until Enter or Escape.
- A full-screen preview stands in the source's own group and makes no group,
  so it changes nothing there.
- `.claude/skills/run-markdownglance/scenarios/pane_routing.py` covers every
  path except the sidebar, which needs a pointer at coordinates that depend on
  the platform. It passes on builds 4200 and 4215.
