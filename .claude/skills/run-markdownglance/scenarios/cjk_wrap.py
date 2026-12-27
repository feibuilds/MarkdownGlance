"""Chinese and Japanese text wraps at the preview's edge (issue #23, ADR 0033).

minihtml breaks a line only at a space, so a long sentence without one ran past
the edge and was cut off. `renderer/breaks.py` puts a space too small to see at
every place such a line may break.

Nothing reports where minihtml broke a line, so the check is the height: the
same document is painted again with the breaks taken out, and has to come out
shorter, by the lines that were cut off. A document whose lines all fit has to
keep its height and, in the two `short` pictures, every pixel.

Phases: the fixture, with a picture to look at; the same without its breaks,
which is the bug; Find, whose matches lie across breaks; the contents panel;
the short document with and without its breaks; then a long paragraph with a
break after every second character and after every one. The second must not be
the taller: breaks that take room, as `font-size: 0` does on Windows, make it so.
"""

import os.path
import re
import tempfile

from mdglance_probe import phase

FIXTURE = "cjk-wrap.md"
QUERY = "没有空格"
SHORT = """# 短标题

中文、`code`和**粗体**，还有[链接](https://example.com)。

- 列表项

> 引用，“引号”。

```python
x = 1  # 注释
```

日本語です。
"""
STATE = {}


def _container():
    from MarkdownGlance.preview.adapter.container import container

    return container


def _breaks():
    from MarkdownGlance.preview.renderer.breaks import BREAK

    return BREAK


def _surface(ctx):
    return _container().manager.stage(ctx.window.id()).surface


def _view(ctx, surface):
    return next(view for view in ctx.window.views() if view.id() == surface.id)


def _painted(surface):
    return _container().backend._html.get(surface.id, "")


def _height(ctx):
    return _view(ctx, _surface(ctx)).layout_extent()[1]


def _paint_without_breaks(ctx):
    surface = _surface(ctx)
    _container().backend.update(surface, _painted(surface).replace(_breaks(), ""))


def start(ctx):
    ctx.run("close_all")
    ctx.window.set_layout(
        {"cols": [0.0, 1.0], "rows": [0.0, 1.0], "cells": [[0, 0, 1, 1]]}
    )
    ctx.set_setting("MarkdownGlance.sublime-settings", "enable_toc", False)
    ctx.open_fixture(FIXTURE)


def rendered(ctx, snap):
    return ctx.settled(snap) and _breaks() in _painted(_surface(ctx))


def check_wrapped(ctx, snap):
    STATE["wrapped"] = _height(ctx)
    html = _painted(_surface(ctx))
    table = html[html.index('<div class="md-table') :]
    table = table[: table.index("<p>")]
    return {
        "the document body has no breaks": _breaks() not in snap["body_html"],
        "the painted one does": html.count(_breaks()) > 300,
        "the table has none": "表格" in table and _breaks() not in table,
    }


def check_cut_off(ctx, snap):
    lost = STATE["wrapped"] - _height(ctx)
    line = 22  # px between two lines of body text at zoom 1, ADR 0032
    ctx.note("height {} with breaks, {} px less without".format(STATE["wrapped"], lost))
    # The heading, five paragraphs or items and a code line each lose a line.
    return {"without breaks at least five lines are lost": lost >= 5 * line}


def find(ctx):
    ctx.window.focus_view(_view(ctx, _surface(ctx)))
    STATE["status"] = _container().usecases.find(ctx.window, QUERY)


def check_find(ctx, snap):
    html = _painted(_surface(ctx))
    marks = re.findall(r'<span class="mg-find[^>]*>(.*?)</span>', html)
    ctx.note("find: {}; {} marks".format(STATE["status"], len(marks)))
    return {
        "every sentence is found": STATE["status"].startswith("Find in preview: 1 of 4"),
        "each match is one mark": len(marks) == 4,
        "with breaks inside it": all(
            _breaks() in mark and mark.replace(_breaks(), "") == QUERY for mark in marks
        ),
        "and the document keeps its height": _height(ctx) == STATE["wrapped"],
    }


def panel(ctx):
    _container().usecases.find(ctx.window, "")
    ctx.run("mdglance_toggle_outline")


def _panel_surface(ctx):
    stage = _container().panel.stage(ctx.window.id())
    return stage.surface if stage is not None else None


def panel_open(ctx, snap):
    surface = _panel_surface(ctx)
    return surface is not None and "没" in _painted(surface)


def check_panel(ctx, snap):
    html = _painted(_panel_surface(ctx))
    return {"the panel's entries can break too": _breaks() in html}


def short(ctx):
    ctx.run("mdglance_toggle_outline")
    path = os.path.join(tempfile.mkdtemp(prefix="mdglance-"), "short.md")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(SHORT)
    ctx.open_fixture(path)


def short_rendered(ctx, snap):
    return ctx.settled(snap) and "短标题" in snap["body_html"]


def check_short(ctx, snap):
    STATE["short"] = _height(ctx)
    return {"it has breaks": _breaks() in _painted(_surface(ctx))}


def check_short_same(ctx, snap):
    return {
        "it has none": _breaks() not in _painted(_surface(ctx)),
        "and the height is the same": _height(ctx) == STATE["short"],
    }


def _paint_paragraph(every):
    def action(ctx):
        surface = _surface(ctx)
        style = _painted(surface).split("</style>", 1)[0]
        text = _breaks().join(["国" * every] * (1000 // every))
        _container().backend.update(surface, "{}</style><p>{}</p>".format(style, text))

    return action


def check_every_second(ctx, snap):
    STATE["every second"] = _height(ctx)
    return {"it wraps": _height(ctx) > 10 * 20}


def check_every_one(ctx, snap):
    ctx.note("height {} with half the breaks, {} with all".format(
        STATE["every second"], _height(ctx)))
    return {"a break takes no room": _height(ctx) <= STATE["every second"]}


def _later(ctx, snap):
    """A paint is laid out after `PhantomSet.update` returns."""
    STATE["ticks"] = STATE.get("ticks", 0) + 1
    if STATE["ticks"] < 3:
        return False
    STATE["ticks"] = 0
    return True


def _settled_paint(done):
    return lambda ctx, snap: done(ctx, snap) and _later(ctx, snap)


PHASES = [
    # The macOS script sizes the window as it takes a picture, so one is taken
    # before the first height is read.
    phase("open", action=start, done=_settled_paint(rendered), timeout=30),
    phase("wrapped", done=_settled_paint(rendered), check=check_wrapped, timeout=20),
    phase("cut-off", action=_paint_without_breaks, done=_later, check=check_cut_off, timeout=20),
    phase("find", action=find, done=_later, check=check_find, timeout=20),
    phase("panel", action=panel, done=_settled_paint(panel_open), check=check_panel, timeout=20),
    phase("short", action=short, done=_settled_paint(short_rendered), check=check_short, timeout=30),
    phase("short-without", action=_paint_without_breaks, done=_later, check=check_short_same, timeout=20),
    phase("every-second", action=_paint_paragraph(2), done=_later, check=check_every_second, screenshot=False, timeout=20),
    phase("every-one", action=_paint_paragraph(1), done=_later, check=check_every_one, timeout=20),
]
