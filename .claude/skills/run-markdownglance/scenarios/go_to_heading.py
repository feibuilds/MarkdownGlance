"""Go to Heading: the preview's headings in a quick panel, with real keys.

Sublime Text has no surface that floats over a view and stays, so the floating
table of contents is a quick panel the reader calls up with `primary+r` in the
preview (ADR 0027). It opens on the section being read, a highlight scrolls
the preview and only the preview, Escape puts the preview back, and Enter goes
there in both panes.

Phases: open headings.md with its preview and focus the preview; open the
panel and read what it lists; move through it and see the preview follow;
Escape; filter to a deep heading and press Enter; reopen and see it open on
that heading; page further down and reopen; go to the last heading, which
cannot reach the reading line, and reopen; then `primary+r` in the source,
which stays Sublime Text's own Goto Symbol.

`Window.show_quick_panel` is wrapped for the run to record what the package
asks for: there is no API that says what an open quick panel holds.
"""

import re

import sublime

from mdglance_probe import input_idle, phase, send, typed

FIXTURE = "headings.md"
STATE = {"calls": []}


def _record_quick_panels():
    original = sublime.Window.show_quick_panel
    if getattr(original, "_mdglance_recorder", False):
        return

    def recorder(self, items, on_select, *args, **kwargs):
        STATE["calls"].append(
            {
                "items": [str(item) for item in items],
                "selected": kwargs.get("selected_index", -1),
                "placeholder": kwargs.get("placeholder"),
            }
        )
        return original(self, items, on_select, *args, **kwargs)

    recorder._mdglance_recorder = True
    recorder._mdglance_original = original
    sublime.Window.show_quick_panel = recorder


def _restore_quick_panels():
    current = sublime.Window.show_quick_panel
    original = getattr(current, "_mdglance_original", None)
    if original is not None:
        sublime.Window.show_quick_panel = original


def _preview_view(ctx):
    from MarkdownGlance.preview.adapter.container import container

    stage = container.manager.stage(ctx.window.id())
    if stage is None or stage.surface is None:
        return None
    return next(
        (view for view in ctx.window.views() if view.id() == stage.surface.id), None
    )


def _top(ctx):
    view = _preview_view(ctx)
    return view.viewport_position()[1] if view is not None else 0.0


def _caret_row(ctx):
    return ctx.view.rowcol(ctx.view.sel()[0].begin())[0]


def _heading_row(ctx, title):
    text = ctx.view.substr(sublime.Region(0, ctx.view.size()))
    for row, line in enumerate(text.split("\n")):
        if re.match(r"#+ " + re.escape(title) + r"$", line):
            return row
    return -1


def _headings(ctx):
    session = ctx.session()
    document = session.last_document if session is not None else None
    return tuple(document.headings) if document is not None else ()


def _last_call():
    return STATE["calls"][-1] if STATE["calls"] else None


def _selected_text(ctx):
    call = _last_call()
    headings = _headings(ctx)
    if call is None or not 0 <= call["selected"] < len(headings):
        return None
    return headings[call["selected"]].text


def _calls(count):
    return lambda ctx, snap: input_idle() and len(STATE["calls"]) == count


def _idle(ctx, snap):
    return input_idle()


def start(ctx):
    _record_quick_panels()
    ctx.run("close_all")
    ctx.window.set_layout(
        {"cols": [0.0, 1.0], "rows": [0.0, 1.0], "cells": [[0, 0, 1, 1]]}
    )
    ctx.open_fixture(FIXTURE)


def rendered(ctx, snap):
    return ctx.settled(snap) and bool(_headings(ctx))


def focus_preview(ctx):
    ctx.window.focus_view(_preview_view(ctx))


def preview_focused(ctx, snap):
    view = _preview_view(ctx)
    return view is not None and ctx.window.active_view().id() == view.id()


def open_overlay(ctx):
    STATE["top"] = _top(ctx)
    STATE["caret"] = _caret_row(ctx)
    send("primary+r", 0.8)


def check_open(ctx, snap):
    from MarkdownGlance.preview.renderer.toc import heading_labels

    call = _last_call()
    labels = heading_labels(_headings(ctx))
    ctx.note("listed {}".format(call["items"]))
    return {
        "fifteen headings listed": len(call["items"]) == 15,
        "the package's own labels": call["items"] == list(labels),
        "nested entries are indented": call["items"][4]
        == "\u2007" * 9 + "Deep milestone",
        "opens on the first section at the top": call["selected"] == 0,
        "a placeholder says what it is": call["placeholder"] == "Go to heading",
    }


