from dataclasses import dataclass
from enum import Enum
from hashlib import sha256
from os.path import basename
from typing import Optional, Tuple, Union
from urllib.parse import urlsplit


class PreviewMode(Enum):
    SIDE_BY_SIDE = "side_by_side"
    FULL_SCREEN = "full_screen"


class AssetKind(Enum):
    LOCAL_IMAGE = "local_image"
    REMOTE_IMAGE = "remote_image"
    MERMAID = "mermaid"
    MATH = "math"


# The scheme of a Mermaid locator drawn by a renderer on this machine rather
# than fetched from `mermaid_server` (ADR 0023). It is never a URL anything
# opens: the locator only carries the diagram and its appearance to the job
# that runs the renderer, and keeps the cache key apart from the server's.
LOCAL_MERMAID_SCHEME = "mermaid-local"


def is_local_mermaid(key: "AssetKey") -> bool:
    return key.kind == AssetKind.MERMAID and key.locator.startswith(
        LOCAL_MERMAID_SCHEME + ":"
    )


@dataclass(frozen=True)
class AssetKey:
    kind: AssetKind
    locator: str

    @property
    def safe_label(self) -> str:
        digest = sha256(self.locator.encode("utf-8", "surrogatepass")).hexdigest()[:8]
        if self.kind == AssetKind.LOCAL_IMAGE:
            identity = basename(self.locator) or "local"
        elif is_local_mermaid(self):
            identity = "local"
        else:
            identity = urlsplit(self.locator).hostname or "remote"
        return "{}:{}:{}".format(self.kind.value, identity, digest)


@dataclass(frozen=True)
class ThemeSnapshot:
    """The source view's palette, and the colour scheme it came from.

    `scheme` is the `(key, value)` pairs a surface has to mirror to resolve the
    same palette itself: minihtml reads `var(--background)` and the rest from
    the colour scheme of the view a phantom sits in, not from the source. A
    Markdown file often carries its own scheme -- MarkdownEditing writes one
    into `Markdown.sublime-settings`, and it wins over the global one -- so a
    surface left on the defaults would follow a different scheme entirely.

    `syntax` is the source's Markdown syntax. Fenced code is tokenised by the
    same one, so a language is recognised and coloured the way the editor
    shows it inside the source.
    """

    background: str = "#ffffff"
    foreground: str = "#222222"
    is_dark: bool = False
    accent: str = "#4f8cc9"
    scheme: Tuple[Tuple[str, str], ...] = ()
    syntax: str = ""
    # The editor's selection colour, which text selected in the preview takes.
    # Empty when the scheme gives none.
    selection: str = ""


@dataclass(frozen=True)
class RenderSettings:
    update_delay_ms: int = 100
    enable_mermaid: bool = False
    mermaid_server: str = "https://mermaid.ink"
    mermaid_renderer_path: str = ""
    mermaid_timeout_seconds: float = 10.0
    mermaid_look: str = "classic"
    enable_math: bool = False
    math_server: str = "https://latex.codecogs.com"
    allow_insecure_remote_images: bool = False
    remote_timeout_seconds: float = 15.0
    enable_svg: bool = True
    svg_renderer_path: str = ""
    svg_timeout_seconds: float = 10.0
    remote_max_bytes: int = 10 * 1024 * 1024
    remote_max_dimension: int = 4096
    table_max_columns: int = 200
    enable_syntax_highlighting: bool = True
    enable_toc: bool = False
    toc_minimum_length: int = 1200
    toc_minimum_headings: int = 3
    auto_width: bool = True
    # A CSS font-family list for body text, "" for the stylesheet's own.
    font_family: str = ""
    # A colour scheme for the preview and the contents panel, "" for the
    # source's own. Known to exist: the adapter drops a name Sublime cannot find.
    color_scheme: str = ""
    # Open the preview by itself for a Markdown file brought to the front:
    # "off", "side_by_side" or "full_screen". See ADR 0026.
    auto_open_preview: str = "off"
    debug_logging: bool = False


@dataclass(frozen=True)
class RenderRequest:
    session_id: str
    generation: int
    markdown: str
    base_path: Optional[str]
    zoom: float
    settings: RenderSettings
    theme: ThemeSnapshot
    action_token: str = ""
    # Preview width in px, 0.0 when it cannot be measured yet.
    viewport_width: float = 0.0


@dataclass(frozen=True)
class Heading:
    level: int
    text: str
    slug: str
    ordinal: int
    position_ratio: float


@dataclass(frozen=True)
class SourceHeading:
    """A heading located in the Markdown source, before any rendering."""

    level: int
    text: str
    ordinal: int
    line: int


class DiagnosticStage(Enum):
    PARSE = "parse"
    STRUCTURE = "structure"
    ASSET = "asset"
    SERIALISE = "serialise"


@dataclass(frozen=True)
class RenderDiagnostic:
    stage: DiagnosticStage
    message: str


@dataclass(frozen=True)
class FetchedAsset:
    data_uri: str
    width: int
    height: int
    response_bytes: int
    cache_cost_bytes: int
    effective_scheme: str
    fetched_revision: int
    # How many image pixels one shown pixel was drawn from. Above one for an
    # SVG drawn by the local renderer, so that the serialiser shows it at the
    # size the document asked for and keeps the detail for a high-DPI screen.
    pixel_scale: float = 1.0
    # Drawn from an SVG by the local renderer rather than decoded as it
    # arrived, so that turning that renderer off puts the placeholder back.
    from_svg: bool = False


class AssetStatus(Enum):
    LOADING = "loading"
    UNAVAILABLE = "unavailable"
    UNSUPPORTED_FORMAT = "unsupported_format"
    SVG_RENDERER_MISSING = "svg_renderer_missing"
    RENDER_FAILED = "render_failed"
    MERMAID_RENDERER_MISSING = "mermaid_renderer_missing"
    DIAGRAM_FAILED = "diagram_failed"
    BLOCKED = "blocked"
    TOO_LARGE = "too_large"
    TIMEOUT = "timeout"


@dataclass(frozen=True)
class Ready:
    asset: FetchedAsset


@dataclass(frozen=True)
class Pending:
    pass


@dataclass(frozen=True)
class Failed:
    status: AssetStatus


AssetResult = Union[Ready, Pending, Failed]


@dataclass(frozen=True)
class SelectableBlock:
    """A block a click in the preview selects, and the text it copies as."""

    text: str
    # A list item: two of them copy one per line, not a paragraph apart.
    item: bool = False
    # What it is, for laying it out as editor text while it is selected
    # (ADR 0032): its tag, `li` for any list item, `table` for a table.
    kind: str = "p"
    # The language a code block is shown coloured as, which the editor text
    # takes as its syntax; empty for one shown plain, and for other blocks.
    language: str = ""


@dataclass(frozen=True)
class PreviewDocument:
    generation: int
    body_html: str
    headings: Tuple[Heading, ...]
    asset_dependencies: Tuple[AssetKey, ...]
    pending_assets: Tuple[AssetKey, ...]
    links: Tuple[str, ...]
    diagnostics: Tuple[RenderDiagnostic, ...] = ()
    # Fenced code carries colours from the theme it was rendered under, so a
    # new theme needs a render, not just a repaint.
    highlighted: bool = False
    # Every block a click can select, by the index its links carry (ADR 0030).
    blocks: Tuple[SelectableBlock, ...] = ()
