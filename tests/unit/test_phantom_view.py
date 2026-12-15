"""The phantom backend, against a stub of the sliver of the Sublime API it uses.

`PhantomSet.update` identifies a phantom by the tuple
`(region, content, layout, on_navigate)`, and adds back -- lays out again --
any phantom whose tuple changed: on a 69 KB document that is ~180 KB of HTML
re-parsed for nothing. These tests pin what stops it: no callback that could
differ between paints, and no call at all when the HTML has not changed. And
every link is a command link, which is how a click reaches the package with
its modifier keys (ADR 0031).
"""

import html as htmllib
import json
import re
import sys
import types
import unittest


def _install_sublime_stub():
    if "sublime" in sys.modules and hasattr(sys.modules["sublime"], "_is_mdglance_stub"):
        return sys.modules["sublime"]

    module = types.ModuleType("sublime")
    module._is_mdglance_stub = True
    module.LAYOUT_BLOCK = 1

    class Region:
        def __init__(self, a, b=None):
            self.a = a
            self.b = a if b is None else b

        def to_tuple(self):
            return (self.a, self.b)

        def __eq__(self, other):
            return isinstance(other, Region) and self.to_tuple() == other.to_tuple()

    class Phantom:
        def __init__(self, region, content, layout, on_navigate=None):
            self.region = region
            self.content = content
            self.layout = layout
            self.on_navigate = on_navigate

        def to_tuple(self):
            return (self.region.to_tuple(), self.content, self.layout, self.on_navigate)

    class PhantomSet:
        """Mirrors the identity rule of the real one, and counts the adds."""

        def __init__(self, view, key=""):
            self.view = view
            self.key = key
            self.phantoms = []
            self.added = 0

        def update(self, phantoms):
            current = {p.to_tuple() for p in self.phantoms}
            for phantom in phantoms:
                if phantom.to_tuple() not in current:
                    self.added += 1
            self.phantoms = list(phantoms)

    module.Region = Region
    module.Phantom = Phantom
    module.PhantomSet = PhantomSet
    module.windows = lambda: []
    sys.modules["sublime"] = module
    return module


SUBLIME = _install_sublime_stub()

from MarkdownGlance.preview.application.ports import SurfaceHandle  # noqa: E402
from MarkdownGlance.preview.domain.contracts import ThemeSnapshot  # noqa: E402
from MarkdownGlance.preview.presentation.phantom_view import (  # noqa: E402
    PhantomViewBackend,
    command_links,
    scroll_target,
    PLAIN_TEXT,
)

PYTHON = "Packages/Python/Python.sublime-syntax"
from MarkdownGlance.preview.renderer.stylesheet import line_px  # noqa: E402


class Settings:
    def __init__(self):
        self.values = {}
        self.writes = []

    def set(self, key, value):
        self.writes.append((key, value))
        self.values[key] = value

    def get(self, key, default=None):
        return self.values.get(key, default)

    def has(self, key):
        return key in self.values

    def erase(self, key):
        self.values.pop(key, None)


class View:
    def __init__(self, identifier):
        self._id = identifier
        self._settings = Settings()

    def id(self):
        return self._id

    def settings(self):
        return self._settings


