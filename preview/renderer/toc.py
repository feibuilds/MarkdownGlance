import json
from html import escape
from typing import Optional, Sequence, Tuple

from ..domain.contracts import Heading


def toc_required(
    markdown_length: int,
    headings: Sequence[Heading],
    minimum_length: int,
    minimum_headings: int,
) -> bool:
    return markdown_length >= minimum_length and len(headings) >= minimum_headings


def build_toc(
    headings: Sequence[Heading], action_token: str, active_slug: Optional[str] = None
) -> str:
    entries = []
    active = next(
        (heading for heading in headings if heading.slug == active_slug), None
    )
    ancestor_ordinals = set()
    if active is not None:
        next_level = active.level - 1
        for heading in reversed(headings[: active.ordinal]):
            if next_level < 2:
                break
            if heading.level == next_level:
                ancestor_ordinals.add(heading.ordinal)
                next_level -= 1
    for heading in headings:
        classes = ["table-of-contents-level-{}".format(heading.level)]
        if heading.slug == active_slug:
            classes.append("table-of-contents-active")
        elif heading.ordinal in ancestor_ordinals:
            classes.append("table-of-contents-ancestor")
        args = json.dumps(
            {"token": action_token, "slug": heading.slug}, separators=(",", ":")
        )
        entries.append(
            '<div class="{}"><a href="{}">{}</a></div>'.format(
                " ".join(classes),
                escape("subl:mdglance_navigate {}".format(args), quote=True),
                escape(heading.text, quote=True),
            )
        )
    toc_class = "table-of-contents"
    if active_slug:
        toc_class += " table-of-contents-has-active"
    return '<div class="{}">{}</div>'.format(toc_class, "".join(entries))


# One step of depth in a quick panel entry. The panel's font is proportional,
# where three ordinary spaces are too narrow a step to read as depth; a figure
# space is as wide as a digit.
INDENT = "\u2007" * 3


def heading_labels(headings: Sequence[Heading]) -> Tuple[str, ...]:
    """One quick panel entry per heading, indented by its depth.

    Depth is counted from the shallowest heading the document has, so a
    document whose top level is `##` is not indented one step throughout.
    """
    if not headings:
        return ()
    top = min(heading.level for heading in headings)
    return tuple(
        INDENT * (heading.level - top) + (heading.text or "(untitled)")
        for heading in headings
    )


# Where `PhantomViewBackend.navigate` puts a heading: this far down the
# viewport, as a fraction of its height.
READING_OFFSET = 0.1

# A heading navigated to lands on the reading line give or take a pixel's
# rounding; this much of the document either side still counts as on it.
READING_SLACK = 0.002


def reading_heading(
    headings: Sequence[Heading],
    top: float,
    bottom: float,
    active_slug: Optional[str] = None,
) -> int:
    """The index of the heading whose section the reader is looking at.

    `top` and `bottom` are the viewport's edges as fractions of the document's
    height. The answer is the last heading at or above the reading line, which
    is where navigating to a heading puts it -- unless the heading last
    navigated to is on screen. A section near the end cannot be scrolled up to
    the reading line, so going to it leaves the line inside an earlier one;
    the reader is still looking at the section they asked for.
    """
    if not headings:
        return 0
    for index, heading in enumerate(headings):
        if heading.slug == active_slug and top <= heading.position_ratio <= bottom:
            return index
    line = top + (bottom - top) * READING_OFFSET + READING_SLACK
    found = 0
    for index, heading in enumerate(headings):
        if heading.position_ratio <= line:
            found = index
    return found
