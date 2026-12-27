---
name: run-markdownglance
description: Run, drive and screenshot MarkdownGlance inside a real portable Sublime Text on Linux, unattended -- build 4215 (Python 3.14) by default, build 4200 (Python 3.8) on request. Use when asked to run the plugin, verify a preview change in the real app, take a screenshot of the preview, or run a manual-test-plan step automatically (math, mermaid, images, tables). Also covers the pure-Python unit tests.
---

MarkdownGlance is a Sublime Text 4 package; the app is Sublime Text itself.
It is driven by a probe package that runs *inside* Sublime Text
(`.claude/skills/run-markdownglance/probe/probe.py`), executing a scenario
file phase by phase against the live render session, while
`.claude/skills/run-markdownglance/drive.sh` launches the portable binary,
screenshots the window between phases and prints a pass/fail table. A
portable profile under `/tmp/mdglance-st` keeps the user's own Sublime Text
untouched. All paths below are relative to the repository root.

## Prerequisites

Linux x86_64 with an X11 display, or none plus `xvfb-run`. Tools the driver
checks for: `xdotool`, `wmctrl`, `import` (ImageMagick), and `xvfb-run` for
headless runs. On Ubuntu they are the packages `xdotool wmctrl imagemagick
xvfb`. Also `python3` with `pip`, `curl` and `tar` with xz. This host had
all of them already:

```bash
for t in xdotool wmctrl import xvfb-run python3 curl; do command -v $t; done
```

Network access to `download.sublimetext.com` (once per build, about 20 MB,
cached under `~/.cache/markdownglance/`) and, for the math and Mermaid
scenarios, to the rendering servers the package uses.

## Setup

Builds the portable profile: extracts Sublime Text, links this checkout in as
`Data/Packages/MarkdownGlance` and the probe as `Data/Packages/MdglanceProbe`,
pip-installs the two Package Control libraries into the plugin host's library
directory, and writes conservative preferences (`hot_exit` off, software
rendering). Idempotent; rerun after a clone.

```bash
.claude/skills/run-markdownglance/setup.sh                         # 4215 -> /tmp/mdglance-st
MDGLANCE_ST_BUILD=4200 .claude/skills/run-markdownglance/setup.sh  # 4200 -> /tmp/mdglance-st-4200
```

The two builds are the two plugin hosts the package supports, and each gets
the library pair the channel serves it:

| Build | Host | Libraries | Directory |
| --- | --- | --- | --- |
| 4215, the default | Python 3.14 | Markdown 3.11, pymdown-extensions 12.1 | `Data/Lib/python314` |
| 4200 | Python 3.8 | Markdown 3.2.2, pymdown-extensions 8.1.1 | `Data/Lib/python38` |

Run a change that touches the libraries, the plugin entry or anything
version-dependent on both. `MDGLANCE_ST_ROOT=/some/dir` or a positional
argument chooses another root; a root keeps the build it was made with, and
`setup.sh` refuses to put another one in it. Nothing is written to
`~/.config/sublime-text`.

## Run (agent path)

One scenario per invocation. Exit code 0 only when every phase finished and
every check passed. Evidence goes to `/tmp/mdglance-st/evidence/<scenario>-<timestamp>/`.