class PhantomViewBackendTest(unittest.TestCase):
    def setUp(self):
        self.backend = PhantomViewBackend()
        self.view = View(7)
        self.handle = SurfaceHandle("phantom_view", 7, 1)
        self.backend._view = lambda handle: self.view
        self.backend._window_view = lambda handle: (None, self.view)

    def phantom_set(self):
        return self.backend._phantoms[self.handle.id]

    def test_the_same_html_is_added_once_however_often_it_is_pushed(self):
        for _ in range(5):
            self.backend.update(self.handle, "<p>same</p>")
        self.assertEqual(self.phantom_set().added, 1)

    def test_changed_html_is_added_again(self):
        self.backend.update(self.handle, "<p>one</p>")
        self.backend.update(self.handle, "<p>two</p>")
        self.assertEqual(self.phantom_set().added, 2)

    def test_html_that_returns_to_a_previous_value_still_repaints(self):
        self.backend.update(self.handle, "<p>one</p>")
        self.backend.update(self.handle, "<p>two</p>")
        self.backend.update(self.handle, "<p>one</p>")
        self.assertEqual(self.phantom_set().added, 3)

    def test_the_phantom_has_no_navigate_callback(self):
        # With one, Sublime would hand it the href and not run the command.
        self.backend.update(self.handle, '<p><a href="#slug">one</a></p>')
        self.assertIsNone(self.phantom_set().phantoms[0].on_navigate)

    def test_every_link_is_painted_as_a_command_link(self):
        self.backend.update(self.handle, '<p><a href="#slug">one</a></p>')
        self.assertEqual(
            self.phantom_set().phantoms[0].content,
            '<p><a href="subl:mdglance_link {&quot;href&quot;:&quot;#slug&quot;}">one</a></p>',
        )
        # What the surface shows is kept as it was given, for the next compare.
        self.assertEqual(self.backend._html[7], '<p><a href="#slug">one</a></p>')

    def test_every_repaint_is_reported_with_its_size_and_cost(self):
        paints = []
        backend = PhantomViewBackend(
            lambda handle, size, ms, skipped: paints.append((size, skipped))
        )
        backend._view = lambda handle: self.view
        html = "<p>one</p>"

        backend.update(self.handle, html)
        backend.update(self.handle, html)
        backend.update(self.handle, "<p>two</p>")

        self.assertEqual(
            paints, [(len(html), False), (len(html), True), (len("<p>two</p>"), False)]
        )

    def test_a_dead_surface_reports_nothing(self):
        paints = []
        backend = PhantomViewBackend(lambda *args: paints.append(args))
        backend._view = lambda handle: None

        backend.update(self.handle, "<p>one</p>")

        self.assertEqual(paints, [])

    def test_closing_a_surface_forgets_its_html(self):
        self.backend.update(self.handle, "<p>one</p>")
        self.view.close = lambda: None
        self.backend.close(self.handle)
        self.assertNotIn(self.handle.id, self.backend._html)


class CommandLinksTest(unittest.TestCase):
    def href(self, html):
        """The command and its arguments, as Sublime reads them back."""
        url = htmllib.unescape(re.search(r'href="([^"]*)"', html).group(1))
        command, args = url[len("subl:"):].split(" ", 1)
        return command, json.loads(args)

    def test_the_href_travels_as_the_commands_argument(self):
        for href in ("select:12", "#heading-one", "https://example.com/?a=1&b=2",
                     'subl:mdglance_open_relative {"token": "t", "path": 3}',
                     'C:\\notes\\a "b".md', "<odd> & 'quoted'"):
            escaped = htmllib.escape(href, quote=True)
            painted = command_links('<a class="mg-t" href="{}">x</a>'.format(escaped))
            self.assertEqual(self.href(painted), ("mdglance_link", {"href": href}))
            self.assertTrue(painted.startswith('<a class="mg-t" href="subl:'))

    def test_text_that_mentions_href_is_left_alone(self):
        text = "<p>write href=&quot;x&quot; in code</p>"
        self.assertEqual(command_links(text), text)


class ColourSchemeTest(unittest.TestCase):
    """The phantom reads `var(--background)` and the rest from the colour
    scheme of the view it sits in, so the source's scheme has to be put on the
    surface for a Markdown file that MarkdownEditing has given one of its own.
    """

    SCHEME = (
        ("color_scheme", "MarkdownEditor.sublime-color-scheme"),
        ("dark_color_scheme", "MarkdownEditor-Dark.sublime-color-scheme"),
    )

    def setUp(self):
        self.backend = PhantomViewBackend()
        self.view = View(7)
        self.handle = SurfaceHandle("phantom_view", 7, 1)
        self.backend._view = lambda handle: self.view

    def test_every_named_scheme_setting_lands_on_the_surface(self):
        self.backend.apply_theme(self.handle, ThemeSnapshot(scheme=self.SCHEME))

        self.assertEqual(self.view.settings().writes, list(self.SCHEME))

    def test_a_scheme_already_in_place_is_not_written_again(self):
        # Sublime re-resolves the scheme on every write, and this runs on
        # every repaint -- including the ones the viewport poll asks for.
        self.backend.apply_theme(self.handle, ThemeSnapshot(scheme=self.SCHEME))
        self.backend.apply_theme(self.handle, ThemeSnapshot(scheme=self.SCHEME))

        self.assertEqual(self.view.settings().writes, list(self.SCHEME))

    def test_a_moved_scheme_is_written(self):
        self.backend.apply_theme(self.handle, ThemeSnapshot(scheme=self.SCHEME))
        moved = (("color_scheme", "MarkdownEditor-Yellow.sublime-color-scheme"),)

        self.backend.apply_theme(self.handle, ThemeSnapshot(scheme=moved))

        self.assertEqual(self.view.settings().writes[-1:], list(moved))

    def test_a_dead_surface_is_left_alone(self):
        self.backend._view = lambda handle: None

        self.backend.apply_theme(self.handle, ThemeSnapshot(scheme=self.SCHEME))

        self.assertEqual(self.view.settings().writes, [])


