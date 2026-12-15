import re
import time
from typing import Callable, Dict, Optional, Tuple

import sublime

from ..application.ports import NavigationCapability, SurfaceHandle
from ..domain.contracts import ThemeSnapshot
from ..renderer.stylesheet import root_font_px as root_px

# Every link on a surface runs this command (ADR 0031).
LINK_COMMAND = "mdglance_link"
OWNER_KEY = "mdglance.session"
ROLE_KEY = "mdglance.role"
CHROME_SUPPRESSION = {
    "gutter": False,
    "line_numbers": False,
    "fold_buttons": False,
    "draw_indent_guides": False,
    "highlight_line": False,
    "caret_extra_width": 0,
    "caret_style": "solid",
    "scroll_past_end": False,
    "word_wrap": True,
    "rulers": [],
    "draw_white_space": "none",
    # Editor text appears while a block is selected (ADR 0032), and the
    # reader's spell checking would underline it.
    "spell_check": False,
    "is_widget": True,
}

# -- A block laid out as editor text (ADR 0032) -------------------------------

# Per kind of block, from resources/preview.css: font size and line height in
# rem, and the space kept above and below it in rem, its margins and padding.
LIVE_LOOK = {
    "p": (1.0, 1.55, 0.0, 0.9),
    "li": (1.0, 1.55, 0.2, 0.2),
    "h1": (1.8, 2.2, 0.25, 1.1),
    "h2": (1.45, 1.8, 1.4, 1.0),
    "h3": (1.2, 1.5, 1.4, 0.65),
    "h4": (1.0, 1.3, 1.4, 0.65),
    "h5": (1.0, 1.3, 1.4, 0.65),
    "h6": (1.0, 1.3, 1.4, 0.65),
    "pre": (1.0, 1.45, 1.85, 1.85),
}
# The body's side padding, which the editor text gets as its margin, and its
# top padding, which takes up the first line's change of height.
BODY_SIDE_REM = 1.5
BODY_TOP_REM = 1.2
# The face body text is drawn in. A view takes one face, not a list, so this
# is the one a stock system has; minihtml falls back through preview.css.
# On Windows that is its `sans-serif`, which is Arial, not Segoe UI.
LIVE_FONT = {"linux": "Ubuntu", "osx": "Helvetica Neue", "windows": "Arial"}
# `font_size` is in points; minihtml's px are 1/96 inch, except on macOS,
# where both count the same units.
POINTS_PER_PX = {"linux": 0.75, "windows": 0.75, "osx": 1.0}
# The syntax a surface has, and goes back to when no block is live.
PLAIN_TEXT = "Packages/Text/Plain text.tmLanguage"
# What laying a block out as editor text sets on the view, to be erased.
LIVE_SETTINGS = (
    "font_face",
    "font_size",
    "line_padding_top",
    "line_padding_bottom",
    "margin",
    "copy_with_empty_selection",
    "drag_text",
    "wrap_width",
)


def _syntax_path(view) -> str:
    syntax = view.syntax()
    return syntax.path if syntax is not None else PLAIN_TEXT


def _assign(view, path: str) -> None:
    if _syntax_path(view) != path:
        view.assign_syntax(path)


def _restyle(html: str, rules: str) -> str:
    """A half of the document as a phantom beside editor text: no left
    padding, which is the view's margin now, and `rules` for the sides that
    meet the text. The margin moves a phantom's left edge only, so the right
    padding stays (measured, ADR 0032)."""
    return html.replace("</style>", "body {{ padding-left: 0; {} }}\n</style>".format(rules), 1)


def command_links(html: str) -> str:
    """Every link in `html` as a `subl:` link to `mdglance_link`.

    A phantom with an `on_navigate` callback hands it the href and nothing
    else. A phantom without one runs a `subl:` link's command itself, and a
    command that wants the event is told which modifier keys were held and
    where the click was (ADR 0031). The href travels as the command's
    argument, so what a link does is decided where it always was.

    The argument is JSON inside an attribute. The href is attribute-escaped
    already, so the JSON is written straight from it: a `"` is there as
    `&quot;` and becomes `\\&quot;`, a backslash is doubled, and `&amp;`,
    `&lt;` and `&gt;` stay as they are. This runs on every repaint, on the UI
    thread, over thousands of links, so the hrefs that need neither change
    are rewritten by a template with no Python call per link: 3 to 5 ms on
    the 100 KB benchmark, against 15 to 20 ms through `json.dumps`.
    """
    return _OTHER_HREF.sub(_PLAIN_LINK, _QUOTED_HREF.sub(_quoted_link, html))


