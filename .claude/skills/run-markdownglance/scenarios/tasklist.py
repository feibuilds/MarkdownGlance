"""GFM task lists drawn as read-only boxes (#17, ADR 0024).

Phases: render under the dark default scheme, switch to a light scheme, then
zoom in. The checks count boxes in the HTML; whether a bulleted task item
shows its box in place of the bullet, and a numbered one keeps its number, is
judged from the screenshots.
"""

import re

from mdglance_probe import phase

LIGHT_SCHEME = "Breakers.sublime-color-scheme"
UNCHECKED = '<span class="mg-task-checkbox"></span>'
# The links that make each block's text selectable (ADR 0030).
TARGET = re.compile(r'<a class="mg-t[^"]*" href="select:\d+">(.*?)</a>', re.S)


def start(ctx):
    ctx.open_fixture("tasklist.md")


def rendered(ctx, snap):
    return ctx.settled(snap)


def check(ctx, snap):
    body = TARGET.sub(r"\1", snap["body_html"])
    return {
        "seven bulleted task items": body.count('<li class="task-list-item">') == 7,
        "six checked boxes": body.count("mg-task-checkbox-checked") == 6,
        "four unchecked boxes": body.count(UNCHECKED) == 4,
        "no input left": "<input" not in body,
        # A narrow pane wraps the table, zoomed in to a few characters a
        # column, so only the start of the cell is certain.
        "empty item, table cell and fence stay text": "<li>[ ]</li>" in body
        and '<span class="md-table-cell">[ ]' in body
        and "- [ ] in a fence" in body,
        "no error card": snap["error_cards"] == 0,
    }


def light(ctx):
    ctx.set_setting("Preferences.sublime-settings", "color_scheme", LIGHT_SCHEME)


def relit(ctx, snap):
    return ctx.settled(snap) and not snap["theme"]["is_dark"]


def zoom_in(ctx):
    for _ in range(4):
        ctx.run("mdglance_zoom", {"delta": 0.25})


PHASES = [
    phase("dark", action=start, done=rendered, check=check),
    phase("light", action=light, done=relit, check=check, timeout=20),
    phase("zoomed", action=zoom_in, done=rendered, check=check, timeout=20),
]