class ScrollTargetTest(unittest.TestCase):
    """A surface is an empty buffer under one phantom, so the navigation keys
    move the viewport rather than a caret (#6). Heights are those measured on
    `toc-long.md` in build 4215: a 519 px viewport over a 4688 px document."""

    VIEWPORT = 519.0
    EXTENT = 4688.0
    BOTTOM = EXTENT - VIEWPORT
    LINE = 24.8

    def target(self, top, by, forward):
        return scroll_target(top, self.VIEWPORT, self.EXTENT, by, forward, self.LINE)

    def test_an_arrow_moves_one_line(self):
        self.assertEqual(self.target(100.0, "lines", True), 124.8)
        self.assertEqual(self.target(100.0, "lines", False), 75.2)

    def test_a_page_keeps_one_line_of_the_last_on_screen(self):
        self.assertEqual(self.target(0.0, "pages", True), self.VIEWPORT - self.LINE)
        self.assertEqual(self.target(1000.0, "pages", False), 1000.0 - 494.2)

    def test_home_and_end_go_to_either_end(self):
        self.assertEqual(self.target(1000.0, "document", False), 0.0)
        self.assertEqual(self.target(1000.0, "document", True), self.BOTTOM)

    def test_neither_end_is_overshot(self):
        self.assertEqual(self.target(10.0, "lines", False), 0.0)
        self.assertEqual(self.target(10.0, "pages", False), 0.0)
        self.assertEqual(self.target(self.BOTTOM - 5.0, "lines", True), self.BOTTOM)
        self.assertEqual(self.target(self.BOTTOM, "pages", True), self.BOTTOM)

    def test_a_document_shorter_than_the_viewport_stays_put(self):
        for by in ("lines", "pages", "document"):
            for forward in (True, False):
                self.assertEqual(
                    scroll_target(0.0, 519.0, 300.0, by, forward, self.LINE), 0.0
                )

    def test_a_page_in_a_viewport_shorter_than_two_lines_still_moves(self):
        self.assertEqual(scroll_target(0.0, 30.0, 4688.0, "pages", True, 24.8), 24.8)

    def test_a_line_follows_the_zoom(self):
        self.assertEqual(line_px(1.0), 24.8)
        self.assertEqual(line_px(2.0), 49.6)


class ScrollView(View):
    def __init__(self, identifier, top=0.0):
        super().__init__(identifier)
        self.position = (0.0, top)
        self.moves = []

    def viewport_position(self):
        return self.position

    def viewport_extent(self):
        return (339.0, 519.0)

    def layout_extent(self):
        return (331.0, 4688.0)

    def set_viewport_position(self, xy, animate=True):
        self.moves.append((xy, animate))
        self.position = xy


