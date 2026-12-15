"""A selected block as editor text: drag, double-click and copy part of it.

A click on a block lays it out as editor text between the rest of the
document above and below it (ADR 0032), and from then on the mouse and the
keys are Sublime Text's own: a drag selects characters, a double click a
word, and Copy copies what is selected. Shift+click on another block goes
back to whole blocks, and Escape back to the plain preview.

The points to drag between are worked out from the live text itself
(`text_to_layout`, `layout_to_window`), plus the offset between the screen and
Sublime's window coordinates, which the first click's event gives. Linux only:
the probe clicks with xdotool.
"""

import time

import sublime

from mdglance_probe import _call, _in_background, input_idle, phase, send, window_frame

FIXTURE = "select.md"
ALPHA, CJK, BRAVO, CODE = 1, 2, 3, 7
# Points on the text: a click on a block's empty space is not heard.
X = 0.75
Y_ALPHA, Y_BRAVO = 0.28, 0.53
HEADING, CODE_LINE = (0.58, 0.145), (0.55, 0.755)
README_RATIO, X_README = 0.45, 0.06
# Tried in turn until a click is heard: halfway down the README.
Y_README = tuple(round(0.5 + step * 0.02, 2) for step in (0, 1, 2, 3, 4, 5, 6, 7, -1, -2, -3, -4))
STATE = {"events": []}


def _container():
    from MarkdownGlance.preview.adapter.container import container

    return container


def _stage(ctx):
    return _container().manager.stage(ctx.window.id())


def _preview(ctx):
    stage = _stage(ctx)
    if stage is None or stage.surface is None:
        return None
    return next((v for v in ctx.window.views() if v.id() == stage.surface.id), None)


def _selected(ctx):
    chosen = _stage(ctx).selection
    return sorted(chosen.blocks) if chosen is not None else []


def _live(ctx):
    chosen = _stage(ctx).selection
    return chosen is not None and chosen.live


def _text(ctx):
    view = _preview(ctx)
    return view.substr(sublime.Region(0, view.size()))


def _syntax(ctx):
    syntax = _preview(ctx).syntax()
    return syntax.name if syntax is not None else None


def _selection_text(ctx):
    view = _preview(ctx)
    return [view.substr(region) for region in view.sel()]


def _block(ctx, index):
    return ctx.session().last_document.blocks[index].text


def _screen(fx, fy):
    x, y, width, height = window_frame()
    return int(x + width * fx), int(y + height * fy)


def _settle(seconds):
    STATE["until"] = time.time() + seconds


def _idle(ctx, snap):
    return input_idle() and not STATE.get("clicking") and time.time() >= STATE.get("until", 0)


def _instrument():
    container = _container()
    handle_link = container.handle_link

    def logged(handle, href, event=None):
        STATE["events"].append({"href": href, "event": event, "phase": STATE.get("phase")})
        handle_link(handle, href, event)

    container.handle_link = logged


def _pointer(steps):
    """xdotool steps, off the UI thread: ("move", x, y) in screen pixels,
    a number to wait, or any other xdotool argument list."""

    def work():
        for step in steps:
            if isinstance(step, (int, float)):
                time.sleep(step)
            elif step[0] == "move":
                _call(["xdotool", "mousemove", "--sync", str(step[1]), str(step[2])])
            else:
                _call(["xdotool"] + list(step))

    _in_background(work)


def _click_at(fx, fy, modifiers=()):
    """Click at (fx, fy) of the window; if no block hears it, a little lower
    or higher, until one does. A click between two blocks is not heard, and
    where a block is depends on the pane's width."""
    phase_name = STATE.get("phase")
    points = [_screen(fx, fy + step) for step in (0, 0.02, -0.02, 0.04, -0.04)]
    STATE["clicking"] = True

    def heard():
        return any(e["phase"] == phase_name for e in STATE["events"])

    def work():
        try:
            for x, y in points:
                STATE["clicked_at"] = (x, y)
                _call(["xdotool", "mousemove", "--sync", str(x), str(y)])
                time.sleep(0.2)
                for key in modifiers:
                    _call(["xdotool", "keydown", key])
                _call(["xdotool", "click", "1"])
                time.sleep(0.1)
                for key in modifiers:
                    _call(["xdotool", "keyup", key])
                time.sleep(0.9)
                if heard():
                    return
        finally:
            STATE["clicking"] = False

    _in_background(work)