def browse(ctx):
    send("down", 0.3, "down", 0.3, "down", 0.3, "down", 0.3, "down", 1.0)


def check_browse(ctx, snap):
    ctx.note("browse: preview {} -> {}".format(STATE["top"], _top(ctx)))
    return {
        "the preview followed the highlight": _top(ctx) > STATE["top"] + 50,
        "the caret did not move": _caret_row(ctx) == STATE["caret"],
    }


def escape(ctx):
    send("escape", 1.0)


def check_escape(ctx, snap):
    view = _preview_view(ctx)
    ctx.note("escape: preview back at {}".format(_top(ctx)))
    return {
        "the preview went back": abs(_top(ctx) - STATE["top"]) <= 2,
        "the caret did not move": _caret_row(ctx) == STATE["caret"],
        "the focus is on the preview": ctx.window.active_view().id() == view.id(),
    }


def choose_deep(ctx):
    send("primary+r", 0.8, typed("milestone"), 0.5, "enter", 1.0)


def check_choose(ctx, snap):
    view = _preview_view(ctx)
    STATE["top_deep"] = _top(ctx)
    ctx.note("chose the milestone: preview at {}, caret row {}".format(
        _top(ctx), _caret_row(ctx)))
    return {
        "the preview went there": _top(ctx) > STATE["top"] + 50,
        "and the caret came with it": _caret_row(ctx)
        == _heading_row(ctx, "Deep milestone"),
        "the focus is on the preview": ctx.window.active_view().id() == view.id(),
    }


def reopen(ctx):
    send("primary+r", 0.8)


def check_reopen_on_chosen(ctx, snap):
    return {"opens on the heading just chosen": _selected_text(ctx) == "Deep milestone"}


def page_down(ctx):
    send("escape", 0.5, "pagedown", 0.5, "pagedown", 1.0, "primary+r", 0.8)


def check_reopen_after_paging(ctx, snap):
    ctx.note("after paging: preview at {}, opens on {!r}".format(
        _top(ctx), _selected_text(ctx)))
    headings = [heading.text for heading in _headings(ctx)]
    selected = _selected_text(ctx)
    return {
        "the preview paged down": _top(ctx) > STATE["top_deep"],
        "opens on a section further down": selected in headings
        and headings.index(selected) > headings.index("Deep milestone"),
    }


def choose_last(ctx):
    send("escape", 0.5, "primary+r", 0.8, typed("appendix"), 0.5, "enter", 1.0,
         "primary+r", 0.8)


def check_last(ctx, snap):
    return {
        "the caret is on the last heading": _caret_row(ctx)
        == _heading_row(ctx, "Appendix"),
        "opens on the last heading, short of the reading line": _selected_text(ctx)
        == "Appendix",
    }


def in_source(ctx):
    send("escape", 0.5)
    ctx.window.focus_view(ctx.view)
    send("primary+r", 1.0)


def check_source(ctx, snap):
    return {
        "the source's key is still Goto Symbol": len(STATE["calls"]) == 6,
        "the focus is on the source": ctx.window.active_view().id() == ctx.view.id(),
    }


def finish(ctx):
    send("escape", 0.5)
    _restore_quick_panels()


PHASES = [
    phase("open", action=start, done=rendered, screenshot=False, timeout=30),
    phase("focus", action=focus_preview, done=preview_focused, screenshot=False),
    phase("overlay", action=open_overlay, done=_calls(1), check=check_open, timeout=15),
    phase("browse", action=browse, done=_idle, check=check_browse, timeout=15),
    phase("escape", action=escape, done=_idle, check=check_escape, screenshot=False,
          timeout=15),
    phase("choose", action=choose_deep, done=_calls(2), check=check_choose,
          screenshot=False, timeout=20),
    phase("reopen", action=reopen, done=_calls(3), check=check_reopen_on_chosen,
          timeout=15),
    phase("paged", action=page_down, done=_calls(4), check=check_reopen_after_paging,
          timeout=20),
    phase("last", action=choose_last, done=_calls(6), check=check_last, timeout=25),
    phase("source", action=in_source, done=_idle, check=check_source, timeout=15),
    phase("finish", action=finish, done=_idle, screenshot=False, timeout=10),
]
