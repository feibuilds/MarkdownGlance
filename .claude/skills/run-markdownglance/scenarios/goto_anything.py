"""The preview follows the file Goto Anything is showing, with real keys.

While you type in Goto Anything, Sublime shows the highlighted file in a
transient view, which `Window.views()` leaves out unless asked. The preview
used to follow the focus there and then fail to find the view, painting
"RuntimeError: source view is gone"; Enter keeps that same view, so the card
stayed after the file was opened for good.

Phases: open toc-alpha.md with its preview and go back to the source; type
toc-gamma into Goto Anything and see the preview show it; press Escape and see
alpha come back; type it again and press Enter and see gamma stay, recorded by
its path (ADR 0018).
"""

import os
import subprocess
import threading

from mdglance_probe import phase

RECORD_KEY = "mdglance.window"
ALPHA = "toc-alpha.md"
GAMMA = "toc-gamma.md"


def _keys(*steps):
    """Send xdotool steps off the UI thread, so Sublime can draw meanwhile."""

    def run():
        for step in steps:
            subprocess.call(["xdotool"] + list(step))

    threading.Thread(target=run, daemon=True).start()


def _goto(*then):
    _keys(
        ["key", "--clearmodifiers", "ctrl+p"],
        ["sleep", "1"],
        ["type", "--delay", "120", GAMMA[:-3]],
        *then
    )


def _view(ctx, name):
    """The window's view of a fixture, transient or not."""
    return next(
        (
            view
            for view in ctx.window.views(include_transient=True)
            if (view.file_name() or "").endswith(os.sep + name)
        ),
        None,
    )


def _stage(ctx):
    """The session and the document on the window's preview stage."""
    from MarkdownGlance.preview.adapter.container import container

    manager = container.manager
    stage = manager.stage(ctx.window.id())
    session = manager.get(stage.showing) if stage and stage.showing else None
    document = session.last_document if session is not None else None
    return session, document


def _on_stage(ctx, name):
    view = _view(ctx, name)
    session, document = _stage(ctx)
    return (
        view is not None
        and session is not None
        and session.source_buffer_id == view.buffer_id()
        and document is not None
    )


def _facts(ctx, name, transient):
    view = _view(ctx, name)
    _, document = _stage(ctx)
    return {
        "preview shows " + name: _on_stage(ctx, name),
        ("transient" if transient else "not transient"): view is not None
        and view.sheet().is_transient() == transient,
        "no error card": document is not None
        and "mdglance-error" not in document.body_html,
    }


def start(ctx):
    ctx.run("close_all")
    ctx.window.set_project_data({"folders": [{"path": ctx.fixtures}]})
    ctx.open_fixture(ALPHA)


def rendered(ctx, snap):
    return ctx.settled(snap)


def focus_source(ctx):
    # Opening the preview focused it; from there Goto Anything would show the
    # file in the preview's own group, on top of it.
    ctx.window.focus_view(ctx.view)


def source_focused(ctx, snap):
    return ctx.window.active_view() == ctx.view


def browse(ctx):
    _goto()


def gamma_on_stage(ctx, snap):
    return _on_stage(ctx, GAMMA)


def check_browse(ctx, snap):
    facts = _facts(ctx, GAMMA, transient=True)
    _, document = _stage(ctx)
    facts["gamma rendered"] = document is not None and "Gamma" in document.body_html
    return facts


def escape(ctx):
    _keys(["key", "Escape"])


def alpha_back(ctx, snap):
    return _on_stage(ctx, ALPHA)


def check_escape(ctx, snap):
    facts = _facts(ctx, ALPHA, transient=False)
    facts["gamma closed"] = _view(ctx, GAMMA) is None
    return facts


def open_for_good(ctx):
    _goto(["sleep", "2"], ["key", "Return"])


def gamma_kept(ctx, snap):
    view = _view(ctx, GAMMA)
    return _on_stage(ctx, GAMMA) and not view.sheet().is_transient()


def check_kept(ctx, snap):
    facts = _facts(ctx, GAMMA, transient=False)
    record = ctx.window.settings().get(RECORD_KEY) or {}
    facts["recorded by its path"] = (record.get("document") or "").endswith(
        os.sep + GAMMA
    )
    return facts


PHASES = [
    phase("alpha", action=start, done=rendered, screenshot=False),
    phase("source", action=focus_source, done=source_focused, screenshot=False),
    phase("browse", action=browse, done=gamma_on_stage, check=check_browse, timeout=20),
    phase("escape", action=escape, done=alpha_back, check=check_escape, timeout=15),
    phase("enter", action=open_for_good, done=gamma_kept, check=check_kept, timeout=25),
]
