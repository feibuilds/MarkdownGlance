"""What a `ThemeSnapshot` takes off a source view.

The palette answers what the document is painted in; `scheme` answers what the
*surface* has to be put on, because minihtml resolves a phantom's colour
variables against the view the phantom sits in rather than against the source.
"""

import unittest

from MarkdownGlance.preview.adapter.theme import (
    PROBE,
    PROBE_KEY,
    scheme_found,
    theme_snapshot,
)


class Settings:
    def __init__(self, values):
        self.values = values

    def get(self, key, default=None):
        return self.values.get(key, default)

    def set(self, key, value):
        self.values[key] = value


class Syntax:
    def __init__(self, path):
        self.path = path


class View:
    def __init__(self, style, settings=None, syntax=None, window=None):
        self._style = style
        self._settings = Settings(settings or {})
        self._syntax = syntax
        self._window = window

    def style(self):
        return self._style

    def settings(self):
        return self._settings

    def syntax(self):
        return self._syntax

    def window(self):
        return self._window


# What Sublime Text resolves two schemes to, and the global pair `auto` picks
# between, as an output panel inherits them from Preferences.
PALETTES = {
    "Breakers.sublime-color-scheme": {
        "background": "#fcfdfd",
        "foreground": "#333333",
        "accent": "#5c99d6",
    },
    "Mariana.sublime-color-scheme": {
        "background": "#303841",
        "foreground": "#d8dee9",
        "accent": "#6699cc",
    },
}
GLOBAL = {
    "dark_color_scheme": "Mariana.sublime-color-scheme",
    "light_color_scheme": "Breakers.sublime-color-scheme",
}


class Panel(View):
    """An output panel: its style is whatever scheme its settings name."""

    def __init__(self):
        super().__init__({}, dict(GLOBAL))

    def style(self):
        return PALETTES.get(self._settings.get("color_scheme"), {})


class Window:
    def __init__(self):
        self.panels = {}
        self.created = []

    def create_output_panel(self, name, unlisted=False):
        self.created.append((name, unlisted))
        panel = self.panels[name] = Panel()
        return panel

    def destroy_output_panel(self, name):
        del self.panels[name]


def source(window=None):
    """A Markdown source in a dark scheme of its own, as MarkdownEditing sets."""
    return View(
        PALETTES["Mariana.sublime-color-scheme"],
        {"color_scheme": "Mariana.sublime-color-scheme"},
        Syntax("Packages/MarkdownEditing/syntaxes/Markdown.sublime-syntax"),
        window,
    )


class ThemeSnapshotTest(unittest.TestCase):
    def test_the_palette_comes_from_the_view_style(self):
        theme = theme_snapshot(
            View({"background": "#1e1e2e", "foreground": "#cdd6f4", "accent": "#89b4fa"})
        )

        self.assertEqual(theme.background, "#1e1e2e")
        self.assertEqual(theme.foreground, "#cdd6f4")
        self.assertEqual(theme.accent, "#89b4fa")
        self.assertTrue(theme.is_dark)

    def test_a_light_background_is_not_dark(self):
        self.assertFalse(theme_snapshot(View({"background": "#ccccce"})).is_dark)

    def test_accent_falls_back_to_the_bluish_colour(self):
        theme = theme_snapshot(View({"bluish": "#4078f2"}))

        self.assertEqual(theme.accent, "#4078f2")

    def test_the_selection_colour_comes_from_the_view_style(self):
        # Text selected in the preview takes it (ADR 0030); a scheme that
        # names none leaves it empty for the stylesheet's fallback.
        self.assertEqual(theme_snapshot(View({"selection": "#59667380"})).selection, "#59667380")
        self.assertEqual(theme_snapshot(View({})).selection, "")

    def test_the_markdown_syntax_travels_with_the_palette(self):
        # Fenced code is tokenised by the source's own Markdown syntax, which
        # is MarkdownEditing's rather than the default one when it is installed.
        path = "Packages/MarkdownEditing/syntaxes/Markdown.sublime-syntax"

        self.assertEqual(theme_snapshot(View({}, syntax=Syntax(path))).syntax, path)
        self.assertEqual(theme_snapshot(View({})).syntax, "")

    def test_the_scheme_the_source_resolved_travels_with_the_palette(self):
        # `markdownediting: select color scheme` writes `color_scheme` into
        # `Markdown.sublime-settings`, which beats the global Preferences one.
        theme = theme_snapshot(
            View({}, {"color_scheme": "MarkdownEditor.sublime-color-scheme"})
        )

        self.assertEqual(
            theme.scheme, (("color_scheme", "MarkdownEditor.sublime-color-scheme"),)
        )

    def test_an_auto_scheme_carries_both_halves_it_chooses_between(self):
        theme = theme_snapshot(
            View(
                {},
                {
                    "color_scheme": "auto",
                    "dark_color_scheme": "Mariana.sublime-color-scheme",
                    "light_color_scheme": "Celeste.sublime-color-scheme",
                },
            )
        )

        self.assertEqual(
            theme.scheme,
            (
                ("color_scheme", "auto"),
                ("dark_color_scheme", "Mariana.sublime-color-scheme"),
                ("light_color_scheme", "Celeste.sublime-color-scheme"),
            ),
        )

    def test_a_view_with_no_scheme_settings_carries_none(self):
        self.assertEqual(theme_snapshot(View({})).scheme, ())