```bash
.claude/skills/run-markdownglance/drive.sh math          # LaTeX math, 4 phases, ~25 s
.claude/skills/run-markdownglance/drive.sh preview       # smallest scenario, 1 phase
.claude/skills/run-markdownglance/drive.sh follow_focus  # two documents, front tabs follow focus
.claude/skills/run-markdownglance/drive.sh goto_anything # Ctrl+P with real keys: browse, Escape, Enter
.claude/skills/run-markdownglance/drive.sh auto_open    # auto_open_preview: both modes, Goto Anything, closed by hand
.claude/skills/run-markdownglance/drive.sh panel_toggle  # Ctrl+Shift+B with no preview open
.claude/skills/run-markdownglance/drive.sh preview_switch # scroll, switch document, switch back
.claude/skills/run-markdownglance/drive.sh panel_navigation # a panel click moves both panes
.claude/skills/run-markdownglance/drive.sh go_to_heading  # Ctrl+R in the preview: open on the section read, browse, Escape, Enter
.claude/skills/run-markdownglance/drive.sh find           # Ctrl+F in the preview: marks, Enter/Shift+Enter, wrap, Escape, Find Next (F3, Cmd+G on macOS), source untouched
.claude/skills/run-markdownglance/drive.sh select         # real clicks: a block becomes editor text, Shift/Ctrl whole blocks, Escape, Ctrl+A/Ctrl+C, source copy untouched (Linux only)
.claude/skills/run-markdownglance/drive.sh select_text    # inside the editor text: drag, Copy, double click, source edit, code, heading, a click halfway down the README (Linux only)
.claude/skills/run-markdownglance/drive.sh zoom_reach     # zoom keys and wheel, real input
.claude/skills/run-markdownglance/drive.sh keyboard_scroll # arrows, pages, Home/End in a focused preview and panel
.claude/skills/run-markdownglance/drive.sh svg_render      # local SVG, badge and WebP, needs network and resvg
.claude/skills/run-markdownglance/drive.sh supsub          # raw <sup> and <sub> as raised and lowered spans
.claude/skills/run-markdownglance/drive.sh highlight       # fenced code in the editor's colours, dark then light scheme, then off
.claude/skills/run-markdownglance/drive.sh cjk_wrap        # Chinese and Japanese wrap at the edge; the same without the breaks, Find, the panel, a short document unchanged
.claude/skills/run-markdownglance/drive.sh tasklist        # task-list boxes in place of bullets, dark, light, zoomed
.claude/skills/run-markdownglance/drive.sh preview_scheme  # `color_scheme`: light preview and panel beside a dark editor, a missing name, editor switch, cleared
.claude/skills/run-markdownglance/drive.sh render_failure  # a broken engine: the card names the stage and the exception, diagnostics carry the traceback
.claude/skills/run-markdownglance/drive.sh stale_libraries # a Markdown left by another Python: the dialog and the card name the fix
.claude/skills/run-markdownglance/drive.sh close_source    # the close key on a source: the other document takes the stage, then the last takes preview and panel away
.claude/skills/run-markdownglance/drive.sh pane_routing    # files opened with the preview or panel focused land beside the source; no empty pane left
.claude/skills/run-markdownglance/drive.sh math --xvfb   # same, on a private X server
.claude/skills/run-markdownglance/drive.sh preview --root /tmp/mdglance-st-4200 --xvfb  # the same scenario on build 4200
```

Output ends with a table like:

```text
math-on          done      generation=5 math-on.png
    [ok] three formulas are images
    ...
RESULT: PASS - /tmp/mdglance-st/evidence/math-20260906-155014
```

Per phase the evidence directory holds `<phase>.json` (what the live session
held: image count, placeholders, asset labels and the colour baked into each
locator, the theme, the body HTML with data URIs redacted) and, unless the
phase opts out, `<phase>.png`, a capture of the whole window. **Look at the
PNG**: the JSON proves what was rendered, the picture proves how it looks.
`console.log` is Sublime Text's stdout, which does not carry plugin prints
on this build. `--keep` leaves the window open for a human to poke at;
`--root DIR` selects another profile.

### Writing a scenario

