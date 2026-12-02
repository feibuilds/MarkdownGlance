from dataclasses import asdict, replace
from typing import Callable

import sublime

from ..domain.contracts import RenderSettings
from ..domain.settings import parse_settings
from .theme import scheme_found

SETTING_KEYS = tuple(asdict(RenderSettings()).keys())
RENDER_KEYS = frozenset(
    (
        "enable_mermaid",
        "mermaid_server",
        # Whether a renderer is named decides a diagram's locator -- local or
        # the server -- so a change re-parses. Which renderer it is does not:
        # a PNG one renderer drew is still served from the cache after a
        # switch to another. It is a policy key as well, so that a diagram
        # that said the renderer was missing asks again.
        "mermaid_renderer_path",
        "mermaid_look",
        "enable_math",
        "math_server",
        "table_max_columns",
        "enable_syntax_highlighting",
        "enable_toc",
        "toc_minimum_length",
        "toc_minimum_headings",
        "auto_width",
        "font_family",
        # A Mermaid diagram, a formula and highlighted code carry colours
        # fixed at the parse, so a new scheme needs a render, not a repaint.
        "color_scheme",
    )
)
POLICY_KEYS = frozenset(
    (
        "allow_insecure_remote_images",
        "remote_timeout_seconds",
        "remote_max_bytes",
        "remote_max_dimension",
        "enable_svg",
        "svg_renderer_path",
        "svg_timeout_seconds",
        "mermaid_renderer_path",
        "mermaid_timeout_seconds",
    )
)


def _warn(message: str) -> None:
    print("MarkdownGlance: " + message)


class SettingsAdapter:
    def __init__(self, changed: Callable[[bool, bool], None]) -> None:
        self._settings = sublime.load_settings("MarkdownGlance.sublime-settings")
        self._changed_callback = changed
        self._current = self._load()
        self._settings.add_on_change("mdglance", self._changed)

    def _load(self) -> RenderSettings:
        defaults = asdict(RenderSettings())
        values = {key: self._settings.get(key, defaults[key]) for key in SETTING_KEYS}
        settings = parse_settings(values, _warn)
        if settings.color_scheme and not scheme_found(
            settings.color_scheme, sublime.find_resources
        ):
            # Checked once here rather than at each paint: put on a view, a
            # name Sublime cannot find raises a modal dialog every time.
            _warn(
                "Colour scheme {!r} not found; the preview follows the "
                "editor's".format(settings.color_scheme)
            )
            settings = replace(settings, color_scheme="")
        return settings

    def _changed(self) -> None:
        previous = self._current
        current = self._load()
        self._current = current
        changed = {
            key
            for key in SETTING_KEYS
            if getattr(previous, key) != getattr(current, key)
        }
        self._changed_callback(bool(changed & RENDER_KEYS), bool(changed & POLICY_KEYS))

    def get(self) -> RenderSettings:
        return self._current

    def detach(self) -> None:
        self._settings.clear_on_change("mdglance")
