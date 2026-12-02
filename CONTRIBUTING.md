# Contributing to MarkdownGlance

Issues and pull requests are welcome.

## Running the tests

The parser is the Package Control `Markdown` library, so the tests need it and
`pymdown-extensions` installed. Package Control serves a different release to
each plugin host; install the pair for the Python you are running:

```bash
python -m pip install "Markdown==3.2.2" "pymdown-extensions==8.1.1"  # Python 3.8, build 4200
python -m pip install "Markdown==3.11" "pymdown-extensions==12.1"    # Python 3.14, build 4213 and later
```

The package imports itself as `MarkdownGlance.preview`, so the checkout
directory must be named `MarkdownGlance` and the tests run from its parent:

```bash
python -m unittest discover -s MarkdownGlance/tests -t . -p 'test_*.py'
```

CI runs the same suite on Linux, macOS and Windows against Python 3.14 — the
runtime of Sublime Text 4213 and later — and Python 3.8, the runtime of build
4200, each with the library pair its host receives. Code that has to run
inside Sublime Text must stay valid on 3.8.

## Trying a change in Sublime Text

Clone or symlink the checkout into the directory that **Preferences → Browse
Packages…** opens, under the name `MarkdownGlance`:

```bash
git clone https://github.com/feibuilds/MarkdownGlance.git MarkdownGlance
```

Run **Package Control: Satisfy Libraries** from the Command Palette, then
restart Sublime Text. After that it reloads the plugin on save. Before a
release, walk the
[manual test plan](docs/manual-test-plan.md).

On Linux, `.claude/skills/run-markdownglance/` drives a portable Sublime Text
unattended, build 4215 by default and 4200 on request: `setup.sh` builds a
throwaway profile linked to the checkout, `drive.sh <scenario>` runs a
scripted check against the live preview and leaves JSON snapshots and
screenshots behind. Its `SKILL.md` has the details.

## Pull requests

- A behavioural change should come with a test.
- A decision that constrains the design belongs in a new ADR under
  [`docs/adr`](docs/adr); follow the numbering and shape of the existing ones.
- Keep the commit subject in the imperative mood and under about 72 characters.
- Note anything user-visible in [`CHANGELOG.md`](CHANGELOG.md) under
  *Unreleased*.
- If an AI tool helped, say so in the pull request description. Credit it in
  the commit with an `Assisted-by:` trailer, not `Co-authored-by:`, which is
  for people. The repository's [`.claude/settings.json`](.claude/settings.json)
  already stops Claude Code from adding its own `Co-authored-by:` line.

## Scope

MarkdownGlance renders Markdown with the Sublime API alone: no browser, no
WebView, and no runtime dependency outside the standard library and the two
Package Control libraries it declares. It starts a process in three places, all
of them narrow: `Open in Browser`, which is an export off the preview path;
the SVG renderer, which converts an image the preview cannot decode into
one it can and is described in
[ADR 0019](docs/adr/0019-svg-is-drawn-by-a-local-renderer.md); and the local
Mermaid renderer, opt-in, described in
[ADR 0023](docs/adr/0023-mermaid-can-be-drawn-locally.md). A change that
needs more than this is unlikely to be accepted — open an issue first and let
us talk it through.
