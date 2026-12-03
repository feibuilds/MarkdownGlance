# MarkdownGlance architecture

## Boundaries

`adapter` translates Sublime commands and events into use cases. `application`
owns sessions, scheduling and orchestration through ports. `domain`, `renderer`
and `assets` are independently testable Python. `presentation` owns native
surfaces and layout bookkeeping.

The selected backend is a read-only scratch `View` containing one block
`Phantom`. Heading position ratios provide programmatic TOC navigation. Layout
ownership is fingerprinted; restoration occurs only for an empty, unchanged,
plugin-created group after its last holder closes.

A window outlives the process that arranged it: Sublime persists the layout and
not the scratch surfaces standing in it. `presentation/window_record.py` keeps
one entry in `window.settings()` -- the groups this package made, under their
roles, the cell count they were made in, and the document and zoom on the
preview -- which Sublime does persist. On the way back in, `UseCases.restore`
fills those panes again and `LayoutOwner.reclaim` takes away the ones it
cannot. See [ADR 0018](adr/0018-groups-outlive-the-process-that-made-them.md).

With `auto_open_preview` set, a preview also opens without a command:
`UseCases.auto_open` runs last in every activation and load the view listener
handles, after that restore and after the stage has followed the focus, and
acts once per view, on the active Markdown view that is not transient. A view
Goto Anything is only showing waits for Enter. See
[ADR 0026](adr/0026-the-preview-can-open-by-itself.md).

The table of contents and the outline are sized to their content rather than to
a fixed share of the window. `renderer/measure.py` estimates the pixels the
longest entry needs from per-character advances, and `LayoutOwner.acquire` and
`LayoutOwner.fit` turn that into the boundary between the group and the one it
was split from — never wider than the role's share, never past the point where
the fingerprint says the user has moved the divider by hand.

A `PreviewSession` is a document, not a pane: its generations, its parsed
document, its assets, its theme. The pane is a `PreviewStage`, one per window,
holding the surface, which document is on it, and everything that belongs to
the viewport rather than to any document -- the mode, the zoom, the table
budget measured from its width, and where each document was scrolled to. That
is what lets a window hold ten Markdown files and one preview tab.
`SessionManager` owns the stages and decides which document goes on one; the
use cases paint it, through `on_show`. Every paint asks `_showing_stage` first,
so a document rendered while nobody is looking at it -- a Replace All across a
project, a reload from disk -- reaches the panel's heading list and no surface.

A second, independent surface is the contents panel: `application/panel.py`
splits the same way -- a `PanelDocument` per Markdown buffer, a `PanelStage`
per window -- reaching the host only through injected read-text, read-caret and
reveal-line callables. It shares the
backend, the layout owner and the stylesheet with the preview, and nothing
else: no render, no assets, no generations. `SessionManager.reconcile` asks
`foreign_surface` before closing an owned surface it does not recognise, which
is how panel surfaces survive a sweep run for previews.

The panel draws one of two halves, chosen by which tab the window has settled
on. With the source focused it draws the outline `renderer/outline.py` scans
out of the raw Markdown -- ATX and setext headings by line, so every entry maps
to a row the caret can move to -- and with the preview focused it draws
`renderer/toc.py`'s table of contents over the headings the last render
produced. `UseCases.present` pushes each rendered document in through
`document_rendered`; the panel never reaches back for one, and a preview that
closes takes only the half that belonged to it. Both halves are one surface in
one group, so switching is a repaint and nothing moves on screen.

Fenced code is coloured during the parse. `renderer/highlight.py` collects
every block that names a language and hands them, in one call, to the
`Highlighter` the container injects; `adapter/highlighter.py` answers by
tokenising them as Markdown fences in a hidden output panel that has the
source's Markdown syntax and colour scheme, which it destroys again before
returning. The colours land in the HTML as inline styles on generated spans,
so a theme change re-renders a highlighted document rather than repainting
it. See [ADR 0021](adr/0021-fenced-code-is-coloured-by-the-editors-syntaxes.md).

The stylesheet is the package's own. The one part a user can change is the
body font: `font_family`, validated into a CSS list in `domain/settings.py`,
is written after `preview.css` by `renderer/stylesheet.py` and reaches what
inherits from `body`, never code or tables. See
[ADR 0022](adr/0022-the-preview-font-is-a-setting-not-a-stylesheet.md).

Colours come from one `ThemeSnapshot` per paint, which `Container.theme`
takes for every caller. It is the source's own palette and scheme settings,
or, with `color_scheme` set, the palette of that scheme as Sublime resolves it
in a hidden output panel that `adapter/theme.py` makes and destroys on the
spot. The syntax is always the source's. `SettingsAdapter` drops a scheme name
`sublime.find_resources` cannot find, because a view given one raises a modal
dialog. See
[ADR 0025](adr/0025-the-preview-can-have-a-colour-scheme-of-its-own.md).

## Reliability and safety

Each immutable `RenderRequest` contains a generation. A session has at most one
render in flight; edits coalesce and the newest requested generation dispatches
immediately after completion. Results return to the UI thread and are applied
only to a live session at its current generation.

Asset fetching uses a separate four-worker executor, a 64 MiB in-memory LRU,
30-second negative caching, HTTPS by default, at most five redirects, a 15-second
timeout, 10 MiB response limit, and 4096 px dimension limit. Only
`AssetKey.safe_label` is diagnostic-safe; Mermaid and math locators are never
logged, since each carries document text.

Decision details and experiment evidence are in the repository-level
`docs/adr/` directory.
