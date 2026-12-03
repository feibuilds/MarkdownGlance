"""`auto_open_preview` (#16, ADR 0026) in the real app, with real keys.

The preview opens by itself for a Markdown file brought to the front, once per
file. The hard parts are the ones only Sublime Text can show: the event order
of a file opened from disk (activated while still loading, then loaded), Goto
Anything's transient view (no preview until Enter, and the overlay must not be
interrupted), and where the focus ends up.

Phases, side by side first:
  open      toc-alpha.md opened from disk: a side-by-side preview of it, a
            second group, the focus still in alpha.
  closed    the preview closed by hand; alpha focused again stays without one.
  browse    toc-gamma highlighted in Goto Anything: transient, no preview yet.
  enter     Enter: gamma kept, a preview of it, the focus in gamma.
Then full screen, with no preview open:
  full      toc-beta.md opened: a full-screen preview in beta's group, one
            group in the window, the preview focused.
  next      toc-long.md opened as well: the same preview shows long and comes
            to the front again.
  revisit   beta's tab clicked: beta stays in front, the preview follows it.
"""

import os
import time

from mdglance_probe import phase, send, typed

SETTINGS = "MarkdownGlance.sublime-settings"
STATE = {}


def _container():
    from MarkdownGlance.preview.adapter.container import container

    return container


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
    return _container().manager.stage(ctx.window.id())


def _shows(ctx, name):
    """The stage shows this fixture, rendered."""
    stage, view = _stage(ctx), _view(ctx, name)
    session = _container().manager.get(stage.showing) if stage and stage.showing else None
    return (
        view is not None
        and session is not None
        and session.source_buffer_id == view.buffer_id()
        and session.last_document is not None
    )


def _mode(ctx):
    stage = _stage(ctx)
    return stage.mode.value if stage is not None else None


def _active_is(ctx, view):
    active = ctx.window.active_view()
    return view is not None and active is not None and active.id() == view.id()


def _surface(ctx):
    import sublime

    stage = _stage(ctx)
    return sublime.View(stage.surface.id) if stage and stage.surface else None


def _groups(ctx):
    return len(ctx.window.layout()["cells"])


def _quiet(seconds):
    """A `done` that holds once nothing has happened for a while: for the
    phases whose point is that no preview appears."""

    def done(ctx, snap):
        return time.time() - STATE["acted"] >= seconds

    return done


def _acted():
    STATE["acted"] = time.time()


def _open(ctx, name):
    # Not `open_fixture`, which opens the preview by command.
    ctx.view = ctx.window.open_file(os.path.join(ctx.fixtures, name))
    _acted()


# -- side by side -----------------------------------------------------------


def start(ctx):
    ctx.run("close_all")
    ctx.window.set_layout(
        {"cols": [0.0, 1.0], "rows": [0.0, 1.0], "cells": [[0, 0, 1, 1]]}
    )
    ctx.window.set_project_data({"folders": [{"path": ctx.fixtures}]})
    ctx.set_setting(SETTINGS, "auto_open_preview", "side_by_side")
    _open(ctx, "toc-alpha.md")


def alpha_previewed(ctx, snap):
    return _shows(ctx, "toc-alpha.md")


def check_open(ctx, snap):
    alpha = _view(ctx, "toc-alpha.md")
    return {
        "side by side": _mode(ctx) == "side_by_side",
        "two groups": _groups(ctx) == 2,
        "focus stays in alpha": _active_is(ctx, alpha),
    }


def close_preview(ctx):
    _surface(ctx).close()
    _acted()


def preview_gone(ctx, snap):
    return _stage(ctx) is None and _groups(ctx) == 1


def refocus(ctx):
    # A click on the tab: the same activation Sublime sends.
    ctx.window.focus_view(_view(ctx, "toc-alpha.md"))
    _acted()


def check_closed(ctx, snap):
    return {
        "no preview": _stage(ctx) is None,
        "one group": _groups(ctx) == 1,
    }


