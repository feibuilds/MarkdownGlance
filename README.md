# MarkdownGlance

[![CI](https://github.com/feibuilds/MarkdownGlance/actions/workflows/markdown-glance.yml/badge.svg)](https://github.com/feibuilds/MarkdownGlance/actions/workflows/markdown-glance.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Sublime Text](https://img.shields.io/badge/Sublime%20Text-4200%2B-orange.svg)](https://www.sublimetext.com/)

See your Markdown as you write, right inside Sublime Text 4. Keep a live
preview beside your text, or switch to a full-screen preview to read without
distractions. No browser needed.

<picture>
  <source media="(prefers-color-scheme: light)" srcset="docs/screenshots/preview-and-toc-light.png">
  <img alt="Markdown preview in Sublime Text, showing headings, a table and a Mermaid diagram, with a clickable table of contents on the right" src="docs/screenshots/preview-and-toc-dark.png">
</picture>

A preview with the optional table of contents enabled. Colours follow your
editor's color scheme, in both [dark](docs/screenshots/preview-and-toc-dark.png)
and [light](docs/screenshots/preview-and-toc-light.png) themes.

## Features

- **Preview as you type**, even before you've saved the file.
- **Read your way**: side-by-side or full-screen preview, with adjustable zoom.
- **Keep your theme**: the preview follows your editor's colours.
- **Navigate long documents** with one panel that shows the source outline
  while you edit and the preview's table of contents while you read, or with
  a floating list of headings you call up over the preview.
- **One preview, whatever you have open**: the preview and the contents panel
  follow you between files rather than piling up a tab each.
- **Where you left it**: reopen Sublime Text and the preview comes back on the
  same document, in the same pane, at the same zoom.
- **View images and tables**, including local and remote images. Sublime
  Text's minihtml draws PNG, JPEG and GIF; an SVG — a diagram beside the
  document, or the badges at the top of a README — is drawn as a PNG by
  [resvg](#svg-images) on your machine, with nothing uploaded. An image in a
  format neither can draw, WebP most often, says so in place, and **Open in
  Browser** shows the document with those images drawn.
- **See task-list status at a glance**: `[x]` and `[ ]` render as checked
  and unchecked boxes, coloured to match the preview. They are read-only; edit
  the Markdown source to change a task.
- **Read code in colour**: a fenced block that names its language is
  highlighted with the editor's own syntaxes and colour scheme, the way it
  looks in the source.
- **Copy from the preview**: click a paragraph and drag across the words you
  want, or copy the whole block; `Ctrl+C` copies it as you see it, without the
  Markdown.
- **Add diagrams and formulas** with optional Mermaid and LaTeX math support.
- **Open in Browser** when you want to see the document as a web page.

## Requirements

Sublime Text build 4200 or newer, on Linux, macOS or Windows, with Package
Control installed to manage the required libraries.

To display SVG images, [resvg](https://github.com/linebender/resvg) as well;
see [SVG images](#svg-images). Everything else works without it.

## Installation

### Package Control

MarkdownGlance is on [Package Control](https://packagecontrol.io/packages/MarkdownGlance).

1. Open the Command Palette (**Tools → Command Palette…**) and run
   **Package Control: Install Package**.
2. Type `MarkdownGlance` and press Enter.

Package Control installs the libraries the preview needs, and updates the
package when a new version is released.

If you installed MarkdownGlance by hand before it was on Package Control,
delete its folder from the directory that **Preferences → Browse Packages…**
opens, then install it as above so that updates reach you. To run it from a
Git checkout instead, see [CONTRIBUTING.md](CONTRIBUTING.md#trying-a-change-in-sublime-text).

### Open your first preview

Open a Markdown file, then run **MarkdownGlance: Open Preview to the Side**
from the Command Palette. The preview updates as you type.

To have it open by itself whenever a Markdown file comes to the front, set
`auto_open_preview` to `"side_by_side"`, or to `"full_screen"` to see each
file you open as a preview first. Each file opens it once, so a preview you
close stays closed until you go to another file.

If a dialog reports missing libraries, run **Package Control: Satisfy
Libraries** again and restart Sublime Text.

## Commands

All commands are available from the Command Palette. On macOS, use `Cmd`
instead of `Ctrl` for the shortcuts below.

| Command | Shortcut |
| --- | --- |
| MarkdownGlance: Open Preview to the Side | `Ctrl+K`, then `V` |
| MarkdownGlance: Toggle Preview | `Ctrl+Shift+V` |
| MarkdownGlance: Toggle Contents Panel | `Ctrl+Shift+B` |
| MarkdownGlance: Go to Heading | `Ctrl+R`, in the preview |
| MarkdownGlance: Find in Preview | `Ctrl+F`, in the preview |
| MarkdownGlance: Zoom In / Out | `Ctrl+=`, `Ctrl+-` |
| MarkdownGlance: Reset Zoom | `Ctrl+0`, in the preview |
| Preferences: MarkdownGlance Settings | — |
| Preferences: MarkdownGlance Key Bindings | — |
| MarkdownGlance: Copy Diagnostics | — |
| MarkdownGlance: Open in Browser | — |

**Toggle Preview** switches between your Markdown text and a full-screen
preview. Closing a preview leaves your source files open.

**Zoom** works from your Markdown file as well as from the preview: with a
preview open, `Ctrl+=` and `Ctrl+-` resize it rather than the editor font, and
holding `Ctrl`/`Cmd` while scrolling over the preview zooms it without clicking
it first. With no preview open they are Sublime's own font size. `Ctrl+0`
resets the zoom from inside the preview; in your file it stays Sublime's
**Focus Side Bar**.

**Scrolling with the keyboard**: in the preview and the contents panel, `Up`
and `Down` move a line, `Page Up` and `Page Down` a screen, and `Home` and
`End` go to the top and the bottom (`Ctrl+Home` and `Ctrl+End` too, and
`Cmd+Up` and `Cmd+Down` on macOS). A preview has the focus when it opens, and
`Ctrl+K`, `V` in your file gives it back the focus.

**Selecting and copying**: Sublime Text cannot select text inside a preview,
so a click on a paragraph, a heading, a list item or a code block turns that
block into editor text, in place and all of it selected. From there it is
ordinary text: drag across part of it, double-click a word, or extend the
selection with `Shift` and the arrow keys, and `Ctrl+C` copies what is
selected. While it is editor text the block is drawn plainly, without bold
or links; code keeps its colours. To copy several blocks, `Shift`+click another to
select everything in between, or `Ctrl`+click (`Cmd`+click on macOS) to add
or remove one; a table is always selected whole. `Escape` clears, and
`Ctrl+A` selects everything. Copied text is as it is shown, without the
Markdown: blocks a blank line apart, list items one per line, code exactly
as written, and a table as tab-separated rows that paste into a spreadsheet.
Links still open when you click them. Pictures, diagrams and display formulas
cannot be selected.

A window has one preview, however many Markdown files you have open in it. It
shows whichever one you are working on and is named for it, and it remembers
where you had scrolled to in each. Files you have not looked at yet are
rendered the first time you focus them; after that, switching between them is
immediate.

**Open in Browser** creates a temporary HTML page and opens it in your default
browser. It can display diagrams and formulas even when they are disabled in
the live preview. See [Network and privacy](#network-and-privacy) for how these
are rendered and how embedded scripts are handled.

### Changes to default shortcuts

While you're editing Markdown, `Ctrl+Shift+V` opens the preview instead of
**Paste and Indent**, and `Ctrl+Shift+B` opens the contents panel instead of
**Build With…**. These shortcuts also work inside the preview and the panel.
They don't change shortcuts in other source files.

Normal paste (`Ctrl+V`) and build (`Ctrl+B`) still work. **Paste and Indent**
is also available from the **Edit** menu. To customise the shortcuts, run
**Preferences: MarkdownGlance Key Bindings** and add your preferred bindings
in the user file.

## The contents panel

Press `Ctrl+Shift+B` for a list of the document's headings beside it. Click one
to go to it. There is one panel per window, showing the file you are working
on, and it shows the half that matches whatever you are looking at:

- **Editing the source** — the headings of the file as you have written them,
  updating as you type, with your current section highlighted. This works with
  no preview open at all.
- **Reading the preview** — the headings of the rendered document, with the
  section you last jumped to highlighted.

Clicking an entry takes you to that section in **both** panes: the caret moves
to it and the preview scrolls to it, whichever half you clicked and wherever
the focus is. You do not have to click the preview first.

![The contents panel beside the source, with the current heading highlighted](docs/screenshots/source-outline.png)

The shortcut opens and focuses the panel. If it's already open, the shortcut
focuses it; press it again from inside the panel to close it.

With `"enable_toc": true` in settings, the panel also opens by itself for
previews that meet the length and heading thresholds (`toc_minimum_length` and
`toc_minimum_headings`). That setting governs only whether it opens on its
own; one you opened yourself shows both halves whichever way it is set.
Closing its tab hides it until you ask for it again.

The panel adjusts its width to fit the headings. Drag the divider if you
prefer to set the width yourself.

**Go to Heading** (`Ctrl+R` in the preview) shows the same list as a floating
box over the preview instead, with no pane of its own. It opens on the section
you are reading. Type to filter, and the preview scrolls as you move through
the list. Press `Enter` to go to a heading, or `Escape` to return to where you
were. In your Markdown file, `Ctrl+R` is still Sublime Text's **Goto Symbol**.

**Find in Preview** (`Ctrl+F` in the preview) searches the rendered text, not
the Markdown. Every match is marked as you type, starting from the part you
are looking at. `Enter` and `Shift+Enter` (or `F3` and `Shift+F3`; `Cmd+G` and
`Cmd+Shift+G` on macOS) step
through them and scroll the preview; `Escape` clears the marks. In your
Markdown file, `Ctrl+F` is still Sublime Text's **Find**.

## Settings

Run **Preferences: MarkdownGlance Settings** from the Command Palette. The
left pane explains every setting; add your choices in the right pane and save.

Common options:

| Setting | What it does | Default |
| --- | --- | --- |
| `auto_open_preview` | Open the preview by itself for a Markdown file: `"side_by_side"` or `"full_screen"` | `"off"` |
| `enable_toc` | Open the contents panel by itself for longer previews | `false` |
| `enable_mermaid` | Render Mermaid diagrams using an online service | `false` |
| `mermaid_renderer_path` | Draw diagrams locally with `merman-cli` or `mmdc` instead | `""` |
| `enable_math` | Render LaTeX formulas using an online service | `false` |
| `auto_width` | Fit the contents panel's width to its headings | `true` |
| `enable_svg` | Draw SVG images with a local renderer | `true` |
| `svg_renderer_path` | Where that renderer is, when it is not on your `PATH` | `""` |
| `enable_syntax_highlighting` | Colour fenced code the way the editor does | `true` |
| `font_family` | The font for the preview's text, such as `"Inter"` | `""` |
| `color_scheme` | A colour scheme for the preview, such as `"Breakers.sublime-color-scheme"` for a light one beside a dark editor; empty follows the editor | `""` |

Before enabling diagrams or math, read [Network and privacy](#network-and-privacy).

## Tables

Markdown tables appear as aligned columns in a fixed-width font and adjust to
the preview's width. For a traditional web-style table, use **Open in Browser**.

## Code blocks

A fenced block that names its language — ` ```python `, ` ```js `, ` ```sh ` —
is coloured by Sublime Text itself, with the syntax and colour scheme the
editor uses for that fence in the source. Any language the editor highlights
is highlighted in the preview, under the same names, including syntaxes from
packages you have installed. A block with no language, or one the editor does
not know, stays plain. Change colour scheme and the code follows it.

Nothing is sent anywhere. Colour costs the preview some work on very long
documents with many blocks; set `"enable_syntax_highlighting": false` to
show all code plain. **Open in Browser** shows code plain either way.

## SVG images

minihtml decodes PNG, JPEG and GIF and nothing else, so an SVG is converted to
a PNG before it is shown. The conversion happens on your machine, with
[resvg](https://github.com/linebender/resvg): install it, and a local drawing
or a remote badge appears like any other image. Without it, the image reads
*No SVG renderer* in place.

Its releases carry ready-made binaries for Linux and macOS; put one on your
`PATH`, or set `svg_renderer_path` to it:

```json
{
    "svg_renderer_path": "/home/you/.local/bin/resvg"
}
```

On Windows, build it with `cargo install resvg` until a binary is published.

The image is drawn at twice the size it is shown at, so it stays sharp on a
high-DPI display, and the conversion runs off the editor's thread — a large
drawing shows *Loading* and then appears. A local SVG may reference images
beside it; one downloaded from the web is drawn without access to your files.
Nothing is uploaded, and the document keeps its original image reference.
resvg draws static SVG: animation and scripts are outside what it does, and
HTML labels inside `foreignObject` — which Mermaid exports by default — are
drawn as empty boxes rather than an error. An image the renderer rejects reads
*Could not be drawn*. **Open in Browser** shows any of these as a browser
would. Set `"enable_svg": false` to turn the whole thing off.

## Local Mermaid diagrams

With `enable_mermaid` on, diagrams go to `mermaid_server` unless you name a
renderer on your own machine. Set `mermaid_renderer_path` to
[merman-cli](https://github.com/Latias94/merman) or to mermaid-cli's `mmdc`,
and the diagram is drawn there instead; its source is not sent anywhere:

```json
{
    "enable_mermaid": true,
    "mermaid_renderer_path": "/opt/homebrew/bin/merman-cli"
}
```

merman-cli (`brew install merman-cli`, `scoop install merman-cli`, or `cargo
binstall merman-cli`) is a single native binary and the quicker of the two. It
does not run a browser: bold and italic in a label are drawn plain, Font
Awesome icons are left out, and a label can wrap a little differently.
`mmdc` (`npm install -g @mermaid-js/mermaid-cli`) runs Mermaid itself in
headless Chromium, so it draws exactly what Mermaid does, at around a second
per diagram. A bare name is looked up on the `PATH`; give the full path if
Sublime Text cannot see it.

On Linux, merman-cli's prebuilt binary needs glibc 2.38 or later; on an older
system such as Ubuntu 22.04, `cargo install merman-cli` builds one that runs.
merman-cli 0.9.3 can fail every diagram on a desktop with many fonts
installed, with `native font limit system-cmap-bytes exceeded` in the
console; 0.9.2 is not affected.

Diagrams use Mermaid's `classic` look, with plain borders. Set
`"mermaid_look": "neo"` for Mermaid 12's gradient borders and drop shadows,
which merman-cli and mermaid.ink would otherwise default to; a diagram's own
front matter overrides either.

Like an SVG, a diagram is drawn at twice the size it is shown at, off the
editor's thread, and a run that outlives `mermaid_timeout_seconds` is ended,
along with any browser it started. A diagram the renderer cannot draw --
usually a syntax error -- reads *Could not be drawn*, and the renderer's own
message is in the console (**View → Show Console**).

## Math

Set `"enable_math": true` to display LaTeX formulas written as `$...$`
(inline) or `$$...$$` (a separate block). Formulas appear as images that match
your editor's colours. With math disabled, you'll see the original formula
text instead.

## Network and privacy

Regular Markdown text is rendered inside Sublime Text. Features that access
the network are:

- **Remote images** are downloaded from their URLs. Insecure HTTP images are
  blocked by default, downloads have time and size limits, and downloaded
  images are cached only in memory.
- **SVG images** are converted on your machine by a renderer you install. The
  image is not uploaded and no service is involved; the renderer runs as a
  short-lived process with a timeout.
- **Diagrams and math in the live preview** are off by default. Enabling them
  sends the diagram or formula text and a theme colour to the configured
  service: `mermaid_server` (default: `https://mermaid.ink`) or `math_server`
  (default: `https://latex.codecogs.com`). With `mermaid_renderer_path` set,
  diagrams are drawn on your machine instead and are not sent anywhere.
- **Open in Browser** downloads Mermaid and KaTeX from jsDelivr when needed,
  then renders diagrams and formulas in your browser without sending their
  text to a rendering service. Remote images may still load from their URLs.
  The exported page preserves embedded HTML and scripts, so only use this
  command with documents you trust.

**Copy Diagnostics** leaves out document text, file paths, URLs, and diagram
and formula contents.

## Documentation

- [Migrating from MarkdownLivePreview](docs/migration.md)
- [Changelog](CHANGELOG.md)
- [Security policy](SECURITY.md)
- [Architecture](docs/architecture.md)
- [Architecture decision records](docs/adr) — implementation details and design decisions
- [Manual test plan](docs/manual-test-plan.md)

## Contributing

Issues and pull requests are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md)
for setup, testing, and pull request guidance. When reporting a problem,
include what you expected, what happened, and the output of
**MarkdownGlance: Copy Diagnostics**.

## Acknowledgements

Inspired by [MarkdownLivePreview](https://github.com/math2001/MarkdownLivePreview)
by Mathieu Paturel. Thank you for showing how useful a Markdown preview inside
Sublime Text can be. MarkdownGlance is an independent implementation for
Sublime Text 4.

## My Markdown workflow

I use [Auto Save After Delay](https://github.com/feibuilds/sublime-auto-save-after-delay)
alongside MarkdownGlance. MarkdownGlance keeps the preview up to date while I
write; Auto Save After Delay saves the file when I pause typing.

## License

MIT. See [LICENSE](LICENSE). The `Markdown` and `pymdown-extensions` libraries
are installed through Package Control and have their own licenses.