class PreviewSchemeTest(unittest.TestCase):
    """The `color_scheme` setting: a light preview of a dark source (#21)."""

    def test_no_setting_follows_the_source_and_makes_no_panel(self):
        window = Window()

        theme = theme_snapshot(source(window), "")

        self.assertTrue(theme.is_dark)
        self.assertEqual(theme.scheme, (("color_scheme", "Mariana.sublime-color-scheme"),))
        self.assertEqual(window.created, [])

    def test_a_named_scheme_gives_its_palette_and_the_sources_syntax(self):
        theme = theme_snapshot(source(Window()), "Breakers.sublime-color-scheme")

        self.assertEqual(theme.background, "#fcfdfd")
        self.assertEqual(theme.foreground, "#333333")
        self.assertEqual(theme.accent, "#5c99d6")
        self.assertFalse(theme.is_dark)
        # Fenced code is still recognised by the source's Markdown syntax.
        self.assertEqual(
            theme.syntax, "Packages/MarkdownEditing/syntaxes/Markdown.sublime-syntax"
        )

    def test_the_surface_is_given_the_named_scheme_and_the_global_pair(self):
        # Not the source's own pair: `auto` on the surface has to resolve the
        # way it did in the panel the palette came from.
        theme = theme_snapshot(source(Window()), "Breakers.sublime-color-scheme")

        self.assertEqual(
            theme.scheme,
            (
                ("color_scheme", "Breakers.sublime-color-scheme"),
                ("dark_color_scheme", "Mariana.sublime-color-scheme"),
                ("light_color_scheme", "Breakers.sublime-color-scheme"),
            ),
        )

    def test_the_panel_is_hidden_marked_and_gone_before_the_answer(self):
        window = Window()
        seen = {}
        destroy = window.destroy_output_panel

        def destroyed(name):
            seen.update(window.panels[name].settings().values)
            destroy(name)

        window.destroy_output_panel = destroyed

        theme_snapshot(source(window), "Breakers.sublime-color-scheme")

        self.assertEqual(window.created, [(PROBE, True)])
        self.assertEqual(window.panels, {})
        self.assertTrue(seen[PROBE_KEY])
        self.assertTrue(seen["is_widget"])

    def test_the_panel_goes_even_when_reading_it_fails(self):
        window = Window()

        class Broken(Panel):
            def style(self):
                raise RuntimeError("scheme failed to load")

        window.create_output_panel = lambda name, unlisted=False: window.panels.setdefault(
            name, Broken()
        )

        with self.assertRaises(RuntimeError):
            theme_snapshot(source(window), "Breakers.sublime-color-scheme")
        self.assertEqual(window.panels, {})

    def test_a_source_with_no_window_keeps_its_own_palette(self):
        self.assertTrue(
            theme_snapshot(source(None), "Breakers.sublime-color-scheme").is_dark
        )


class SchemeFoundTest(unittest.TestCase):
    RESOURCES = (
        "Packages/Color Scheme - Default/Breakers.sublime-color-scheme",
        "Packages/User/Breakers.sublime-color-scheme",
        "Packages/Theme - Old/Monokai.tmTheme",
    )

    def find(self, pattern):
        self.patterns.append(pattern)
        return [path for path in self.RESOURCES if path.rsplit("/", 1)[1] == pattern]

    def setUp(self):
        self.patterns = []

    def test_a_file_name_is_found_anywhere_under_packages(self):
        self.assertTrue(scheme_found("Breakers.sublime-color-scheme", self.find))
        self.assertTrue(scheme_found("Monokai.tmTheme", self.find))
        self.assertFalse(scheme_found("Nope.sublime-color-scheme", self.find))
        # Sublime Text needs the extension, and so does the lookup.
        self.assertFalse(scheme_found("Breakers", self.find))

    def test_a_path_must_be_one_of_the_resources(self):
        self.assertTrue(
            scheme_found(
                "Packages/Color Scheme - Default/Breakers.sublime-color-scheme",
                self.find,
            )
        )
        self.assertFalse(
            scheme_found("Packages/Elsewhere/Breakers.sublime-color-scheme", self.find)
        )

    def test_auto_needs_no_lookup(self):
        self.assertTrue(scheme_found("auto", self.find))
        self.assertEqual(self.patterns, [])

    def test_a_glob_is_not_a_scheme(self):
        self.assertFalse(scheme_found("Breakers*", self.find))
        self.assertFalse(scheme_found("*.sublime-color-scheme", self.find))
        self.assertEqual(self.patterns, [])


if __name__ == "__main__":
    unittest.main()
