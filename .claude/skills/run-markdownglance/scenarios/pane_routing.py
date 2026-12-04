"""Where does a file the user opens land while the preview or panel has the focus?

Sublime Text opens a file in the *active group*. A click in the contents panel
or the preview makes that group active, so the next file opened from the
sidebar, Goto Anything or Ctrl+N goes into the panel's or the preview's pane
instead of beside the source. Reported 2026-12-04: "it sometimes opens new
files in the table-of-contents pane".

Each phase puts the focus where a reader would leave it, opens a file that is
not Markdown in one way a reader would, and checks that it landed in the
source's group (0). The last phase closes everything and checks that no empty
pane is left behind -- the blank right-hand column of the same report.

A sidebar single click is not here: it opens a semi-transient view, which no
`open_file` flag reproduces, and clicking a sidebar row needs coordinates
that differ by platform. It was checked once with a real pointer; see
ADR 0029.
"""

import os
import tempfile

import sublime

from mdglance_probe import _call, _in_background, input_idle, phase, send, typed, window_frame

STATE = {}
FILES = {
    "opened.py": "print('opened from the sidebar')\n",
    "notes.txt": "found with Goto Anything\n",
    "browsed.css": "/* shown by Goto Anything, then Escape */\n",
    "from_preview.json": '{"opened": "while the preview had the focus"}\n',
}


def _role(view):
    from MarkdownGlance.preview.presentation.phantom_view import ROLE_KEY

    return view.settings().get(ROLE_KEY)


def _by_role(ctx, role):
    return next((v for v in ctx.window.views() if _role(v) == role), None)


def _group_of(ctx, view):
    return ctx.window.get_view_index(view)[0] if view is not None else None


def _named(ctx, name):
    return next(
        (
            view
            for view in ctx.window.views(include_transient=True)
            if os.path.basename(view.file_name() or "") == name
        ),
        None,
    )


def _layout_note(ctx, label):
    groups = []
    for group in range(ctx.window.num_groups()):
        groups.append(
            [
                view.name() or os.path.basename(view.file_name() or "") or "untitled"
                for view in ctx.window.views_in_group(group)
            ]
        )
    ctx.note("{}: cols={} groups={} active_group={}".format(
        label,
        [round(c, 3) for c in ctx.window.layout()["cols"]],
        groups,
        ctx.window.active_group(),
    ))
    return groups


def click(fx, fy):
    """A real left click at fractions of the window, off the UI thread."""

    def work():
        x, y, width, height = window_frame()
        point = (str(int(x + width * fx)), str(int(y + height * fy)))
        _call(["xdotool", "mousemove", "--sync", point[0], point[1]])
        _call(["xdotool", "click", "1"])

    _in_background(work)


def _lands_in_source_group(ctx, view, label):
    group = _group_of(ctx, view)
    _layout_note(ctx, label)
    return {
        "{} opened".format(label): view is not None,
        "{} landed beside the source (group 0, got {})".format(label, group): group == 0,
    }


# -- phases -------------------------------------------------------------------


def start(ctx):
    ctx.run("close_all")
    ctx.window.set_layout(
        {"cols": [0.0, 1.0], "rows": [0.0, 1.0], "cells": [[0, 0, 1, 1]]}
    )
    folder = tempfile.mkdtemp(prefix="mdglance-routing-")
    for name, text in FILES.items():
        with open(os.path.join(folder, name), "w", encoding="utf-8") as handle:
            handle.write(text)
    STATE["folder"] = folder
    ctx.window.set_project_data({"folders": [{"path": folder}]})
    # Hidden, so a fraction of the window is a fraction of the groups.
    ctx.window.set_sidebar_visible(False)
    ctx.set_setting("MarkdownGlance.sublime-settings", "enable_toc", True)
    ctx.set_setting("MarkdownGlance.sublime-settings", "toc_minimum_length", 1)
    ctx.set_setting("MarkdownGlance.sublime-settings", "toc_minimum_headings", 1)
    ctx.open_fixture("toc-long.md")


def ready(ctx, snap):
    return (
        snap.get("generation") is not None
        and _by_role(ctx, "panel") is not None
        and ctx.window.num_groups() == 3
    )


def check_ready(ctx, snap):
    STATE["source"] = ctx.view
    _layout_note(ctx, "ready")
    active = ctx.window.active_view()
    ctx.note("after opening, the active view's role is {!r}".format(
        _role(active) if active is not None else None))
    return {
        "a panel that opened by itself left the focus alone": (
            active is not None and _role(active) != "panel"
        ),
        "source in group 0": _group_of(ctx, ctx.view) == 0,
        "preview in group 1": _group_of(ctx, _by_role(ctx, "preview")) == 1,
        "panel in group 2": _group_of(ctx, _by_role(ctx, "panel")) == 2,
    }


def click_panel(ctx):
    """Click a heading in the panel, the way a reader navigates."""
    ctx.window.focus_view(STATE["source"])
    c0, _, c1, _ = ctx.window.layout()["cells"][2]
    cols = ctx.window.layout()["cols"]
    click((cols[c0] + cols[c1]) / 2, 0.2)


def clicked(ctx, snap):
    return input_idle()