def _quoted_link(match) -> str:
    body = match.group(1).replace("\\", "\\\\").replace("&quot;", "\\&quot;")
    return _LINK_HEAD + body + _LINK_TAIL


_LINK_HEAD = 'href="subl:' + LINK_COMMAND + ' {&quot;href&quot;:&quot;'
_LINK_TAIL = '&quot;}"'
_QUOTED_HREF = re.compile(r'href="([^"]*(?:&quot;|\\)[^"]*)"')
# Every href the first pass did not rewrite.
_OTHER_HREF = re.compile(r'href="(?!subl:' + LINK_COMMAND + r' )([^"]*)"')
_PLAIN_LINK = _LINK_HEAD.replace("\\", "\\\\") + r"\1" + _LINK_TAIL


def scroll_target(
    top: float, viewport: float, extent: float, by: str, forward: bool, line: float
) -> float:
    """Where one press of a navigation key puts the top of the viewport.

    `by` is `lines` for an arrow key, `pages` for Page Up and Page Down, and
    `document` for Home and End. A page keeps one line of the last one on
    screen, so the eye has somewhere to land.
    """
    bottom = max(0.0, extent - viewport)
    if by == "document":
        return bottom if forward else 0.0
    step = line if by == "lines" else max(line, viewport - line)
    return max(0.0, min(bottom, top + step if forward else top - step))


