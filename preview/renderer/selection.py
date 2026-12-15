"""Select and copy text in a rendered preview, a block at a time.

minihtml has no text selection, and a phantom reports nothing about the
pointer except a click on a link (ADR 0030). So the serialiser wraps the
inline content of every block -- a paragraph, a heading, a list item, a code
block, a table -- in a link that looks exactly like the text around it,
whose `href` is the block's index. A click on the text is then a click on
the block, and the preview can mark it and copy it.

A real link, an image and anything block-level inside a block are left out
of the wrapping: a link must still open, and minihtml cannot put a block in
a link. The text either side of one is wrapped separately, under the same
index, so the whole block is still one target.

What is copied is the text the block shows, worked out from the tree rather
than from the HTML: a code block exactly as written, a table as one line per
row with tabs between the cells, and everything else with its whitespace
collapsed the way minihtml collapses it.
"""

import re
from typing import Iterable, List, Optional, Sequence, Tuple

from ..domain.contracts import SelectableBlock
from .model import ElementNode, Node, TextNode

HREF_PREFIX = "select:"
LINK_CLASS = "mg-t"
SELECTED_CLASS = "mg-sel"
OPENING = '<a class="{}" href="{}{{}}">'.format(LINK_CLASS, HREF_PREFIX)
CLOSING = "</a>"

# Inline elements: inside a block, a run of these and text is one target.
INLINE_TAGS = frozenset(
    "a abbr b big br cite code del em i input ins kbd mark q s small span strong"
    " sub sup tt u var img".split()
)
# Inline, but never inside a target: a link opens, and an image is drawn by
# the serialiser as anything up to a block-level placeholder.
NOT_IN_A_RUN = frozenset(("a", "img"))
# Where the copied text of a table is kept, on its generated node.
COPY_ATTR = "data-copy"
# The kind of a table's block. A table is selected and copied whole, as its
# cells; it is never laid out as editor text (ADR 0032).
TABLE = "table"

_SPACE = re.compile(r"[ \t\r\n]+")
_SPACES = re.compile(r" {2,}")
_AROUND_BREAK = re.compile(r" ?\n ?")
_OPENING = re.compile(
    r'<a class="{}" href="{}(\d+)">'.format(LINK_CLASS, re.escape(HREF_PREFIX))
)


def is_inline(node: Node) -> bool:
    return isinstance(node, TextNode) or node.tag in INLINE_TAGS


def runnable(node: Node) -> bool:
    """Whether `node` can sit inside a target: text, or inline markup with no
    link, image or block anywhere in it."""
    if isinstance(node, TextNode):
        return True
    if node.tag not in INLINE_TAGS or node.tag in NOT_IN_A_RUN:
        return False
    if node.asset_key is not None:
        return False
    return all(runnable(child) for child in node.children)


def has_text(nodes: Iterable[Node]) -> bool:
    """Whether a run shows any text: one of only spaces is no target."""
    for node in nodes:
        if isinstance(node, TextNode):
            if node.text.strip():
                return True
        elif has_text(node.children):
            return True
    return False


def is_unit(node: ElementNode) -> bool:
    """A block selected and copied whole, whatever blocks it is made of."""
    if node.tag == "pre":
        return True
    return node.tag == "div" and "md-table" in node.attrs.get("class", "").split()


def is_item(node: ElementNode) -> bool:
    return node.tag == "li" or "mg-ordered-item" in node.attrs.get(
        "class", ""
    ).split()


def _raw_text(node: Node, pieces: List[str]) -> None:
    if isinstance(node, TextNode):
        pieces.append(node.text)
        return
    if node.tag == "br":
        pieces.append("\n")
        return
    for child in node.children:
        _raw_text(child, pieces)


def _inline_text(node: ElementNode, pieces: List[str]) -> None:
    """The text of `node` that is its own: nested blocks have theirs."""
    for child in node.children:
        if isinstance(child, TextNode):
            pieces.append(_SPACE.sub(" ", child.text))
        elif child.tag == "br":
            pieces.append("\n")
        elif child.tag == "img":
            # A formula drawn inline reads as its source; a picture as nothing,
            # as a browser copies it.
            if child.attrs.get("data-inline") and child.attrs.get("alt"):
                pieces.append("${}$".format(child.attrs["alt"]))
        elif child.tag in INLINE_TAGS:
            _inline_text(child, pieces)


def block_of(node: ElementNode) -> SelectableBlock:
    """What copying `node` puts on the clipboard."""
    copy = node.attrs.get(COPY_ATTR)
    if copy is not None:
        return SelectableBlock(copy, is_item(node), TABLE)
    pieces: List[str] = []
    if node.tag == "pre":
        _raw_text(node, pieces)
        # Indentation reaches the tree as no-break spaces, which minihtml keeps
        # and a plain space would not; code is pasted with plain ones.
        text = "".join(pieces).replace(" ", " ")
        return SelectableBlock(text.rstrip("\n"), False, "pre", _coloured_as(node))
    _inline_text(node, pieces)
    text = _SPACES.sub(" ", "".join(pieces))
    item = is_item(node)
    return SelectableBlock(
        _AROUND_BREAK.sub("\n", text).strip(), item, "li" if item else node.tag
    )


