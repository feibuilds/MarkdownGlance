# 31. Links on a surface are command links

Date: 2026-12-15

## Status

Accepted. Changes how [ADR 0030](0030-the-preview-selects-and-copies-whole-blocks.md)
learns which modifier keys a click had.

## Context

A surface, the preview or the contents panel, is a phantom over an empty
buffer ([ADR 0001](0001-presentation-backend.md)). It hears the pointer only
through links. The phantom was built with an `on_navigate` callback, which
Sublime Text calls on the release with the `href` and nothing else. So
ADR 0030 read Shift and Ctrl from the operating system, with a reader for
each platform (`XQueryPointer`, `CGEventSourceFlagsState`, `GetAsyncKeyState`).
The macOS and Windows readers had never run, and no reader can work on a
native Wayland display.

The API reference says a command run from a minihtml link gets the click as
its `event` argument when its `want_event()` returns `True`. Measured on
builds 4200 and 4215, Linux, with real input (`xdotool`), 2026-12-15:

- A phantom with no `on_navigate` runs a `subl:` link's command itself. A
  `TextCommand` runs on the view the phantom is in, and a `WindowCommand`
  runs on its window.
- The command gets `{"button": 1, "modifier_keys": {...}, "x": ..., "y": ...}`.
  Shift arrives as `{"shift": true}`. Ctrl arrives as
  `{"ctrl": true, "primary": true}`. `x` and `y` are window coordinates, and
  `view.window_to_layout` turns them into document coordinates.
- A drag reports the link it ends on, at the release point, as before.
- A phantom *with* `on_navigate` hands a `subl:` href to the callback, which
  is how the package has always routed its own `subl:` links.
- `on_hover` fires over the phantom, but always with point 0 and
  `HOVER_MARGIN`, so it says nothing.

## Decision

**A surface's phantom has no `on_navigate`, and every link on it is a
`subl:` link to `mdglance_link`, with the original href as the argument.**

- `PhantomViewBackend.update` rewrites the links as it paints
  (`command_links`), so the renderer, Find, the selection marks and every
  check on the HTML keep working with plain hrefs. What the backend
  remembers, and compares against to skip a repaint, is the HTML before the
  rewrite.
- `mdglance_link` is a `TextCommand` that wants the event. It passes the view,
  the href and the event to `Container.follow_link`. That goes on to
  `handle_link`, which decides what a link does, as it did before.
- A block click takes Shift and `primary` (Ctrl, or Cmd on macOS) from
  `event["modifier_keys"]`. `adapter/modifiers.py` is gone.
- The JSON for the argument is written straight from the attribute-escaped
  href. A `&quot;` becomes `\&quot;` and a backslash is doubled; nothing else
  changes. Links with neither, which is nearly all of them, go through one
  regular expression template with no Python call per link.

## Evidence

Build 4215, Linux, Xvfb, 2026-12-15, on `tests/fixtures/benchmark-100k.md`
(3,081 links):

- The HTML grows from 332 to 490 KB. Layout cost, read as `sublime_text` CPU
  per full layout over eight alternations, stays at a median of 40 ms both
  ways; on `st4-native-redesign-design.md` it is 30 ms both ways.
- The rewrite costs 2.8 ms on Python 3.14 and 4.6 ms on Python 3.8 per paint
  that changes the HTML. Through `json.dumps` and `html.escape` per link it
  was 15 to 20 ms. All 3,081 hrefs decode to the same values either way.
- The `select` scenario now checks that each click arrives through
  `mdglance_link` with an event, Shift as `shift`, and Ctrl as `ctrl` and
  `primary`. `pane_routing` clicks a heading in the contents panel for real,
  and `panel_navigation` drives the panel. All three pass.

## Consequences

- Modifier keys come from Sublime Text on every platform and display server.
  This drops about 120 lines of `ctypes` code that had run only on Linux.
- Every click carries its window position. Nothing uses it yet.
- A new kind of link needs no wiring in the backend. `handle_link` is still
  the one place that decides what a link does.
- A phantom on a surface must not be given an `on_navigate` again: Sublime
  would hand it the hrefs, and the command would never run.
  `tests/unit/test_phantom_view.py` pins this.
- The HTML handed to minihtml is about half as big again on a link-heavy
  document. That cost no layout time, but it is the first number to look at
  if layout ever gets slower.
