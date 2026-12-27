from html import escape

from ..domain.contracts import ThemeSnapshot
from .breaks import allow_breaks

# A table of contents or an outline is the only thing in a narrow group of its
# own, so the page margins `preview.css` gives a document are lost width there.
# The override lives here rather than in the stylesheet because it is `body` it
# has to reach, and no class can: each surface gets its own phantom, and so its
# own `<style>` block. `measure.PANEL_*_REM` mirrors these numbers.
PANEL_CSS = """
body { padding: 0.7rem 0.8rem; }
.table-of-contents { margin: 0; padding: 0.7rem 0.8rem; }
"""


# Text selected in the preview takes the editor's selection colour, which the
# scheme's palette does not carry as a variable; this is for a scheme that
# names none.
SELECTION_FALLBACK = "color(var(--accent) alpha(0.35))"

# `body { line-height }` in `resources/preview.css`.
BODY_LINE_REM = 1.55
# `body { font-family }` there, kept behind a `font_family` setting so that a
# name the host does not have falls back to the package's fonts, not minihtml's.
BODY_FONTS = '"Ubuntu", "DejaVu Sans", "Open Sans", sans-serif'


def root_font_px(zoom: float) -> int:
    """The px value of 1rem in the preview, which minihtml needs in px."""
    return round(max(0.5, min(3.0, zoom)) * 16)


def line_px(zoom: float) -> float:
    """The line height body text is given, which an arrow key scrolls by.

    minihtml sets lines a little closer than this -- 21.9 px of 24.8 at zoom 1,
    measured on build 4215 -- so an arrow moves a little over one line; see
    ADR 0020.
    """
    return BODY_LINE_REM * root_font_px(zoom)


def stylesheet(
    theme: ThemeSnapshot,
    zoom: float,
    base_css: str,
    panel: bool = False,
    font_family: str = "",
) -> str:
    """The `<style>` block a surface is painted with.

    `font_family` comes from the settings, already a validated CSS list. It
    follows `base_css` so that it wins over the stylesheet's `body` rule, and
    reaches only what inherits from `body`: code and tables name monospace
    fonts of their own, which their alignment depends on.
    """
    font = (
        "body {{ font-family: {}, {}; }}\n".format(font_family, BODY_FONTS)
        if font_family
        else ""
    )
    return """<style>
    html {{ font-size: {}px; }}
body {{ background-color: {}; color: {}; }}
a {{ color: {}; }}
{}{}a.mg-sel {{ background-color: {}; }}
{}
</style>""".format(
        root_font_px(zoom),
        escape(theme.background),
        escape(theme.foreground),
        escape(theme.accent),
        base_css,
        font,
        escape(theme.selection) if theme.selection else SELECTION_FALLBACK,
        PANEL_CSS if panel else "",
    )


def represent(
    body_html: str,
    theme: ThemeSnapshot,
    zoom: float,
    base_css: str,
    panel: bool = False,
    font_family: str = "",
) -> str:
    return "{}\n{}".format(
        stylesheet(theme, zoom, base_css, panel, font_family), allow_breaks(body_html)
    )
