"""Give minihtml somewhere to break a line of Chinese or Japanese.

minihtml breaks a line at a plain space and nowhere else, so a sentence
written without spaces ran past the edge of the preview and was cut off there
(ADR 0033, issue #23). U+200B, a soft hyphen and an element of its own round
each character change nothing. A plain space does, whatever its size, so
`allow_breaks` puts one too small to see -- `<u> </u>`, `font-size: 0.01px`
in `resources/preview.css` -- at every place such a line may break.

It runs on the way to the surface, after Find has placed its marks by offset
and the selection has cut the body in two, so nothing else has to know that
the breaks are there. What is copied comes from the tree and never has them.

Where a line may break is the part of Unicode's line breaking rules (UAX #14)
that this text needs: either side of a Chinese or Japanese character, but not
before a closing mark, a small kana or a combining mark, and not after an
opening one. Two characters of any other script are left alone, so Latin and
Korean words still break at their spaces.
"""

import re
from typing import List

# `u` is a tag minihtml documents and the serialiser never writes, which makes
# it free for this; it is also the shortest, and there is one per character.
BREAK = "<u> </u>"

# Kanji and hanzi, kana, bopomofo, their punctuation, and full-width forms.
# Hangul is left out: Korean puts spaces between its words.
_CJK = (
    "\u2e80-\u312f\u3190-\ua4cf\uf900-\ufaff\ufe30-\ufe4f\uff00-\uff9f\uffe0-\uffe6"
    "\U0001b000-\U0001b16f\U00020000-\U0003ffff"
)
# No break before these: closing punctuation and marks that belong to what
# they follow (`&` starts an entity, which is mostly a quote),
_NOT_BEFORE = (
    r"!%&),./:;?\]}\-"
    "\u00a2\u00b0\u00b7\u00bb\u2010-\u2013\u2019\u201d\u2025\u2026\u2027\u2030"
    "\u203a\u203c\u2047-\u2049\u2103"
    "\u3000-\u3002\u3005\u3009\u300b\u300d\u300f\u3011\u3015\u3017\u3019\u301b"
    "\u301c\u301e\u301f\u303b\ufe50-\ufe58"
    "\uff01\uff05\uff09\uff0c\uff0e\uff0f\uff1a\uff1b\uff1f\uff3d\uff5d\uff5e"
    "\uff60\uff61\uff63-\uff65\uffe0"
    # iteration and length marks and small kana,
    "\u3031-\u3035\u303c\u309b-\u309e\u30a0\u30fb-\u30fe\uff70\uff9e\uff9f"
    "\u3041\u3043\u3045\u3047\u3049\u3063\u3083\u3085\u3087\u308e\u3095\u3096"
    "\u30a1\u30a3\u30a5\u30a7\u30a9\u30c3\u30e3\u30e5\u30e7\u30ee\u30f5\u30f6"
    "\u31f0-\u31ff\uff67-\uff6f"
    # and combining marks, joiners and variation selectors.
    "\u0300-\u036f\u200b-\u200d\u2060\u20d0-\u20ff\u302a-\u302f\u3099\u309a"
    "\ufe00-\ufe0f\ufeff\U000e0100-\U000e01ef"
)
# No break after these: opening punctuation, and a currency sign before its
# amount (`;` ends an entity).
_NOT_AFTER = (
    r"(\[{;$"
    "\u00a3\u00a5\u00ab\u2018\u201c\u2039\u20ac\u200d\u2060\ufeff"
    "\u3008\u300a\u300c\u300e\u3010\u3014\u3016\u3018\u301a\u301d"
    "\uff04\uff08\uff3b\uff5b\uff5f\uff62\uffe1\uffe5"
)
# minihtml breaks at the first four itself; the rest are no-break spaces.
_SPACE = " \t\r\n\u00a0\u2007\u202f"

_ANY_CJK = re.compile("[{}]".format(_CJK))
# The place between two characters where a line may break. It matches no text,
# so the replacement is a constant: Python 3.8 takes twice as long over one
# that puts a matched character back, and this runs on every repaint.
_BETWEEN = re.compile(
    "(?=[{cjk}])(?![{before}])(?<=[^{after}{space}])"
    "|(?<=[{cjk}])(?<![{after}])(?=[^{before}{space}])".format(
        cjk=_CJK, before=_NOT_BEFORE, after=_NOT_AFTER, space=_SPACE
    )
)

_TAG = re.compile(r"<(/?)([a-zA-Z][a-zA-Z0-9]*)[^>]*>")
_INLINE_TAGS = frozenset("a b code em i span strong".split())
_TABLE = re.compile(r'<div class="md-table[ "]')
# Stands in for an image, which a line may break either side of.
_OBJECT = "\ufffc"


def allow_breaks(html: str) -> str:
    """`html` with an invisible break wherever a line of it may end.

    Two characters either side of a tag are neighbours too: a list such as
    `` `a`、`b`、`c` `` has nowhere else to break. The break goes outside the
    elements, after the last one closed and before the first one opened, so
    that it never leaves an empty end of an inline code box on a line.

    A table is left as it is: `tables.py` has already cut its rows to the
    width of the preview, and a break in one would only undo the columns.
    """
    if _ANY_CJK.search(html) is None:
        return html
    out: List[str] = []
    # The character the next one follows, "" at the start of a block, and
    # where in `out` a break between the two goes.
    last, slot = "", 0
    # How many `div`s are open inside a table, itself included.
    table = 0

    def follow(first: str, final: str, piece: str) -> None:
        """Put `piece`, which starts and ends with these characters, on the
        line, with a break before it if there may be one."""
        nonlocal last, slot
        if last and _BETWEEN.search(last + first):
            out[slot] = BREAK
        out.append(piece)
        last, slot = final, len(out)
        out.append("")

    position = 0
    for match in _TAG.finditer(html):
        text = html[position : match.start()]
        position = match.end()
        tag = match.group(0)
        closing, name = match.groups()
        if table:
            out.append(text)
            out.append(tag)
            if name == "div":
                table += -1 if closing else 1
            continue
        if text:
            follow(text[0], text[-1], _BETWEEN.sub(BREAK, text))
        if name == "img":
            follow(_OBJECT, _OBJECT, tag)
            continue
        out.append(tag)
        if name not in _INLINE_TAGS:
            last = ""
            table = 1 if _TABLE.match(tag) else 0
        elif closing:
            slot = len(out)
            out.append("")
    text = html[position:]
    if text:
        follow(text[0], text[-1], _BETWEEN.sub(BREAK, text))
    return "".join(out)
