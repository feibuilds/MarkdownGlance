"""Select and copy in the preview, with the real mouse and the real keys.

minihtml has no text selection, so a block's text is a link that looks like
text (ADR 0030): a click selects the block and lays it out as editor text
(ADR 0032), Shift extends, Ctrl toggles, Escape clears, and Copy and Select
All in the preview act on the blocks. Copy in the source must stay Sublime
Text's own. `select_text` covers what happens inside the editor text.

The clicks land at fractions of the window: `select.md`'s first two
paragraphs are long enough that the points stay inside them at the 1700x1000
window `drive.sh` makes, and a click that is not heard is tried again a
little lower or higher, since a block laid out as text moves the rest by a
line. Linux only: the probe clicks with xdotool.

Every link click is logged per phase, with the modifier keys Sublime gave
the `mdglance_link` command for it, to `events-<phase>.json`: a phantom takes
the press itself, so neither `drag_select` nor a mousemap binding can say
which keys were held, and a link's command is told (ADR 0031).
"""

import time

import sublime

from mdglance_probe import _call, _in_background, input_idle, phase, send, window_frame

FIXTURE = "select.md"
# Block indices in select.md: the heading is 0.
ALPHA, CJK, BRAVO, QUOTE, FIRST_ITEM, SECOND_ITEM, CODE = 1, 2, 3, 4, 5, 6, 7
X = 0.75
# The middle of each paragraph, whichever way the pane width wraps them.
Y_ALPHA, Y_CJK, Y_BRAVO = 0.28, 0.40, 0.53
# Inside the preview's left padding, beside the text.
X_MARGIN = 0.508
STATE = {"events": []}


def _container():
    from MarkdownGlance.preview.adapter.container import container

    return container


def _stage(ctx):
    return _container().manager.stage(ctx.window.id())


def _preview_view(ctx):
    stage = _stage(ctx)
    if stage is None or stage.surface is None:
        return None
    return next((v for v in ctx.window.views() if v.id() == stage.surface.id), None)


def _selected(ctx):
    chosen = _stage(ctx).selection
    return sorted(chosen.blocks) if chosen is not None else []


def _painted(ctx):
    stage = _stage(ctx)
    return _container().backend._html.get(stage.surface.id, "") if stage else ""


def _marked(ctx):
    return _painted(ctx).count('class="mg-t mg-sel"')


def _point(fx, fy):
    x, y, width, height = window_frame()
    return str(int(x + width * fx)), str(int(y + height * fy))


def click(fx, fy, modifiers=(), count=1, retry=True):
    phase_name = STATE.get("phase")
    steps = (0, 0.02, -0.02, 0.04, -0.04) if retry else (0,)
    STATE["clicking"] = True

    def heard():
        return any(e["phase"] == phase_name and e["kind"] == "link" for e in STATE["events"])

    def work():
        try:
            for step in steps:
                px, py = _point(fx, fy + step)
                _call(["xdotool", "mousemove", "--sync", px, py])
                time.sleep(0.2)
                for modifier in modifiers:
                    _call(["xdotool", "keydown", modifier])
                time.sleep(0.1)
                _call(["xdotool", "click", "--repeat", str(count), "--delay", "80", "1"])
                time.sleep(0.1)
                for modifier in modifiers:
                    _call(["xdotool", "keyup", modifier])
                time.sleep(0.9)
                if heard():
                    return
        finally:
            STATE["clicking"] = False

    _in_background(work)


def _text(ctx):
    view = _preview_view(ctx)
    return view.substr(sublime.Region(0, view.size()))


def _live(ctx):
    chosen = _stage(ctx).selection
    return chosen is not None and chosen.live


def _log(kind, **fields):
    fields.update(kind=kind, t=round(time.time() - STATE["t0"], 3), phase=STATE.get("phase"))
    STATE["events"].append(fields)


def _instrument(ctx):
    """Log each link click and the modifier keys its event carried."""
    container = _container()
    handle_link = container.handle_link

    def logged_link(handle, href, event=None):
        keys = (event or {}).get("modifier_keys") or {}
        _log("link", href=href, has_event=event is not None)
        if href.startswith("select:"):
            _log("held", keys=sorted(key for key, down in keys.items() if down))
        handle_link(handle, href, event)

    container.handle_link = logged_link
    STATE["t0"] = time.time()


def _held(events):
    return [e["keys"] for e in events if e["kind"] == "held"]


def _settle(seconds):
    STATE["until"] = time.time() + seconds


def _idle(ctx, snap):
    return input_idle() and not STATE.get("clicking") and time.time() >= STATE.get("until", 0)


def _act(name, work, settle=1.2):
    def action(ctx):
        STATE["phase"] = name
        view = _preview_view(ctx)
        if view is not None and ctx.window.active_view() != view:
            ctx.window.focus_view(view)
        work(ctx)
        _settle(settle)

    return action


def _events(ctx, name):
    events = [e for e in STATE["events"] if e["phase"] == name]
    ctx.write("events-{}.json".format(name), {"events": events})
    return events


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
    _instrument(ctx)
    blocks = ctx.session().last_document.blocks
    return {
        "eight blocks can be selected": len(blocks) == 8,
        "nothing is selected yet": _selected(ctx) == [],
        "the link inside alpha is not in a target": 'href="https://example.com">real link</a>' in snap["body_html"],
    }