def browse(ctx):
    send("primary+p", 1, typed("toc-gamma"))
    _acted()


def gamma_shown_a_while(ctx, snap):
    gamma = _view(ctx, "toc-gamma.md")
    if gamma is None or not _active_is(ctx, gamma):
        _acted()
        return False
    return time.time() - STATE["acted"] >= 3


def check_browse(ctx, snap):
    gamma = _view(ctx, "toc-gamma.md")
    return {
        "gamma transient": gamma is not None and gamma.sheet().is_transient(),
        "no preview while browsing": _stage(ctx) is None,
    }


def enter(ctx):
    send("enter")
    _acted()


def gamma_previewed(ctx, snap):
    return _shows(ctx, "toc-gamma.md")


def check_enter(ctx, snap):
    gamma = _view(ctx, "toc-gamma.md")
    return {
        "gamma kept": gamma is not None and not gamma.sheet().is_transient(),
        "side by side": _mode(ctx) == "side_by_side",
        "focus in gamma": _active_is(ctx, gamma),
    }


# -- full screen ------------------------------------------------------------


def full_screen(ctx):
    _surface(ctx).close()
    ctx.set_setting(SETTINGS, "auto_open_preview", "full_screen")
    STATE["beta_pending"] = True


def beta_previewed(ctx, snap):
    # The close lands a tick later; open beta only once it has.
    if STATE.get("beta_pending"):
        if _stage(ctx) is not None or _groups(ctx) != 1:
            return False
        STATE["beta_pending"] = False
        ctx.window.focus_group(0)
        _open(ctx, "toc-beta.md")
        return False
    return _shows(ctx, "toc-beta.md")


def check_full(ctx, snap):
    beta = _view(ctx, "toc-beta.md")
    surface = _surface(ctx)
    return {
        "full screen": _mode(ctx) == "full_screen",
        "one group": _groups(ctx) == 1,
        "in beta's group": surface is not None
        and ctx.window.get_view_index(surface)[0] == ctx.window.get_view_index(beta)[0],
        "preview focused": _active_is(ctx, surface),
    }


def open_long(ctx):
    STATE["surface"] = _surface(ctx).id()
    ctx.window.focus_view(_view(ctx, "toc-beta.md"))
    _open(ctx, "toc-long.md")


def long_previewed(ctx, snap):
    return _shows(ctx, "toc-long.md") and _active_is(ctx, _surface(ctx))


def check_next(ctx, snap):
    surface = _surface(ctx)
    return {
        "same preview": surface is not None and surface.id() == STATE["surface"],
        "full screen": _mode(ctx) == "full_screen",
        "one group": _groups(ctx) == 1,
        "preview focused": _active_is(ctx, surface),
    }


def revisit(ctx):
    ctx.window.focus_view(_view(ctx, "toc-beta.md"))
    _acted()


def beta_followed(ctx, snap):
    return _shows(ctx, "toc-beta.md") and time.time() - STATE["acted"] >= 2


def check_revisit(ctx, snap):
    beta = _view(ctx, "toc-beta.md")
    checks = {
        "beta stays in front": _active_is(ctx, beta),
        "full screen": _mode(ctx) == "full_screen",
    }
    ctx.set_setting(SETTINGS, "auto_open_preview", "off")
    return checks


PHASES = [
    phase("open", action=start, done=alpha_previewed, check=check_open, timeout=20),
    phase("close", action=close_preview, done=preview_gone, screenshot=False),
    phase("closed", action=refocus, done=_quiet(3), check=check_closed),
    phase("browse", action=browse, done=gamma_shown_a_while, check=check_browse, timeout=20),
    phase("enter", action=enter, done=gamma_previewed, check=check_enter, timeout=20),
    phase("full", action=full_screen, done=beta_previewed, check=check_full, timeout=20),
    phase("next", action=open_long, done=long_previewed, check=check_next, timeout=20),
    phase("revisit", action=revisit, done=beta_followed, check=check_revisit, timeout=15),
]