def _text_point(ctx, point):
    """Where buffer point `point` of the live text is on the screen, halfway
    down its line."""
    view = _preview(ctx)
    wx, wy = view.layout_to_window(view.text_to_layout(point))
    dx, dy = STATE["offset"]
    return int(wx + dx + 1), int(wy + dy + view.line_height() / 2)


def _act(name, work, settle=1.2):
    def action(ctx):
        STATE["phase"] = name
        view = _preview(ctx)
        if view is not None and ctx.window.active_view() != view:
            ctx.window.focus_view(view)
        work(ctx)
        _settle(settle)

    return action


def _geometry(ctx):
    view = _preview(ctx)
    settings = view.settings()
    return {
        "line_height": view.line_height(),
        "em_width": view.em_width(),
        "viewport": list(view.viewport_position()),
        "extent": list(view.layout_extent()),
        "text_top": list(view.text_to_layout(1)) if view.size() else None,
        "settings": {
            key: settings.get(key)
            for key in ("font_face", "font_size", "line_padding_top", "line_padding_bottom", "margin", "wrap_width")
        },
    }


# -- phases ------------------------------------------------------------------


def start(ctx):
    ctx.run("close_all")
    ctx.window.set_layout({"cols": [0.0, 1.0], "rows": [0.0, 1.0], "cells": [[0, 0, 1, 1]]})
    # The same window on both builds: the profiles differ in menu and minimap,
    # and the blocks the clicks aim at move with them.
    ctx.window.set_menu_visible(False)
    ctx.window.set_minimap_visible(False)
    ctx.set_setting("MarkdownGlance.sublime-settings", "enable_toc", False)
    ctx.open_fixture(FIXTURE)


def rendered(ctx, snap):
    session = ctx.session()
    return ctx.settled(snap) and session is not None and session.last_document is not None


def check_open(ctx, snap):
    _instrument()
    settings = _preview(ctx).settings()
    STATE["defaults"] = {key: settings.get(key) for key in ("font_face", "margin", "font_size")}
    return {"the preview buffer is empty": _text(ctx) == ""}


def _phase_events(ctx, name):
    events = [e for e in STATE["events"] if e["phase"] == name]
    ctx.note("{}: events {} selected {} live {}".format(name, events, _selected(ctx), _live(ctx)))
    return events


def check_click(ctx, snap):
    events = [e for e in STATE["events"] if e["phase"] == "click"]
    event = events[-1]["event"] if events else None
    if event:
        x, y = STATE["clicked_at"]
        STATE["offset"] = (x - event["x"], y - event["y"])
    geometry = _geometry(ctx)
    ctx.write("geometry-click.json", geometry)
    ctx.note("live alpha: {}".format(geometry))
    return {
        "the click came with an event": bool(event),
        "alpha is selected, as editor text": _selected(ctx) == [ALPHA] and _live(ctx),
        "the buffer holds alpha's text under an empty line": _text(ctx) == "\n" + _block(ctx, ALPHA),
        "all of it is selected, as a click on a block always did": _selection_text(ctx) == [_block(ctx, ALPHA)],
    }


def _clicked(name):
    """The block a phase's last click landed on: which one it is depends on
    the pane's width, which differs between profiles."""
    events = [e for e in STATE["events"] if e["phase"] == name and e["href"].startswith("select:")]
    return int(events[-1]["href"].split(":")[1]) if events else None


def check_switch(ctx, snap):
    index = _clicked("switch")
    ctx.note("switch clicked block {}".format(index))
    return {
        "a link in the text below still answers": index is not None and index > ALPHA,
        "a click on another block makes it the editor text": index is not None
        and _selected(ctx) == [index] and _live(ctx) and _text(ctx) == "\n" + _block(ctx, index),
    }


def check_back(ctx, snap):
    return {
        "a link in the text above answers too": _selected(ctx) == [ALPHA] and _live(ctx),
    }