def check_click(ctx, snap):
    events = _events(ctx, "click")
    return {
        "one block click, with nothing held": _held(events) == [[]],
        "the click came through mdglance_link, with an event": [
            e["has_event"] for e in events if e["kind"] == "link"
        ] == [True],
        "a click selects alpha": _selected(ctx) == [ALPHA],
        "alpha is laid out as editor text": _live(ctx)
        and _text(ctx) == "\n" + ctx.session().last_document.blocks[ALPHA].text,
    }


def check_shift(ctx, snap):
    events = _events(ctx, "shift")
    return {
        "Shift comes with the click": _held(events) == [["shift"]],
        "Shift+click extends to bravo": _selected(ctx) == [ALPHA, CJK, BRAVO],
        "as whole blocks, painted": not _live(ctx) and _text(ctx) == "" and _marked(ctx) >= 3,
    }


def check_copy(ctx, snap):
    text = ctx.clipboard()
    ctx.write("clipboard-copy.json", {"text": text})
    return {
        "Copy puts the three blocks on the clipboard": text.startswith("Alpha paragraph.")
        and text.endswith("The end of bravo."),
        "blocks are a blank line apart": "The end of alpha.\n\n中文段落" in text,
        "the text is what is shown, not Markdown": "**" not in text and "](https" not in text
        and "real link in the middle" in text,
    }


def check_toggle(ctx, snap):
    events = _events(ctx, "toggle")
    return {
        "Ctrl comes with the click, as primary": _held(events) == [["ctrl", "primary"]],
        "Ctrl+click takes the CJK paragraph out": _selected(ctx) == [ALPHA, BRAVO],
    }


def check_margin(ctx, snap):
    events = _events(ctx, "margin")
    return {
        "a click beside the text is not heard": events == [],
        "so the selection stays": _selected(ctx) == [ALPHA, BRAVO],
    }


def check_double(ctx, snap):
    events = _events(ctx, "double")
    return {
        "a double click leaves the block selected": _selected(ctx) == [BRAVO] and _live(ctx),
        "its second click is the editor's": len([e for e in events if e["kind"] == "link"]) == 1,
    }


def check_again(ctx, snap):
    events = _events(ctx, "again")
    return {
        "a click in the editor text is the editor's": events == [],
        "so bravo stays selected": _selected(ctx) == [BRAVO] and _live(ctx),
    }


def check_escape(ctx, snap):
    return {
        "Escape clears": _selected(ctx) == [] and _marked(ctx) == 0,
        "and the editor text is gone": _text(ctx) == "",
    }


def check_all(ctx, snap):
    text = ctx.clipboard()
    ctx.write("clipboard-all.json", {"text": text})
    return {
        "Select All selects every block": _selected(ctx) == list(range(8)),
        "the list items copy a line apart": "First item\nSecond item with code" in text,
        "the code block copies as written": 'def hello():\n    return "world"' in text,
        "the whole document is on the clipboard": text.startswith("Select experiment\n\nAlpha"),
    }


def source_copy(ctx):
    STATE["phase"] = "source"
    _container().usecases.clear_selection(_preview_view(ctx).id())
    ctx.window.focus_view(ctx.view)
    ctx.view.sel().clear()
    region = ctx.view.find("Bravo paragraph", 0)
    ctx.view.sel().add(region)
    send("primary+c")
    _settle(1.0)


def check_source(ctx, snap):
    return {"Copy in the source is Sublime Text's": ctx.clipboard() == "Bravo paragraph"}


def check_drag(ctx, snap):
    events = _events(ctx, "drag")
    ctx.note("drag: {}".format(events))
    return {"a drag selects the block it ends on": _selected(ctx) == [BRAVO]}


def drag(ctx):
    def work():
        ax, ay = _point(X, Y_ALPHA)
        bx, by = _point(X, Y_BRAVO)
        _call(["xdotool", "mousemove", "--sync", ax, ay])
        time.sleep(0.2)
        _call(["xdotool", "mousedown", "1"])
        time.sleep(0.2)
        _call(["xdotool", "mousemove", "--sync", bx, by])
        time.sleep(0.2)
        _call(["xdotool", "mouseup", "1"])

    _in_background(work)


PHASES = [
    phase("open", start, rendered, check_open, timeout=60),
    phase("click", _act("click", lambda ctx: click(X, Y_ALPHA)), _idle, check_click, timeout=30),
    phase("shift", _act("shift", lambda ctx: click(X, Y_BRAVO, ["shift"])), _idle, check_shift, timeout=30),
    phase("copy", _act("copy", lambda ctx: send("primary+c")), _idle, check_copy, screenshot=False, timeout=30),
    phase("toggle", _act("toggle", lambda ctx: click(X, Y_CJK, ["ctrl"])), _idle, check_toggle, timeout=30),
    phase("margin", _act("margin", lambda ctx: click(X_MARGIN, Y_ALPHA, retry=False)), _idle, check_margin, timeout=30),
    phase("double", _act("double", lambda ctx: click(X, Y_BRAVO, count=2, retry=False)), _idle, check_double, timeout=30),
    phase("again", _act("again", lambda ctx: click(X, Y_BRAVO, retry=False)), _idle, check_again, screenshot=False, timeout=30),
    phase("reselect", _act("reselect", lambda ctx: click(X, Y_ALPHA)), _idle, screenshot=False, timeout=30),
    phase("escape", _act("escape", lambda ctx: send("escape")), _idle, check_escape, timeout=30),
    phase("all", _act("all", lambda ctx: send("primary+a", 0.5, "primary+c")), _idle, check_all, timeout=30),
    phase("drag", _act("drag", drag), _idle, check_drag, timeout=30),
    phase("source", source_copy, _idle, check_source, screenshot=False, timeout=30),
]
