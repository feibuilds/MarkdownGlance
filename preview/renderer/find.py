"""Find text in a rendered preview.

The preview is one block phantom over an empty buffer (ADR 0001), so Sublime
Text's own Find searches nothing. This searches the text the phantom shows --
the body HTML with its tags taken off and its entities read -- marks every
match with a span, and estimates where each one sits as a fraction of the
document's height, which is all a surface can be scrolled by.

Text either side of an inline tag (`<em>`, `<code>`, a link, a highlighted
token) is one run, so a match may cross it and is marked a piece at a time.
Any other tag ends a run: a match never joins the last word of one paragraph
to the first of the next.
"""

import html
import re
from dataclasses import dataclass
from typing import List, Mapping, Sequence, Tuple

TAG = re.compile(r"<[^>]*>")
TAG_NAME = re.compile(r"</?\s*([A-Za-z][A-Za-z0-9]*)")
HEADING_ID = re.compile(r'<h[1-6]\b[^>]*\bid="([^"]*)"')
ENTITY = re.compile(r"&(?:#[0-9]+|#[xX][0-9A-Fa-f]+|[A-Za-z][A-Za-z0-9]*);")

INLINE_TAGS = frozenset(
    "a abbr b big cite code del em i ins kbd mark q s small span strong sub sup tt u var".split()
)
# Between two runs. No query contains it, so no match can cross it.
BOUNDARY = "\x00"

MARK = '<span class="mg-find">'
MARK_CURRENT = '<span class="mg-find mg-find-current">'
MARK_END = "</span>"


@dataclass(frozen=True)
class Matches:
    """Every match of one query in one body, in document order."""

    body_html: str
    query: str
    # Per match, the stretches of `body_html` it covers: one per text node.
    pieces: Tuple[Tuple[Tuple[int, int], ...], ...]
    # Per match, where it is as a fraction of the document's height.
    ratios: Tuple[float, ...]

    def __len__(self) -> int:
        return len(self.pieces)

    def mark(self, current: int) -> str:
        """The body with every match wrapped, `current` set apart."""
        inserts: List[Tuple[int, str]] = []
        for index, pieces in enumerate(self.pieces):
            opening = MARK_CURRENT if index == current else MARK
            for start, end in pieces:
                inserts.append((start, opening))
                inserts.append((end, MARK_END))
        if not inserts:
            return self.body_html
        # Stable on position: a piece's close comes before the next opening.
        inserts.sort(key=lambda item: item[0])
        out: List[str] = []
        last = 0
        for position, text in inserts:
            out.append(self.body_html[last:position])
            out.append(text)
            last = position
        out.append(self.body_html[last:])
        return "".join(out)

    def first_from(self, ratio: float) -> int:
        """The first match at or below `ratio`, or the first of all."""
        for index, value in enumerate(self.ratios):
            if value >= ratio:
                return index
        return 0


def _fold(text: str) -> str:
    """Lower-case `text` without changing its length, so offsets still hold."""
    lowered = text.lower()
    if len(lowered) == len(text):
        return lowered
    return "".join(
        character.lower() if len(character.lower()) == 1 else character
        for character in text
    )


def _normalise(text: str) -> str:
    # A no-break space looks like a space, and a newline in a paragraph is one.
    return text.replace(" ", " ").replace("\n", " ").replace("\t", " ")