Copy `.claude/skills/run-markdownglance/scenarios/preview.py`. A scenario
is a `PHASES` list; each phase has an `action(ctx)` run once, a
`done(ctx, snap)` predicate polled every 500 ms until true or the timeout,
and a `check(ctx, snap)` returning `{label: bool}`. `ctx` offers
`open_fixture(name)` (opens the preview too), `set_setting(file, key, value)`
(in memory, triggers the package's own settings watcher), `run(command)`,
`clipboard()`, `snapshot()` and `settled(snap)`. Fixtures live in
`.claude/skills/run-markdownglance/fixtures/`; `checker.png` there is made by
`fixtures/make_checker.py`. `scenarios/math.py` shows a settings change, a
colour-scheme switch and a diagnostics check; `scenarios/follow_focus.py` shows
two documents open at once and a check that reads the window's groups rather
than the snapshot; `scenarios/panel_toggle.py` shows a file opened without a
preview, which means `window.open_file` rather than `ctx.open_fixture` and a
`done` predicate of its own, since `ctx.settled` never holds without a session;
`scenarios/preview_switch.py` reads a view's viewport straight off the Sublime
API, and puts each `check` in the phase that observes the state rather than the
one that changes it; `scenarios/zoom_reach.py` presses real keys and turns
the real wheel, which is the only way to test a keymap context or a mousemap --
both are invisible to `window.run_command`. Real input goes through the probe:
`send("primary+p", 1, typed("toc-gamma"), "enter")` presses keys spelt as in a
keymap, `primary` being Ctrl on Linux and Command on macOS, a number waits;
`wheel(fx, fy)` turns the wheel at fractions of the window with the primary
modifier held; `input_idle()` is a `done` predicate that holds once both have
been delivered. They use `xdotool` on Linux and System Events and CoreGraphics
on macOS, so a scenario that uses them runs on both. A path to a `.py` outside
the skill also works as the scenario argument.

## macOS (CI only)

The workflow **Sublime Text on macOS** (`.github/workflows/sublime-text-macos.yml`,
manual: `gh workflow run sublime-text-macos.yml`) runs the scenarios on a
GitHub macOS runner, builds 4200 and 4215, through
`.claude/skills/run-markdownglance/macos.sh`. Each job's artifact
`evidence-<build>` holds the same JSON per phase plus a capture of the whole
screen, and the job summary has the tables. Sublime Text has no portable mode
on macOS, so the script replaces `~/Library/Application Support/Sublime Text`
and refuses to run unless `CI=true`. The runner's screen is 1024x768, so the
preview pane is narrow: a check must not assume a wide window. The script
starts Sublime Text straight from its shell, not with `open`: macOS grants
Accessibility to the process responsible for a launch, which is then the
runner's shell, and with `open` the app is its own and System Events refuses
the probe's keys.

## Direct invocation

Most changes touch the renderer, which needs no Sublime Text at all. With the
libraries installed for the current Python:

```bash
cd .. && python3 -m unittest discover -s MarkdownGlance/tests -t . -p 'test_*.py'
```

The checkout directory must be named `MarkdownGlance` and the tests run from
its parent; CONTRIBUTING.md lists the library pair per Python version.

## Run (human path)

`/tmp/mdglance-st/sublime_text --multiinstance` opens the portable instance
by hand; open a Markdown file and run **MarkdownGlance: Open Preview to the
Side** from the palette. Without `probe.json` beside `Data` the probe does
nothing.

## Gotchas

- **`xdotool search` ORs its conditions.** `--pid X --name Y` matches any
  Sublime Text window on the desktop; the first run of this driver resized
  and captured someone else's instance. `--all` is required and is in
  `drive.sh`.
- **A plugin that imports the package must run in the package's host.** On
  build 4200 packages default to Python 3.3, where `MarkdownGlance.preview`
  does not exist. The probe directory carries `.python-version` = `3.8` for
  that reason; a scenario file is imported by the probe, so it needs nothing.
  On build 4213 and later the 3.3 host is off and `3.8` selects Python 3.14,
  so the same file is right for both.
- **The 3.14 host also looks in `Data/Lib/python38` and `python33`.** Its own
  `python314` comes first, so a profile from `setup.sh` is unaffected, but a
  library that is only in an older directory is found and imported. That is
  the state `stale_libraries` builds for itself.
- **Evidence JSON says `~` and `$TMPDIR`, not the real paths.** The probe
  replaces the home and temporary directories in everything it writes, because
  verification records are committed to a public repository. A check runs on
  the real paths before that, so a scenario needs nothing. `console.log`, the
  screenshots and `summarise.py`'s output are not redacted.
- **The runner writes `<phase>.json` after a phase's `check` returns.** A
  scenario that keeps evidence of its own with `ctx.write` must not use a
  phase's name for the file, or the snapshot replaces it.
- **A dialog stops the probe.** `sublime.error_message` and
  `message_dialog` are modal; a scenario that expects one replaces the
  function for the run and keeps the text, as `stale_libraries` does.
- **Sublime Text follows symlinked packages.** Both the checkout and the
  probe are symlinks under `Data/Packages`, so an edit is live at the next
  launch with no copy step.
- **Settings are changed in memory.** `ctx.set_setting` calls
  `Settings.set` without `save_settings`, which is enough to fire the
  package's `add_on_change` watcher and re-render; nothing is written to
  `Data/Packages/User` by a scenario.
- **A colour-scheme change alone triggers a render** when the document has
  a Mermaid or math asset; the `light-scheme` phase relies on that and on
  `Breakers.sublime-color-scheme`, which ships with Sublime Text.
- **`import -window` needs the window on top.** `drive.sh` raises it with
  `wmctrl` first. Under Xvfb there is no window manager: `wmctrl` no-ops,
  the window is undecorated and full-size, and the capture is fine.
- **The invalid-formula phase talks to the network, and `math` fails because
  of it.** `codecogs` used to answer 400 for bad LaTeX, which the preview
  shows as `Unavailable`. Seen on 2026-10-10, on both builds: it answers 200
  with a picture for every input, the fixture's `\frac{a` included, so the
  checks that count three images, one `Unavailable` and one privacy caption
  fail with nothing wrong in the package. Offline, every formula shows
  `Unavailable` and the `math-on` checks fail too.
- **`ctx.settled` counts the word "Loading" in the body**, which is how a
  placeholder reads. A document whose own text says "Loading" -- this
  repository's design documents do -- never settles, and every phase waits
  out its timeout. Such a scenario needs a `done` of its own: a new
  generation and nothing in `snap["pending"]`.
- **The preview's privacy caption appears once per render**, on the first
  formula that is not ready. A document whose formulas all render never
  shows it, so `privacy_captions == 1` depends on the fixture's bad formula.
- **The profile remembers its window layout.** `hot_exit` is off, so no files
  come back, but the splits do: a scenario that measures group widths inherits
  the previous run's groups and measures a window nobody would have. Start
  such a scenario by closing every view and setting a one-cell layout.
- **A scenario can drive the mouse**, which is the only way to test something
  a user does with the pointer -- dragging a group divider, say. `xdotool
  mousemove --sync`, `mousedown 1`, a few moves, `mouseup 1`, all of it on a
  worker thread: a synchronous call that makes the window manager talk back to
  the editor can deadlock the editor against its own plugin host. Compute the
  divider from the *live* `window.layout()` and the window geometry, and try a
  few pixels either side -- the hot spot is narrow, and a press that misses
  lands on the minimap, where a drag scrolls the file and looks like nothing
  happened.

- **A click on the preview reaches only the phantom.** Measured on 4215,
  2026-12-15: a press on a phantom runs neither `drag_select` (so
  `on_text_command` never sees it) nor a `button1` mousemap binding, with or
  without a modifier, and a press beside the text is not heard at all. A
  click on a link is delivered on the release, and a drag for the link it
  ends on. The phantom has no `on_navigate`: every link is a `subl:` link to
  `mdglance_link`, whose event carries the modifier keys and the window
  position (ADR 0031). To see a click, wrap `container.handle_link`, as the
  `select` scenario does.
- **A click only lands on a block's glyphs.** The gap between two blocks,
  the space right of a short line and a code block's empty box are not
  heard, and where a block sits depends on the pane's width, which the
  profile remembers from the last run. Aim at the middle of a long paragraph
  and, when nothing is heard, try a little lower and higher, as `select` and
  `select_text` do. Points in the live text come from the view itself:
  `view.layout_to_window(view.text_to_layout(point))` plus the screen offset
  that the first click's event gives.
- **`window_frame()` takes the first wide visible window**, which after
  `close_all` and a new file is not always the editor's. Work from the view's
  own coordinates once a click's event has given the offset.
- **A changed file makes `close_all` ask to save it**, in a modal dialog that
  takes every later click while the screenshot still shows the editor. A
  scenario that edits a fixture marks the view scratch.
- **Build 4200 can show an "Update Available" window** although the profile
  sets `update_check` off (an unregistered copy ignores it). It covers the
  editor and every click lands on it; run the scenario again.

## Troubleshooting

- `no phases.json: the probe never started` — `probe.json` was not beside
  `Data` when Sublime Text loaded, or the probe package is not linked. Run
  `setup.sh` again and check `ls -la /tmp/mdglance-st/Data/Packages`.
- `sublime_text exited before <phase>.done` — the probe hit an exception and
  exited; read `error.json` in the evidence directory.
- `MISSING (never reached)` in the table — an earlier phase timed out and the
  driver moved on; its JSON carries `"timed_out": true` and the snapshot at
  that moment.
- `Gtk-WARNING ... Could not load a pixbuf from icon theme` in `console.log`
  is normal for the portable build and harmless.
- A `(UNREGISTERED)` title is expected; the portable copy has no licence and
  needs none for this.
