"""Find in preview: `primary+f` in the preview searches the rendered text.

The preview is an empty buffer under one phantom, so Sublime Text's own Find
panel finds nothing in it. With the preview focused, `primary+f` opens an
input panel instead; matches are marked as you type, Enter and Shift+Enter
step through them and scroll the preview, and Escape takes the marks away and
leaves the preview where it is.

Phases: open headings.md and focus the preview; type a query that is in every
section but one; step forward with Enter, back with Shift+Enter and round the
start; Escape; reopen, which fills in the last query; Find Next (F3, Cmd+G on macOS) with no panel open,
which opens one; then `primary+f` in the source, which stays Sublime Text's.
"""

import re

from mdglance_probe import _is_mac, input_idle, phase, send, typed

FIXTURE = "headings.md"
QUERY = "paragraph 3 of"
# Every section but Appendix has three paragraphs.
EXPECTED = 14
STATE = {}


def _stage(ctx):
    from MarkdownGlance.preview.adapter.container import container

    return container.manager.stage(ctx.window.id())


def _preview_view(ctx):
    stage = _stage(ctx)
    if stage is None or stage.surface is None:
        return None
    return next(
        (view for view in ctx.window.views() if view.id() == stage.surface.id), None
    )


def _painted(ctx):
    from MarkdownGlance.preview.adapter.container import container

    stage = _stage(ctx)
    return container.backend._html.get(stage.surface.id, "") if stage else ""


def _marks(ctx):
    html = _painted(ctx)
    return (
        len(re.findall(r'class="mg-find[" ]', html)),
        html.count('class="mg-find mg-find-current"'),
    )


def _current(ctx):
    find = _stage(ctx).find
    return find.current if find is not None else None


def _top(ctx):
    view = _preview_view(ctx)
    return view.viewport_position()[1] if view is not None else 0.0


def _current_on_screen(ctx):
    """The current match's estimated position is inside the viewport."""
    from MarkdownGlance.preview.adapter.container import container

    stage = _stage(ctx)
    find = stage.find
    if find is None or not find.matches:
        return False
    ratio = find.matches.ratios[find.current]
    top, bottom = container.backend.viewport_ratios(stage.surface)
    ctx.note("match {} at {:.3f}, viewport {:.3f}-{:.3f}".format(
        find.current, ratio, top, bottom))
    return top <= ratio <= bottom


def _panel_open():
    from MarkdownGlance.preview.adapter.commands import _find_panel_text

    return _find_panel_text() is not None


def _idle(ctx, snap):
    return input_idle()


def start(ctx):
    ctx.run("close_all")
    ctx.window.set_layout(
        {"cols": [0.0, 1.0], "rows": [0.0, 1.0], "cells": [[0, 0, 1, 1]]}
    )
    ctx.open_fixture(FIXTURE)


def rendered(ctx, snap):
    session = ctx.session()
    return ctx.settled(snap) and session is not None and session.last_document


def focus_preview(ctx):
    ctx.window.focus_view(_preview_view(ctx))


def preview_focused(ctx, snap):
    view = _preview_view(ctx)
    return view is not None and ctx.window.active_view().id() == view.id()


def type_query(ctx):
    STATE["top"] = _top(ctx)
    send("primary+f", 0.8, typed(QUERY), 1.2)


def check_typed(ctx, snap):
    find = _stage(ctx).find
    marks, current = _marks(ctx)
    ctx.note("typed: {} marks, current {}".format(marks, _current(ctx)))
    return {
        "the panel is open": _panel_open(),
        "the query reached the preview": find is not None and find.query == QUERY,
        "every match is marked": marks == EXPECTED,
        "one match is the current one": current == 1,
        "the first is current at the top": _current(ctx) == 0,
    }


def step_forward(ctx):
    send("enter", 0.4, "enter", 0.4, "enter", 0.4, "enter", 0.4, "enter", 1.2)