def check_click(ctx, snap):
    active = ctx.window.active_view()
    _layout_note(ctx, "after click")
    STATE["click_focus"] = _role(active) if active is not None else None
    ctx.note("after a real click the active view's role is {!r}".format(STATE["click_focus"]))
    # Measured on 4215: a click on a heading navigates without taking the
    # focus, so it is not how a file ends up in the panel's pane.
    return {
        "a click on a heading leaves the focus on the source": (
            ctx.window.active_view() == STATE["source"]
        ),
    }


def open_from_panel(ctx):
    ctx.window.focus_view(_by_role(ctx, "panel"))
    STATE["opened"] = ctx.window.open_file(os.path.join(STATE["folder"], "opened.py"))


def opened(ctx, snap):
    return not STATE["opened"].is_loading()


def check_opened(ctx, snap):
    return _lands_in_source_group(ctx, STATE["opened"], "open_file from the panel")



def browse_from_panel(ctx):
    """Goto Anything shows the highlighted file in a transient view while the
    user types; Escape closes it. Moving that view must not break either."""
    ctx.window.focus_view(_by_role(ctx, "panel"))
    STATE["browse_before"] = len(ctx.window.views())
    send(0.5, "primary+p", 1, typed("browsed"), 1.5, "escape", 1)


def browsed(ctx, snap):
    return input_idle()


def check_browsed(ctx, snap):
    groups = _layout_note(ctx, "after browsing and Escape")
    panel = _by_role(ctx, "panel")
    return {
        "Escape left no browsed file open": _named(ctx, "browsed.css") is None,
        "still three groups": len(groups) == 3,
        "the panel is still in front of its group": (
            ctx.window.active_view_in_group(_group_of(ctx, panel)) == panel
        ),
    }


def goto_from_panel(ctx):
    ctx.window.focus_view(_by_role(ctx, "panel"))
    send(0.5, "primary+p", 1, typed("notes"), 1, "enter", 1)


def goto_done(ctx, snap):
    view = _named(ctx, "notes.txt")
    return input_idle() and view is not None and not view.is_loading()


def check_goto(ctx, snap):
    return _lands_in_source_group(ctx, _named(ctx, "notes.txt"), "Goto Anything from the panel")


def new_from_panel(ctx):
    ctx.window.focus_view(_by_role(ctx, "panel"))
    STATE["before"] = {view.id() for view in ctx.window.views()}
    send(0.5, "primary+n", 1)


def _new_view(ctx):
    return next(
        (view for view in ctx.window.views() if view.id() not in STATE["before"]),
        None,
    )


def new_done(ctx, snap):
    return input_idle() and _new_view(ctx) is not None


def check_new(ctx, snap):
    view = _new_view(ctx)
    STATE["untitled"] = view
    return _lands_in_source_group(ctx, view, "Ctrl+N from the panel")


def open_from_preview(ctx):
    ctx.window.focus_view(_by_role(ctx, "preview"))
    STATE["json"] = ctx.window.open_file(
        os.path.join(STATE["folder"], "from_preview.json")
    )


def json_loaded(ctx, snap):
    return not STATE["json"].is_loading()


def check_from_preview(ctx, snap):
    return _lands_in_source_group(ctx, STATE["json"], "open_file from the preview")


def switch_around(ctx):
    """Switch between the files the way a reader does, ending on the source."""
    for view in (STATE["opened"], STATE["source"], STATE["json"], STATE["source"]):
        ctx.window.focus_view(view)


def switched(ctx, snap):
    return ctx.window.active_view() == STATE["source"]


def check_switched(ctx, snap):
    groups = _layout_note(ctx, "after switching")
    panel = _by_role(ctx, "panel")
    panel_group = _group_of(ctx, panel)
    front = ctx.window.active_view_in_group(panel_group) if panel_group is not None else None
    return {
        "the panel is still the front tab of its group": front == panel,
        "the panel's group holds only the panel": (
            panel_group is not None and len(groups[panel_group]) == 1
        ),
    }


def close_everything(ctx):
    """Close the Markdown source, then every other file, as a reader would."""
    STATE["source"].close()

    def rest():
        for view in list(ctx.window.views()):
            view.set_scratch(True)
            view.close()

    sublime.set_timeout(rest, 1500)


def all_closed(ctx, snap):
    return not ctx.window.views() and input_idle()


def check_closed(ctx, snap):
    groups = _layout_note(ctx, "after closing everything")
    return {
        "the window is back to one group (got {})".format(len(groups)): len(groups) == 1,
    }


PHASES = [
    phase("open", action=start, done=ready, check=check_ready, timeout=30),
    phase("click-panel", action=click_panel, done=clicked, check=check_click, timeout=15),
    phase("open-file-from-panel", action=open_from_panel, done=opened, check=check_opened, timeout=15),
    phase("browse-from-panel", action=browse_from_panel, done=browsed, check=check_browsed, timeout=20),
    phase("goto-from-panel", action=goto_from_panel, done=goto_done, check=check_goto, timeout=20),
    phase("new-file-from-panel", action=new_from_panel, done=new_done, check=check_new, timeout=15),
    phase("open-file-from-preview", action=open_from_preview, done=json_loaded, check=check_from_preview, timeout=15),
    phase("switch-around", action=switch_around, done=switched, check=check_switched, timeout=10),
    phase("close-everything", action=close_everything, done=all_closed, check=check_closed, timeout=15),
]
