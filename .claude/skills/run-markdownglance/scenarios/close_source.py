"""Closing a source with the real close key, now that the close is deferred.

The source's `on_pre_close` used to close the preview and take its group out
on the spot, from inside Sublime's own removal of the tab. On macOS that
crashed Sublime Text on nearly every close of the last Markdown file (see
docs/verification/macos-2026-12-03-close-crash.md), so the work now runs a
tick later, after the view is gone. These phases press the close key on a
source and check that what follows is what it always was:

- two documents share the preview; closing the one on screen puts the other
  on the stage, and the preview keeps its group;
- closing the last one takes the preview and the contents panel away and
  gives the window back its single group.

Whatever the deferred close raises is printed by the plugin host and nowhere
else, so stderr is copied for the run; the first phase raises one exception of
its own to prove the copy sees them.
"""

import io
import sys

import sublime

from mdglance_probe import phase, send

STATE = {}
ONE = {"cols": [0.0, 1.0], "rows": [0.0, 1.0], "cells": [[0, 0, 1, 1]]}
CANARY = "MDGLANCE-CLOSE-SOURCE-CANARY"


class _Tee(io.TextIOBase):
    def __init__(self, stream, copy):
        self.stream = stream
        self.copy = copy

    def write(self, text):
        self.copy.write(text)
        return self.stream.write(text)

    def flush(self):
        self.stream.flush()


def _container():
    from MarkdownGlance.preview.adapter.container import container

    return container


def _close_key():
    """The real key, so the close comes the way a user's does."""
    send("primary+w")


def _view(ctx, name):
    return next(
        (v for v in ctx.window.views() if (v.file_name() or "").endswith("/" + name)),
        None,
    )


def _showing(ctx):
    stage = _container().manager.stage(ctx.window.id())
    session = _container().manager.get(stage.showing) if stage and stage.showing else None
    if session is None:
        return None
    view = next(
        (v for v in ctx.window.views() if v.buffer_id() == session.source_buffer_id), None
    )
    return (view.file_name() or "").rsplit("/", 1)[-1] if view else None


def _errors():
    text = STATE["stderr"].getvalue()
    return [line for line in text.splitlines() if "Traceback" in line or "Error" in line]


def start(ctx):
    STATE["stderr"] = io.StringIO()
    STATE["real_stderr"] = sys.stderr
    sys.stderr = _Tee(sys.stderr, STATE["stderr"])

    def canary():
        raise RuntimeError(CANARY)

    sublime.set_timeout(canary, 0)
    ctx.run("close_all")
    # A folder keeps the window open once its last file is closed, which
    # `close_windows_when_empty` (on by default on macOS) would not.
    ctx.window.set_project_data({"folders": [{"path": ctx.fixtures}]})
    ctx.window.set_layout(ONE)
    ctx.set_setting("MarkdownGlance.sublime-settings", "enable_toc", False)
    ctx.open_fixture("toc-alpha.md")


def second(ctx):
    STATE["canary_seen"] = CANARY in STATE["stderr"].getvalue()
    STATE["stderr"].seek(0)
    STATE["stderr"].truncate()
    ctx.window.focus_group(0)
    ctx.open_fixture("toc-beta.md")


def panel(ctx):
    ctx.run("mdglance_toggle_outline")


def close_beta(ctx):
    ctx.window.focus_view(_view(ctx, "toc-beta.md"))
    _close_key()


def close_alpha(ctx):
    ctx.window.focus_view(_view(ctx, "toc-alpha.md"))
    _close_key()


def _two_open(ctx, snap):
    return ctx.settled(snap) and _showing(ctx) == "toc-beta.md"


def _panel_open(ctx, snap):
    return _container().panel.stage(ctx.window.id()) is not None and ctx.window.num_groups() == 3


def _beta_gone(ctx, snap):
    return _view(ctx, "toc-beta.md") is None and _showing(ctx) == "toc-alpha.md"


def _all_gone(ctx, snap):
    return (
        _view(ctx, "toc-alpha.md") is None
        and _container().manager.stage(ctx.window.id()) is None
        and _container().panel.stage(ctx.window.id()) is None
    )


def check_beta(ctx, snap):
    return {
        "alpha on the stage": _showing(ctx) == "toc-alpha.md",
        "preview and panel keep their groups": ctx.window.num_groups() == 3,
        "nothing raised": not _errors(),
    }


def check_all(ctx, snap):
    errors = _errors()
    sys.stderr = STATE["real_stderr"]
    ctx.write("close-source-stderr.json", {"errors": errors, "canary_seen": STATE.get("canary_seen")})
    return {
        "the stderr copy saw the canary": bool(STATE.get("canary_seen")),
        "one group again": ctx.window.num_groups() == 1,
        "no surface left": not _container().backend.live_handles(ctx.window),
        "nothing raised": not errors,
    }


PHASES = [
    phase("alpha", action=start, done=lambda ctx, snap: ctx.settled(snap), screenshot=False),
    phase("beta", action=second, done=_two_open, screenshot=False),
    phase("panel", action=panel, done=_panel_open, check=lambda ctx, snap: {
        "three groups": ctx.window.num_groups() == 3}),
    phase("close-beta", action=close_beta, done=_beta_gone, check=check_beta, timeout=15),
    phase("close-alpha", action=close_alpha, done=_all_gone, check=check_all, timeout=15),
]