def check_forward(ctx, snap):
    ctx.note("forward: preview {} -> {}".format(STATE["top"], _top(ctx)))
    STATE["top_forward"] = _top(ctx)
    return {
        "Enter stepped five times": _current(ctx) == 5,
        "the panel stayed open": _panel_open(),
        "the preview scrolled down": _top(ctx) > STATE["top"] + 50,
        "the current match is on screen": _current_on_screen(ctx),
        "still one current mark": _marks(ctx)[1] == 1,
    }


def step_back(ctx):
    send("shift+enter", 1.0)


def check_back(ctx, snap):
    return {"Shift+Enter stepped back": _current(ctx) == 4}


def wrap_back(ctx):
    send("shift+enter", 0.3, "shift+enter", 0.3, "shift+enter", 0.3,
         "shift+enter", 0.3, "shift+enter", 1.2)


def check_wrap(ctx, snap):
    STATE["top_wrapped"] = _top(ctx)
    return {
        "back past the first wraps to the last": _current(ctx) == EXPECTED - 1,
        "the preview went to the end": _top(ctx) > STATE["top_forward"],
        "the current match is on screen": _current_on_screen(ctx),
    }


def escape(ctx):
    send("escape", 1.0)


def check_escape(ctx, snap):
    view = _preview_view(ctx)
    return {
        "the panel closed": not _panel_open(),
        "the marks are gone": _marks(ctx) == (0, 0),
        "no find is left open": _stage(ctx).find is None,
        # Not to the pixel: the panel going makes the viewport taller, and at
        # the end of the document that moves its top up.
        "the preview stayed near the end": _top(ctx) > STATE["top_forward"],
        "the focus is back on the preview": ctx.window.active_view().id() == view.id(),
    }


def reopen(ctx):
    send("primary+f", 1.2)


def check_reopen(ctx, snap):
    from MarkdownGlance.preview.adapter.commands import _find_panel_text

    ctx.note("reopened on match {}".format(_current(ctx)))
    return {
        "the last query is filled in": _find_panel_text() == QUERY,
        "and found again at once": _marks(ctx)[0] == EXPECTED,
        "starting from the viewport, not the top": (_current(ctx) or 0) > 5,
    }


def f3_opens(ctx):
    # Find Next: Cmd+G on macOS, which binds no F3.
    send("escape", 0.8, "primary+g" if _is_mac() else "f3", 1.2)


def check_f3(ctx, snap):
    return {
        "Find Next with no panel opens one": _panel_open(),
        "with the matches marked": _marks(ctx)[0] == EXPECTED,
    }


def in_source(ctx):
    send("escape", 0.8)
    ctx.window.focus_view(ctx.view)
    send("primary+f", 1.0)


def check_source(ctx, snap):
    return {
        "the source's key is still Sublime's Find": not _panel_open()
        and _stage(ctx).find is None,
        "the focus is in the find panel": ctx.window.active_panel() == "find",
    }


def finish(ctx):
    send("escape", 0.5)


PHASES = [
    phase("open", action=start, done=rendered, screenshot=False, timeout=30),
    phase("focus", action=focus_preview, done=preview_focused, screenshot=False),
    phase("typed", action=type_query, done=_idle, check=check_typed, timeout=20),
    phase("forward", action=step_forward, done=_idle, check=check_forward, timeout=20),
    phase("back", action=step_back, done=_idle, check=check_back, screenshot=False,
          timeout=15),
    phase("wrap", action=wrap_back, done=_idle, check=check_wrap, timeout=20),
    phase("escape", action=escape, done=_idle, check=check_escape, timeout=15),
    phase("reopen", action=reopen, done=_idle, check=check_reopen, timeout=15),
    phase("f3", action=f3_opens, done=_idle, check=check_f3, screenshot=False,
          timeout=15),
    phase("source", action=in_source, done=_idle, check=check_source, timeout=15),
    phase("finish", action=finish, done=_idle, screenshot=False, timeout=10),
]
