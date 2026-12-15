"""The one preview surface a window has.

A `PreviewSession` is a *document*: its render generations, its parsed
document, its assets, its theme. A stage is the *pane* those documents are
shown in -- one per window, holding the surface, which document is on it, and
everything that belongs to the viewport rather than to any document: the mode,
the zoom, the table budget measured from its width, and where each document
was scrolled to when it was last on screen.

Keeping them apart is what lets a window hold ten Markdown files and one
preview tab. It also puts the fields that were always per-pane in the right
place: with a surface each, zoom was per document and jumped when you switched,
and a window resize asked every session to re-render for a width only one of
them was being measured at.
"""

from dataclasses import dataclass, field
from typing import Dict, FrozenSet, Optional, Tuple

from ..domain.contracts import PreviewMode
from .ports import SurfaceHandle


@dataclass
class FindState:
    """A Find in preview in progress: which document, what, which match."""

    session_id: str
    query: str
    current: int = 0
    # `find.Matches` for the body last painted, so a step does not search again.
    matches: object = None


@dataclass(frozen=True)
class SelectionState:
    """Blocks selected in the preview, by the index their links carry.

    `count` is how many blocks the document had when they were chosen: an
    index means the same block only while the count holds, so a render that
    adds or takes one away drops the selection.
    """

    session_id: str
    blocks: FrozenSet[int]
    # Where a Shift-click extends from: the block clicked before it.
    anchor: int
    count: int
    # The one selected block is laid out as editor text, so that a drag
    # selects characters in it (ADR 0032).
    live: bool = False


@dataclass
class PreviewStage:
    id: str
    window_id: int
    surface: Optional[SurfaceHandle] = None
    # The session whose document is painted on the surface right now.
    showing: Optional[str] = None
    mode: PreviewMode = PreviewMode.SIDE_BY_SIDE
    zoom: float = 1.0
    table_budget: Optional[Tuple[int, int]] = None
    # Where each document was scrolled to, as a fraction of its own height:
    # the surface is one viewport, and a document put back at the pixel it
    # left would be in the wrong place after a divider drag or a zoom.
    scroll: Dict[str, float] = field(default_factory=dict)
    # Find in preview, while its panel is open; None otherwise.
    find: Optional["FindState"] = None
    # The last thing looked for, to fill the panel with next time.
    last_query: str = ""
    # Blocks selected by clicking the preview; None when there are none.
    selection: Optional[SelectionState] = None

    def is_showing(self, session_id: str) -> bool:
        return self.showing is not None and self.showing == session_id