class BackendScrollTest(unittest.TestCase):
    def setUp(self):
        self.backend = PhantomViewBackend()
        self.view = ScrollView(7, top=100.0)
        self.handle = SurfaceHandle("phantom_view", 7, 1)
        self.backend._view = lambda handle: self.view

    def test_an_arrow_is_not_animated_so_a_held_key_keeps_up(self):
        self.backend.scroll(self.handle, "lines", True, 24.8)
        self.assertEqual(self.view.moves, [((0.0, 124.8), False)])

    def test_a_page_and_an_end_are_animated(self):
        self.backend.scroll(self.handle, "pages", True, 24.8)
        self.backend.scroll(self.handle, "document", False, 24.8)
        self.assertEqual(
            self.view.moves, [((0.0, 100.0 + 494.2), True), ((0.0, 0.0), True)]
        )

    def test_presses_accumulate(self):
        for _ in range(3):
            self.backend.scroll(self.handle, "lines", True, 24.8)
        self.assertAlmostEqual(self.view.position[1], 100.0 + 3 * 24.8)

    def test_a_dead_surface_is_left_alone(self):
        self.backend._view = lambda handle: None
        self.backend.scroll(self.handle, "lines", True, 24.8)
        self.assertEqual(self.view.moves, [])


if __name__ == "__main__":
    unittest.main()


class LiveView(ScrollView):
    """A view that holds text, with a line height that follows its font
    settings the way Sublime's does: the font's own height, plus padding."""

    def __init__(self, identifier, top=0.0):
        super().__init__(identifier, top)
        self.text = ""
        self.selection = []
        self.commands = []
        self.syntax_path = PLAIN_TEXT
        self.assigned = []

    def syntax(self):
        return types.SimpleNamespace(path=self.syntax_path)

    def assign_syntax(self, path):
        self.assigned.append(path)
        self.syntax_path = path

    def em_width(self):
        return 8.0

    def line_height(self):
        settings = self._settings
        size = settings.get("font_size")
        font = 17 if size is None else round(size / 0.75 * 1.2)
        return font + settings.get("line_padding_top", 0) + settings.get("line_padding_bottom", 0)

    def run_command(self, name, args=None):
        self.commands.append((name, args))
        if name == "mdglance_set_text":
            self.text = args["text"]

    def size(self):
        return len(self.text)

    def sel(self):
        view = self

        class Selection:
            def clear(self):
                view.selection = []

            def add(self, region):
                view.selection.append(region.to_tuple())

        return Selection()