def _coloured_as(pre: ElementNode) -> str:
    """The language a code block is coloured as (ADR 0021), or "" if it
    is shown plain: highlighting off, or a language the editor does not
    know. Only a coloured block has the spans the highlighter made."""
    for code in pre.children:
        if isinstance(code, ElementNode) and code.tag == "code":
            classes = code.attrs.get("class", "").split()
            coloured = any(
                isinstance(child, ElementNode) and child.generated
                for child in code.children
            )
            return classes[0] if classes and coloured else ""
    return ""


def wrap(index: int, html: str) -> str:
    return "{}{}{}".format(OPENING.format(index), html, CLOSING)


def index_of(href: str) -> int:
    """The block a preview link names, or -1 when it names none."""
    if not href.startswith(HREF_PREFIX):
        return -1
    try:
        return int(href[len(HREF_PREFIX) :])
    except ValueError:
        return -1


def mark(body_html: str, selected: Iterable[int]) -> str:
    """The body with the targets of every selected block set apart."""
    chosen = frozenset(selected)
    if not chosen:
        return body_html

    def opening(match):
        if int(match.group(1)) not in chosen:
            return match.group(0)
        return '<a class="{} {}" href="{}{}">'.format(
            LINK_CLASS, SELECTED_CLASS, HREF_PREFIX, match.group(1)
        )

    return _OPENING.sub(opening, body_html)


def copy_text(blocks: Sequence[SelectableBlock], selected: Iterable[int]) -> str:
    """The selected blocks' text, in document order.

    Two list items follow each other on the next line; any other two blocks
    have a blank line between them, as they have space between them on screen.
    """
    out: List[str] = []
    previous = None
    for index in sorted(set(selected)):
        if not 0 <= index < len(blocks):
            continue
        block = blocks[index]
        if previous is not None:
            out.append("\n" if previous.item and block.item else "\n\n")
        out.append(block.text)
        previous = block
    return "".join(out)


# -- A block as editor text (ADR 0032) ---------------------------------------

# Elements with no closing tag, which an open-element stack must not wait for.
_VOID = frozenset("area base br col hr img input link meta source wbr".split())
_TAG = re.compile(r"<(/?)([a-zA-Z][a-zA-Z0-9]*)\b[^>]*?(/?)>")


def promotable(block: SelectableBlock) -> bool:
    """Whether a selected block is laid out as editor text, so that a drag
    selects characters in it. A table is copied whole, as its cells."""
    return block.kind != TABLE


def split(body_html: str, index: int) -> Optional[Tuple[str, str]]:
    """The body either side of block `index`, with the block taken out.

    The cut runs from the block's first target to the end of its last, so a
    real link or an image between them goes too: the editor text shows the
    block's copy text in their place. An element the cut leaves empty -- the
    `<p>` round a paragraph, a `<blockquote>` round that -- goes with it; any
    other element open at the cut is closed at the end of the first half and
    opened again, with the same attributes, at the start of the second, so
    that a list or a quote the block sat in still looks like one either side.
    None when the body has no such block.
    """
    opening = re.compile(
        r'<a class="{}(?: {})?" href="{}{}">'.format(
            LINK_CLASS, SELECTED_CLASS, re.escape(HREF_PREFIX), index
        )
    )
    first = opening.search(body_html)
    if first is None:
        return None
    last = first
    for last in opening.finditer(body_html, first.end()):
        pass
    end = body_html.find(CLOSING, last.end())
    if end < 0:
        return None
    start, end = first.start(), end + len(CLOSING)
    stack = _open_elements(body_html, start)
    while stack:
        name, open_start, open_end = stack[-1]
        if body_html[open_end:start].strip():
            break
        close = re.compile(r"\s*</{}\s*>".format(name)).match(body_html, end)
        if close is None:
            break
        start, end = open_start, close.end()
        stack.pop()
    above = body_html[:start] + "".join(
        "</{}>".format(name) for name, _, _ in reversed(stack)
    )
    below = "".join(body_html[s:e] for _, s, e in stack) + body_html[end:]
    return above, below


def _open_elements(html: str, upto: int) -> List[Tuple[str, int, int]]:
    """The elements open at `upto`, outermost first: name, and where the
    opening tag starts and ends."""
    stack: List[Tuple[str, int, int]] = []
    for match in _TAG.finditer(html, 0, upto):
        closing, name, self_closing = match.groups()
        name = name.lower()
        if name in _VOID or self_closing:
            continue
        if not closing:
            stack.append((name, match.start(), match.end()))
            continue
        for depth in range(len(stack) - 1, -1, -1):
            if stack[depth][0] == name:
                del stack[depth:]
                break
    return stack