def drag(ctx):
    text = _block(ctx, ALPHA)
    begin = 1 + text.index("quick brown")
    end = 1 + text.index("lazy dog") + len("lazy dog")
    STATE["expected"] = text[begin - 1:end - 1]
    a, b = _text_point(ctx, begin), _text_point(ctx, end)
    STATE["drag_points"] = (a, b)
    _pointer([("move",) + a, 0.2, ("mousedown", "1"), 0.15,
              ("move", (a[0] + b[0]) // 2, (a[1] + b[1]) // 2), 0.1,
              ("move",) + b, 0.2, ("mouseup", "1")])


def check_drag(ctx, snap):
    selected = _selection_text(ctx)
    ctx.note("drag {} selected {!r}".format(STATE["drag_points"], selected))
    return {
        "a drag selects characters": selected == [STATE["expected"]],
        "alpha is still the selected block": _selected(ctx) == [ALPHA] and _live(ctx),
        "no link was clicked": not [e for e in STATE["events"] if e["phase"] == "drag"],
    }


def copy(ctx):
    sublime.set_clipboard("unchanged")
    send("primary+c")


def check_copy(ctx, snap):
    return {"Copy takes what is selected in the text": ctx.clipboard() == STATE["expected"]}


def double(ctx):
    text = _block(ctx, ALPHA)
    x, y = _text_point(ctx, 1 + text.index("emphasis") + 3)
    _pointer([("move", x, y), 0.2, ("click", "--repeat", "2", "--delay", "80", "1")])


def check_double(ctx, snap):
    return {"a double click selects a word": _selection_text(ctx) == ["emphasis"]}


def check_shift(ctx, snap):
    index = _clicked("shift")
    return {
        "Shift+click on another block goes back to whole blocks": index is not None
        and index > ALPHA and _selected(ctx) == list(range(ALPHA, index + 1)) and not _live(ctx),
        "the buffer is empty again": _text(ctx) == "",
    }


def check_code(ctx, snap):
    _phase_events(ctx, "code")
    geometry = _geometry(ctx)
    ctx.write("geometry-code.json", geometry)
    return {
        "the code block is editor text": _selected(ctx) == [CODE] and _live(ctx)
        and _text(ctx) == "\n" + _block(ctx, CODE),
        "in the editor's own font": geometry["settings"]["font_face"] == STATE["defaults"]["font_face"],
        "in the syntax its fence was coloured with": _syntax(ctx) == "Python"
        and _preview(ctx).match_selector(2, "source.python"),
    }


def check_heading(ctx, snap):
    _phase_events(ctx, "heading")
    ctx.write("geometry-heading.json", _geometry(ctx))
    return {"the heading is editor text": _selected(ctx) == [0] and _live(ctx)}


def edit_source(ctx):
    view = ctx.view
    region = view.find("Alpha paragraph.", 0, sublime.LITERAL)
    view.sel().clear()
    view.sel().add(sublime.Region(region.b))
    view.run_command("insert", {"characters": " Edited."})
    # Or the close_all of a later phase asks to save it, in a modal dialog
    # that takes every click after it.
    view.set_scratch(True)
    _settle(2.5)


def check_edit(ctx, snap):
    return {
        "an edit to the block reaches the text": _live(ctx)
        and _text(ctx).startswith("\nAlpha paragraph. Edited."),
    }


def check_escape(ctx, snap):
    view = _preview(ctx)
    return {
        "Escape goes back to the preview": _selected(ctx) == [] and _text(ctx) == "",
        "and puts the editor's settings back": {
            key: view.settings().get(key) for key in STATE["defaults"]
        } == STATE["defaults"],
        "and the plain syntax": _syntax(ctx) == "Plain Text",
    }


def readme(ctx):
    """The package's own README: long, so a block can be clicked halfway down."""
    import os

    import MarkdownGlance.preview

    ctx.run("close_all")
    ctx.window.set_layout({"cols": [0.0, 1.0], "rows": [0.0, 1.0], "cells": [[0, 0, 1, 1]]})
    package = os.path.dirname(os.path.dirname(os.path.realpath(MarkdownGlance.preview.__file__)))
    ctx.open_fixture(os.path.join(package, "README.md"))


def readme_rendered(ctx, snap):
    session = ctx.session()
    return snap.get("generation") is not None and not snap["pending"] and session.last_document is not None


def scroll_readme(ctx):
    _container().backend.scroll_to_ratio(_stage(ctx).surface, README_RATIO)
    view = _preview(ctx)
    ctx.window.focus_view(view)
    _settle(1.5)


def check_mid_before(ctx, snap):
    STATE["mid_viewport"] = _preview(ctx).viewport_position()
    return {"viewport {}".format(STATE["mid_viewport"]): True}


def click_readme(ctx):
    """Click down the middle of the README until a block answers."""
    view = _preview(ctx)
    STATE["mid_scroll"] = view.viewport_position()

    # From the view's own layout, not the window frame: `window_frame` takes
    # the first wide window it finds, which is not always this one.
    width, height = view.viewport_extent()
    dx, dy = STATE["offset"]
    points = []
    for fy in Y_README:
        wx, wy = view.layout_to_window(
            (STATE["mid_scroll"][0] + width * X_README, STATE["mid_scroll"][1] + height * fy)
        )
        points.append((int(wx + dx), int(wy + dy)))
    ctx.note("readme points {}".format(points))

    def work():
        for x, y in points:
            heard = len(STATE["events"])
            STATE["clicked_at"] = (x, y)
            _call(["xdotool", "mousemove", "--sync", str(x), str(y)])
            time.sleep(0.2)
            _call(["xdotool", "click", "1"])
            time.sleep(1.0)
            if len(STATE["events"]) > heard:
                break
        STATE["mid_done"] = True

    _in_background(work)


def check_mid_live(ctx, snap):
    _phase_events(ctx, "mid-live")
    geometry = _geometry(ctx)
    ctx.write("geometry-mid.json", geometry)
    ctx.note("mid live: selected {} {}".format(_selected(ctx), geometry))
    view = _preview(ctx)
    block = _selected(ctx)[0] if _selected(ctx) else None
    # The block's text must start where the block was: its first line is
    # within the click's reach, and the viewport has not jumped.
    return {
        "a block halfway down is editor text": _live(ctx),
        "clicked at {} with the viewport at {}, now {}; block {} text top {}".format(
            STATE["clicked_at"], STATE["mid_scroll"], view.viewport_position(), block,
            view.text_to_layout(1)
        ): True,
    }


def check_mid_after(ctx, snap):
    after = _preview(ctx).viewport_position()
    return {
        # Sublime rounds the viewport as the layout changes: a pixel or two.
        "Escape leaves the reader where they were": abs(after[1] - STATE["mid_viewport"][1]) <= 2,
        "viewport {} -> {}".format(STATE["mid_viewport"], after): True,
    }


PHASES = [
    phase("open", start, rendered, check_open, timeout=60),
    phase("click", _act("click", lambda ctx: _click_at(X, Y_ALPHA)), _idle, check_click, timeout=30),
    phase("switch", _act("switch", lambda ctx: _click_at(X, Y_BRAVO)), _idle, check_switch, timeout=30),
    phase("back", _act("back", lambda ctx: _click_at(X, Y_ALPHA)), _idle, check_back, timeout=30),
    phase("drag", _act("drag", drag), _idle, check_drag, timeout=30),
    phase("copy", _act("copy", copy), _idle, check_copy, screenshot=False, timeout=30),
    phase("double", _act("double", double), _idle, check_double, timeout=30),
    phase("edit", _act("edit", edit_source, settle=2.5), _idle, check_edit, timeout=30),
    phase("shift", _act("shift", lambda ctx: _click_at(X, Y_BRAVO, ["shift"])), _idle, check_shift, timeout=30),
    phase("code", _act("code", lambda ctx: _click_at(*CODE_LINE)), _idle, check_code, timeout=30),
    phase("heading", _act("heading", lambda ctx: _click_at(*HEADING)), _idle, check_heading, timeout=30),
    phase("escape", _act("escape", lambda ctx: send("escape")), _idle, check_escape, timeout=30),
    phase("readme", readme, readme_rendered, screenshot=False, timeout=60),
    phase("mid-before", _act("mid-before", scroll_readme, settle=1.5), _idle, check_mid_before, timeout=30),
    phase("mid-live", _act("mid-live", click_readme, settle=1.0),
          lambda ctx, snap: STATE.get("mid_done") and _idle(ctx, snap), check_mid_live, timeout=40),
    phase("mid-after", _act("mid-after", lambda ctx: send("escape")), _idle, check_mid_after, timeout=30),
]
