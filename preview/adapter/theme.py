import posixpath
from typing import Callable, Dict, Iterable, Tuple

from ..domain.contracts import ThemeSnapshot

# The settings that name a view's colour scheme. `color_scheme` is the whole
# answer unless it reads "auto", in which case Sublime picks between the other
# two by the OS appearance, so all three travel together.
SCHEME_KEYS = ("color_scheme", "dark_color_scheme", "light_color_scheme")

# The hidden output panel a scheme other than the source's is resolved in, and
# the mark that tells this package's own listeners to leave it alone.
PROBE = "mdglance-scheme"
PROBE_KEY = "mdglance.scheme_probe"


def _luminance(color: str) -> float:
    try:
        red, green, blue = (int(color[index : index + 2], 16) for index in (1, 3, 5))
    except (TypeError, ValueError):
        return 1.0
    return (0.2126 * red + 0.7152 * green + 0.0722 * blue) / 255.0


def _scheme(view) -> Tuple[Tuple[str, str], ...]:
    settings = view.settings()
    named = ((key, settings.get(key)) for key in SCHEME_KEYS)
    return tuple((key, value) for key, value in named if isinstance(value, str))


def scheme_found(name: str, find_resources: Callable[[str], Iterable[str]]) -> bool:
    """Whether Sublime Text can load the colour scheme `name` names.

    This has to be asked before the name reaches a view. Sublime Text answers
    a scheme it cannot find with a modal error dialog, and the preview puts its
    scheme on a view at every repaint. A bare file name is looked up the way
    Sublime looks it up, anywhere under `Packages`; a path has to be one of the
    resources with that file name. `auto` chooses between the global light and
    dark schemes, which are the editor's own settings.
    """
    if name == "auto":
        return True
    if any(char in name for char in "*?["):
        # `find_resources` takes a glob, and a pattern is not a scheme.
        return False
    found = list(find_resources(posixpath.basename(name)))
    return name in found if "/" in name else bool(found)


def _snapshot(view, syntax: str) -> ThemeSnapshot:
    style: Dict[str, str] = view.style() or {}
    background = style.get("background", "#ffffff")
    foreground = style.get("foreground", "#222222")
    accent = style.get("accent", style.get("bluish", "#4f8cc9"))
    return ThemeSnapshot(
        background,
        foreground,
        _luminance(background) < 0.5,
        accent,
        _scheme(view),
        syntax,
        style.get("selection", ""),
    )


def theme_snapshot(view, color_scheme: str = "") -> ThemeSnapshot:
    """What a preview of the source `view` is painted in.

    With `color_scheme` empty that is the source's own palette and scheme. A
    scheme named instead -- the `color_scheme` setting, already known to exist
    -- is resolved by Sublime Text in a hidden output panel that is gone again
    before this returns: only Sublime can resolve a scheme's variables, colour
    functions and overrides. That costs about 0.3 ms, measured on build 4215,
    so it is not cached, and an edit to the scheme shows at the next repaint.
    The panel's scheme settings are what the surface is given, so `auto` means
    the global light and dark pair on both.

    The syntax is always the source's: a fence is recognised the way the
    editor recognises it, and coloured in the scheme the preview is in.
    """
    syntax = view.syntax()
    path = syntax.path if syntax is not None else ""
    window = view.window() if color_scheme else None
    if window is None:
        return _snapshot(view, path)
    probe = window.create_output_panel(PROBE, unlisted=True)
    try:
        settings = probe.settings()
        settings.set(PROBE_KEY, True)
        settings.set("is_widget", True)
        settings.set("color_scheme", color_scheme)
        return _snapshot(probe, path)
    finally:
        window.destroy_output_panel(PROBE)