class PhantomViewBackend:
    name = "phantom_view"
    navigation = NavigationCapability.PROGRAMMATIC

    def __init__(
        self,
        on_paint: Optional[Callable[[SurfaceHandle, int, float, bool], None]] = None,
        syntax_for: Optional[Callable[[str], Optional[str]]] = None,
    ):
        self._phantoms: Dict[int, object] = {}
        self._ratios: Dict[int, Dict[str, float]] = {}
        # What each surface shows, before its links become command links.
        # `PhantomSet.update` keys a phantom on (region, content, layout,
        # on_navigate) and lays it out again when that changes, so a repaint
        # of the same HTML is skipped here before it costs a minihtml layout.
        # A phantom has no on_navigate: Sublime runs the link's command.
        self._html: Dict[int, str] = {}
        # A surface showing a block as editor text: what it was painted with,
        # and the view's margin before (ADR 0032).
        self._live: Dict[int, Dict[str, object]] = {}
        # Told about every repaint: the surface, the size of the HTML, how long
        # the phantom set took, and whether the paint was skipped as unchanged.
        # This is the only place the cost of a minihtml layout is visible from
        # Python, and it is the number to look at before optimising further.
        self._on_paint = on_paint or (
            lambda handle, size, elapsed_ms, skipped: None
        )
        # The syntax a fence's language was coloured with, for a code block
        # laid out as editor text; None when there is none to give it.
        self._syntax_for = syntax_for or (lambda language: None)

    def create(self, window, group: int, title: str, session_id: str) -> SurfaceHandle:
        view = window.new_file()
        window.set_view_index(view, group, len(window.views_in_group(group)))
        view.set_scratch(True)
        view.set_read_only(True)
        view.set_name(title)
        settings = view.settings()
        settings.set(OWNER_KEY, session_id)
        settings.set(ROLE_KEY, "preview")
        for key, value in CHROME_SUPPRESSION.items():
            settings.set(key, value)
        self._phantoms[view.id()] = sublime.PhantomSet(view, "mdglance")
        return SurfaceHandle(self.name, view.id(), window.id())

    def viewport_width(self, handle: SurfaceHandle) -> float:
        view = self._view(handle)
        return float(view.viewport_extent()[0]) if view is not None else 0.0

    def apply_theme(self, handle: SurfaceHandle, theme: ThemeSnapshot) -> None:
        """Put the source's colour scheme on the surface.

        A phantom resolves `var(--background)`, `var(--bluish)` and the rest
        against the colour scheme of the view it sits in, and so does the strip
        of view around it. A surface is a plain scratch file, so it inherits
        the global scheme -- which is the wrong one for a Markdown source that
        MarkdownEditing has given a scheme of its own.
        """
        view = self._view(handle)
        if view is None:
            return
        settings = view.settings()
        for key, value in theme.scheme:
            # Setting a value Sublime already holds still costs a re-resolve of
            # the scheme, and this runs on every repaint.
            if settings.get(key) != value:
                settings.set(key, value)

    def set_role(self, handle: SurfaceHandle, role: str) -> None:
        view = self._view(handle)
        if view is not None:
            view.settings().set(ROLE_KEY, role)

    def update(self, handle: SurfaceHandle, html: str) -> None:
        view = self._view(handle)
        if view is None:
            return
        shift = self._leave_live(handle, view)
        if self._html.get(handle.id) == html:
            # Nothing changed. Repaints arrive from the viewport poll, from a
            # theme re-read on focus and from every table-of-contents render,
            # and each one would otherwise cost a full minihtml layout.
            self._on_paint(handle, len(html), 0.0, True)
            return
        phantom_set = self._phantom_set(handle, view)
        started = time.perf_counter()
        phantom_set.update(
            [
                sublime.Phantom(
                    sublime.Region(0), command_links(html), sublime.LAYOUT_BLOCK
                )
            ]
        )
        elapsed_ms = (time.perf_counter() - started) * 1000.0
        self._shift(view, shift)
        self._html[handle.id] = html
        self._on_paint(handle, len(html), elapsed_ms, False)

    def update_live(
        self,
        handle: SurfaceHandle,
        above: str,
        below: str,
        text: str,
        kind: str,
        zoom: float,
        language: str = "",
    ) -> None:
        """Lay one block out as editor text, between the rest of the document
        above and below it (ADR 0032).

        The buffer becomes an empty first line and then `text`. One block
        phantom sits under the empty line and one under the text, so the text
        lies in the document where the block was. A drag in it is Sublime's
        own selection, at the character, and Copy is Sublime's own copy.
        """
        view = self._view(handle)
        if view is None:
            return
        key = (above, below, text, kind, zoom, language)
        state = self._live.get(handle.id)
        if state is not None and state["key"] == key:
            self._on_paint(handle, len(above) + len(below), 0.0, True)
            return
        started = time.perf_counter()
        settings = view.settings()
        if state is None:
            state = self._live[handle.id] = {
                "margin": settings.get("margin", 4),
                "line": view.line_height(),
                "excess": 0.0,
                "syntax": _syntax_path(view),
            }
        # Code in the syntax it was coloured with, before the font settings:
        # the syntax's own settings may change the font, and with it the
        # line height measured below.
        syntax = self._syntax_for(language) if kind == "pre" and language else None
        _assign(view, syntax or state["syntax"])
        margin = state["margin"]
        font_rem, line_rem, space_above, space_below = LIVE_LOOK.get(kind, LIVE_LOOK["p"])
        px = root_px(zoom)
        # The margin moves the phantoms too, so it can only be the body's own
        # padding: a code block's text cannot be inset into its box.
        indent = round(BODY_SIDE_REM * px)
        if kind == "pre":
            settings.erase("font_face")
        else:
            settings.set("font_face", LIVE_FONT.get(sublime.platform(), "Ubuntu"))
        settings.set("font_size", font_rem * px * POINTS_PER_PX.get(sublime.platform(), 0.75))
        settings.set("line_padding_top", 0)
        settings.set("line_padding_bottom", 0)
        # minihtml adds only half of what a CSS line height has over the
        # font's own: 1.55rem at 16 px draws lines 22 px apart, not 25.
        spare = round(max(0.0, line_rem * px - view.line_height()) / 2)
        settings.set("line_padding_top", spare // 2)
        settings.set("line_padding_bottom", spare - spare // 2)
        settings.set("margin", margin + indent)
        settings.set("copy_with_empty_selection", False)
        # A press inside the selection starts a new one, not a drag of the text.
        settings.set("drag_text", False)
        # Wrap at the window's edge, not at a column the user's preferences
        # may set: `wrap_width` narrows the phantoms as well as the text, and
        # the halves would wrap differently from the document. So the text
        # runs on into the body's right padding (ADR 0032).
        settings.set("wrap_width", 0)
        if state.get("text") != text:
            view.run_command("mdglance_set_text", {"text": "\n" + text})
            view.sel().clear()
            view.sel().add(sublime.Region(1, view.size()))
        # The empty first line is above everything, and its height is now the
        # text's. The top padding gives the difference back, so nothing on
        # screen moves; what it cannot give, the viewport does.
        grown = view.line_height() - state["line"]
        top = BODY_TOP_REM * px
        padding_top = max(0.0, top - grown)
        excess = grown - (top - padding_top)
        phantom_set = self._phantom_set(handle, view)
        phantom_set.update(
            [
                sublime.Phantom(
                    sublime.Region(0),
                    command_links(
                        _restyle(
                            above,
                            "padding-top: {:.1f}px; padding-bottom: {}rem;".format(
                                padding_top, space_above
                            ),
                        )
                    ),
                    sublime.LAYOUT_BLOCK,
                ),
                sublime.Phantom(
                    sublime.Region(view.size()),
                    command_links(_restyle(below, "padding-top: {}rem;".format(space_below))),
                    sublime.LAYOUT_BLOCK,
                ),
            ]
        )
        self._shift(view, excess - state["excess"])
        state.update(key=key, text=text, excess=excess)
        self._html.pop(handle.id, None)
        self._on_paint(
            handle, len(above) + len(below), (time.perf_counter() - started) * 1000.0, False
        )

    def _leave_live(self, handle: SurfaceHandle, view) -> float:
        """Empty the buffer and put the editor's own settings back; how far
        the viewport has to move for nothing on screen to."""
        state = self._live.pop(handle.id, None)
        if state is None:
            return 0.0
        view.run_command("mdglance_set_text", {"text": ""})
        _assign(view, state["syntax"])
        settings = view.settings()
        for key in LIVE_SETTINGS:
            settings.erase(key)
        return -state["excess"]

    def _shift(self, view, by: float) -> None:
        if by:
            x, y = view.viewport_position()
            view.set_viewport_position((x, max(0.0, y + by)), False)

    def _phantom_set(self, handle: SurfaceHandle, view):
        phantom_set = self._phantoms.get(handle.id)
        if phantom_set is None:
            phantom_set = sublime.PhantomSet(view, "mdglance")
            self._phantoms[handle.id] = phantom_set
        return phantom_set

    def set_heading_ratios(
        self, handle: SurfaceHandle, ratios: Dict[str, float]
    ) -> None:
        self._ratios[handle.id] = dict(ratios)

    def navigate(self, handle: SurfaceHandle, slug: str) -> bool:
        view = self._view(handle)
        ratio = self._ratios.get(handle.id, {}).get(slug)
        if view is None or ratio is None:
            return False
        document_height = view.layout_extent()[1]
        viewport_height = view.viewport_extent()[1]
        y = max(0.0, document_height * ratio - viewport_height * 0.1)
        view.set_viewport_position((0.0, y), True)
        return True

    def scroll(
        self, handle: SurfaceHandle, by: str, forward: bool, line: float
    ) -> None:
        """Move the viewport for a navigation key.

        A surface is an empty buffer under one block phantom, so Sublime's own
        `move` and `move_to` have no text to take the caret through and the
        keys did nothing at all. An arrow is not animated, so that a held key
        keeps up with its own repeat.
        """
        view = self._view(handle)
        if view is None:
            return
        x, top = view.viewport_position()
        y = scroll_target(
            top, view.viewport_extent()[1], view.layout_extent()[1], by, forward, line
        )
        view.set_viewport_position((x, y), by != "lines")

    def scroll_ratio(self, handle: SurfaceHandle) -> float:
        """Where the surface is scrolled to, as a fraction of its own height.

        A fraction rather than a pixel because the document that comes back to
        this surface will have been laid out again at whatever width and zoom
        the pane has by then; the pixel would put it somewhere else. It is the
        same reason `navigate` works in ratios.
        """
        view = self._view(handle)
        if view is None:
            return 0.0
        height = view.layout_extent()[1]
        return view.viewport_position()[1] / height if height else 0.0

    def viewport_ratios(self, handle: SurfaceHandle) -> Tuple[float, float]:
        """The viewport's top and bottom edges as fractions of the document.

        The fractions heading positions are recorded in, so the two can be
        compared without knowing how the document was laid out.
        """
        view = self._view(handle)
        if view is None:
            return (0.0, 0.0)
        height = view.layout_extent()[1]
        if not height:
            return (0.0, 0.0)
        top = view.viewport_position()[1]
        return (top / height, (top + view.viewport_extent()[1]) / height)

    def scroll_to_ratio(self, handle: SurfaceHandle, ratio: float) -> None:
        """Put the viewport back where `scroll_ratio` read it, now.

        For a document that is already laid out; `restore_scroll` is the one
        for a document that has just been painted.
        """
        view = self._view(handle)
        if view is None:
            return
        height = view.layout_extent()[1]
        view.set_viewport_position((0.0, height * max(0.0, ratio)), True)

    def restore_scroll(self, handle: SurfaceHandle, ratio: float) -> None:
        """Put a document back where it was, once minihtml has laid it out.

        There is no "layout finished" event, and `layout_extent` straight after
        `PhantomSet.update` can still describe the phantom that was there
        before, so the read has to happen on a later tick. The document appears
        at the top for that one frame.
        """
        if ratio <= 0.0:
            return

        def restore() -> None:
            view = self._view(handle)
            if view is None:
                return
            height = view.layout_extent()[1]
            if height:
                view.set_viewport_position((0.0, height * ratio), False)

        sublime.set_timeout(restore, 0)

    def move(self, handle: SurfaceHandle, group: int) -> None:
        window, view = self._window_view(handle)
        if view is not None:
            window.set_view_index(view, group, len(window.views_in_group(group)))

    def focus(self, handle: SurfaceHandle) -> None:
        _, view = self._window_view(handle)
        if view is not None:
            view.window().focus_view(view)

    def close(self, handle: SurfaceHandle) -> None:
        view = self._view(handle)
        self._phantoms.pop(handle.id, None)
        self._ratios.pop(handle.id, None)
        self._html.pop(handle.id, None)
        self._live.pop(handle.id, None)
        if view is not None:
            view.settings().erase(OWNER_KEY)
            view.settings().erase(ROLE_KEY)
            view.close()

    def is_alive(self, handle: SurfaceHandle) -> bool:
        return self._view(handle) is not None

    def group_of(self, handle: SurfaceHandle):
        window, view = self._window_view(handle)
        return window.get_view_index(view)[0] if view is not None else None

    def set_title(self, handle: SurfaceHandle, title: str) -> None:
        view = self._view(handle)
        if view is not None:
            view.set_name(title)

    def live_handles(self, window):
        return [
            SurfaceHandle(self.name, view.id(), window.id())
            for view in window.views()
            if view.settings().has(OWNER_KEY)
        ]

    def owner_of(self, sheet_or_view):
        if sheet_or_view is None:
            return None
        view = sheet_or_view.view() if hasattr(sheet_or_view, "view") else sheet_or_view
        return view.settings().get(OWNER_KEY) if view is not None else None

    def role_of(self, sheet_or_view):
        if sheet_or_view is None:
            return None
        view = sheet_or_view.view() if hasattr(sheet_or_view, "view") else sheet_or_view
        return view.settings().get(ROLE_KEY) if view is not None else None

    def _window(self, window_id: int):
        return next(
            (window for window in sublime.windows() if window.id() == window_id), None
        )

    def _view(self, handle: SurfaceHandle):
        window = self._window(handle.window_id)
        return (
            next((view for view in window.views() if view.id() == handle.id), None)
            if window is not None
            else None
        )

    def _window_view(self, handle: SurfaceHandle):
        window = self._window(handle.window_id)
        return window, self._view(handle)