class _Stream:
    """The text a body shows, and where each of its characters came from."""

    def __init__(self, body_html: str):
        self.parts: List[str] = []
        # (stream start, stream length, html start, html length, run)
        self.spans: List[Tuple[int, int, int, int, int]] = []
        self.headings: List[Tuple[int, str]] = []
        self.length = 0
        self._run = 0
        position = 0
        for tag in TAG.finditer(body_html):
            self._text(body_html, position, tag.start())
            self._tag(tag.group(0))
            position = tag.end()
        self._text(body_html, position, len(body_html))
        self.text = _fold("".join(self.parts))

    def _append(self, text: str, html_start: int, html_length: int) -> None:
        self.parts.append(text)
        self.spans.append(
            (self.length, len(text), html_start, html_length, self._run)
        )
        self.length += len(text)

    def _text(self, body_html: str, start: int, end: int) -> None:
        if start >= end:
            return
        position = start
        for entity in ENTITY.finditer(body_html, start, end):
            if entity.start() > position:
                plain = body_html[position:entity.start()]
                self._append(_normalise(plain), position, len(plain))
            read = _normalise(html.unescape(entity.group(0)))
            self._append(read, entity.start(), entity.end() - entity.start())
            position = entity.end()
        if position < end:
            plain = body_html[position:end]
            self._append(_normalise(plain), position, len(plain))

    def _tag(self, tag: str) -> None:
        heading = HEADING_ID.match(tag)
        if heading:
            self.headings.append((self.length, html.unescape(heading.group(1))))
        name = TAG_NAME.match(tag)
        if name is not None and name.group(1).lower() in INLINE_TAGS:
            return
        if self.parts and self.parts[-1] != BOUNDARY:
            self.parts.append(BOUNDARY)
            self.length += 1
        self._run += 1

    def html_pieces(self, start: int, end: int) -> Tuple[Tuple[int, int], ...]:
        """Where stream characters [start, end) are in the HTML, per text node.

        An entity is covered whole when any of it is, so a mark never cuts
        one in half.
        """
        pieces: List[List[int]] = []
        run = -1
        for s_start, s_length, h_start, h_length, span_run in self.spans:
            s_end = s_start + s_length
            if s_end <= start or s_start >= end:
                continue
            if s_length == h_length:
                piece_start = h_start + max(0, start - s_start)
                piece_end = h_start + min(s_length, end - s_start)
            else:
                piece_start, piece_end = h_start, h_start + h_length
            if pieces and span_run == run and pieces[-1][1] == piece_start:
                pieces[-1][1] = piece_end
            else:
                pieces.append([piece_start, piece_end])
            run = span_run
        return tuple((a, b) for a, b in pieces)


def _interpolator(stream: _Stream, anchors: Mapping[str, float]):
    """Map a stream offset to a height fraction through the known headings.

    Heading positions are already estimated (`structure.parse`), and
    navigation lands on them; going through them keeps a match between two
    headings between their positions on screen.
    """
    points = [(0, 0.0)]
    for offset, slug in stream.headings:
        ratio = anchors.get(slug)
        if ratio is None or offset <= points[-1][0] or ratio < points[-1][1]:
            continue
        points.append((offset, min(1.0, ratio)))
    end = max(stream.length, points[-1][0] + 1)
    points.append((end, 1.0))

    def ratio_of(offset: int) -> float:
        for (left, low), (right, high) in zip(points, points[1:]):
            if offset < right:
                return low + (high - low) * (offset - left) / (right - left)
        return 1.0

    return ratio_of


def locate(
    body_html: str, query: str, anchors: Mapping[str, float] = None
) -> Matches:
    """Every case-insensitive match of `query` in the text `body_html` shows.

    `anchors` is each heading's slug and estimated position, as navigation
    uses them.
    """
    needle = _fold(_normalise(query))
    if not needle.strip():
        return Matches(body_html, query, (), ())
    stream = _Stream(body_html)
    ratio_of = _interpolator(stream, anchors or {})
    pieces = []
    ratios = []
    start = stream.text.find(needle)
    while start >= 0:
        end = start + len(needle)
        found = stream.html_pieces(start, end)
        if found:
            pieces.append(found)
            ratios.append(ratio_of(start))
        start = stream.text.find(needle, end)
    return Matches(body_html, query, tuple(pieces), tuple(ratios))


def status(count: int, current: int, query: str) -> str:
    if not query.strip():
        return ""
    if not count:
        return 'Find in preview: no match for "{}"'.format(query)
    return 'Find in preview: {} of {} for "{}"'.format(current + 1, count, query)


def anchors_of(headings: Sequence) -> Mapping[str, float]:
    return {heading.slug: heading.position_ratio for heading in headings}
