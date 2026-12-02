# 25. The preview can have a colour scheme of its own

Date: 2026-12-03

## Status

Accepted. Answers [#21](https://github.com/feibuilds/MarkdownGlance/issues/21).

## Context

The preview and the contents panel are painted in the colour scheme of the
document they show: the palette `theme_snapshot` reads off the source view,
and the scheme settings mirrored onto each surface so that minihtml resolves
`var(--background)` and the rest the same way. #21 asked for a preview in a
scheme of its own -- a dark editor beside a light preview, which reads the way
the document will look once published -- with "follow the editor" kept as the
default.

Everything that colours the preview already goes through one `ThemeSnapshot`:
the stylesheet's body colours, the scheme a surface is put on, the scheme
fenced code is tokenised under ([ADR 0021](0021-fenced-code-is-coloured-by-the-editors-syntaxes.md)),
the background a Mermaid diagram is drawn on and the foreground a formula is
typeset in. A second scheme only has to produce a second snapshot.

Two facts about Sublime Text decide how, both measured on build 4215:

- **Only Sublime can resolve a scheme.** A `.sublime-color-scheme` has
  variables, colour functions, `extends` and the user's overrides under
  `Packages/User`, and a `.tmTheme` is a plist. Setting `color_scheme` on a
  view and reading `view.style()` straight after returns the resolved palette
  on the same tick; a hidden output panel made, read and destroyed costs
  about 0.25 ms.
- **A scheme Sublime cannot find raises a modal dialog** when a view is given
  it, and the dialog stops the UI thread until dismissed. The preview puts its
  scheme on a view at every repaint.

## Decision

**One setting, `color_scheme`, empty by default.** Empty, the preview and the
contents panel follow the source, exactly as before. Otherwise it names a
scheme the way Sublime Text's own `color_scheme` does: a file name, a
`Packages/...` path, or `auto`, which then picks between the global light and
dark schemes.

**Resolved in a hidden output panel, not parsed.** `theme_snapshot(view,
color_scheme)` makes an unlisted output panel, gives it the scheme, reads its
palette and its scheme settings, and destroys it before returning. It is not
cached: at 0.25 ms it is cheaper than deciding when a cache is stale, and an
edit to the scheme file shows at the next repaint. The panel is marked so the
package's own listeners skip it, as the highlighter's is.

**The surface gets the panel's scheme settings, not only the name.** The
snapshot's `scheme` is the panel's `color_scheme`, `dark_color_scheme` and
`light_color_scheme`, which an output panel inherits from Preferences. So
`auto` on the surface resolves to the same scheme it did in the panel, and not
to a Markdown-only pair the source may carry.

**The syntax stays the source's.** A fence is recognised by the Markdown
syntax the editor uses for the document, and coloured in the preview's scheme.

**Checked once, when the settings load.** `SettingsAdapter` asks
`sublime.find_resources` whether the name exists -- any resource with that
file name for a bare name, that exact resource for a path -- and drops one
that does not, with a console line, so the preview keeps following the
source. A glob is refused, since `find_resources` would expand it. A scheme
deleted while it is in use is not caught; a restart or any settings change
catches it.

**A change re-renders.** `color_scheme` is a render key: a diagram, a formula
and highlighted code carry colours fixed at the parse.

## Consequences

- Under a scheme of its own the preview no longer moves when the editor's
  scheme changes; that is the point. The source's `on_change` still asks for a
  new snapshot, which comes back equal and costs a fraction of a millisecond.
- One more hidden panel is made per snapshot while the setting is on: one per
  render and one per focus change. Neither shows in the UI or in `panels()`
  afterwards.
- **Open in Browser** keeps following the browser's own light or dark
  preference; it never followed the editor's scheme either.