class LiveBlockTest(unittest.TestCase):
    """A selected block laid out as editor text, between two phantoms
    (ADR 0032)."""

    ABOVE = "<style>body { padding: 1.2rem 1.5rem 2rem; }</style>\n<p>Above.</p>"
    BELOW = "<style>body { padding: 1.2rem 1.5rem 2rem; }</style>\n<p>Below.</p>"

    def setUp(self):
        if not hasattr(SUBLIME, "platform"):
            SUBLIME.platform = lambda: "linux"
        self.backend = PhantomViewBackend(syntax_for={"python": PYTHON}.get)
        self.view = LiveView(7, top=300.0)
        self.handle = SurfaceHandle("phantom_view", 7, 1)
        self.backend._view = lambda handle: self.view

    def live(self, text="Some text.", kind="p", zoom=1.0, language=""):
        self.backend.update_live(
            self.handle, self.ABOVE, self.BELOW, text, kind, zoom, language
        )

    def phantoms(self):
        return self.backend._phantoms[self.handle.id].phantoms

    def test_code_takes_the_syntax_it_was_coloured_with_until_it_is_left(self):
        self.live("x = 1", "pre", language="python")
        self.assertEqual(self.view.assigned, [PYTHON])
        self.backend.update(self.handle, "<p>Whole.</p>")
        self.assertEqual(self.view.assigned, [PYTHON, PLAIN_TEXT])

    def test_the_next_block_puts_the_plain_syntax_back(self):
        self.live("x = 1", "pre", language="python")
        self.live("Prose.", "p")
        self.assertEqual(self.view.assigned, [PYTHON, PLAIN_TEXT])

    def test_prose_and_code_with_no_known_syntax_stay_plain_text(self):
        self.live("Prose.", "p")
        self.live("10 PRINT", "pre", language="basic")
        self.live("plain", "pre")
        self.backend.update(self.handle, "<p>Whole.</p>")
        self.assertEqual(self.view.assigned, [])

    def test_the_text_lies_between_the_two_halves(self):
        self.live()
        self.assertEqual(self.view.text, "\nSome text.")
        self.assertEqual(self.view.selection, [(1, len("\nSome text."))])
        above, below = self.phantoms()
        self.assertEqual(above.region.to_tuple(), (0, 0))
        self.assertEqual(below.region.to_tuple(), (self.view.size(), self.view.size()))
        self.assertIn("Above.", above.content)
        self.assertIn("Below.", below.content)
        self.assertTrue(all(p.on_navigate is None for p in (above, below)))

    def test_the_halves_give_their_left_padding_to_the_margin(self):
        self.live()
        above, below = self.phantoms()
        for phantom in (above, below):
            self.assertIn("body { padding-left: 0;", phantom.content)
            self.assertNotIn("padding-right: 0", phantom.content)
        self.assertEqual(self.view.settings().get("margin"), 4 + 24)

    def test_the_text_takes_the_body_font_and_line_height(self):
        self.live()
        settings = self.view.settings()
        self.assertEqual(settings.get("font_face"), "Ubuntu")
        self.assertEqual(settings.get("font_size"), 12.0)
        # 1.55rem at 16 px is 24.8, 5.8 over the font's 19. minihtml draws
        # half of that, and so does the padding.
        self.assertEqual(self.view.line_height(), 22)
        self.assertFalse(settings.get("copy_with_empty_selection"))
        self.assertFalse(settings.get("drag_text"))
        # A wrap width would narrow the phantoms too.
        self.assertEqual(settings.get("wrap_width"), 0)

    def test_on_windows_the_text_is_in_arial(self):
        # minihtml's sans-serif there, which the body's fonts come down to.
        platform = SUBLIME.platform
        SUBLIME.platform = lambda: "windows"
        try:
            self.live()
        finally:
            SUBLIME.platform = platform
        self.assertEqual(self.view.settings().get("font_face"), "Arial")

    def test_code_keeps_the_editor_font(self):
        self.view.settings().set("font_face", "Fira Code")
        self.live('def hello():\n    return "world"', "pre")
        self.assertIsNone(self.view.settings().get("font_face"))

    def test_the_top_padding_takes_up_the_first_line_growing(self):
        self.live()
        above, _ = self.phantoms()
        # The first line grew from 17 to 22: 19.2 px of padding less 5.
        self.assertIn("padding-top: 14.2px;", above.content)
        self.assertEqual(self.view.moves, [])

    def test_what_the_padding_cannot_take_the_viewport_does_and_gives_back(self):
        self.live("Title", "h1", zoom=2.0)
        # At twice the size a heading's line is 70 px, 53 more than the
        # editor's, and the padding is 38.4: the rest, 14.6, moves the
        # viewport down, and back on the way out.
        self.assertEqual(self.view.line_height(), 70)
        above, _ = self.phantoms()
        self.assertIn("padding-top: 0.0px;", above.content)
        self.assertAlmostEqual(self.view.position[1], 314.6)
        self.backend.update(self.handle, "<p>plain</p>")
        self.assertAlmostEqual(self.view.position[1], 300.0)

    def test_a_plain_paint_takes_the_text_and_the_settings_away(self):
        self.view.settings().set("margin", 4)
        self.live()
        self.backend.update(self.handle, "<p>plain</p>")
        self.assertEqual(self.view.text, "")
        self.assertEqual(len(self.phantoms()), 1)
        settings = self.view.settings()
        for key in ("font_face", "font_size", "line_padding_top", "drag_text", "wrap_width"):
            self.assertIsNone(settings.get(key), key)
        # The margin set before is erased with the rest: a preview view
        # never sets one of its own.
        self.assertIsNone(settings.get("margin"))

    def test_the_same_live_paint_is_laid_out_once(self):
        self.live()
        self.live()
        self.assertEqual(self.backend._phantoms[self.handle.id].added, 2)
        self.assertEqual(
            [c for c in self.view.commands if c[0] == "mdglance_set_text"],
            [("mdglance_set_text", {"text": "\nSome text."})],
        )

    def test_a_plain_paint_after_live_lays_out_even_the_same_html(self):
        self.backend.update(self.handle, "<p>plain</p>")
        self.live()
        self.backend.update(self.handle, "<p>plain</p>")
        self.assertEqual(len(self.phantoms()), 1)
        self.assertIn("plain", self.phantoms()[0].content)
