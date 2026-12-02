"""A preview in a colour scheme of its own (issue #21, ADR 0025).

Phases: the preview and the contents panel follow the dark editor; the
`color_scheme` setting names a light scheme and both go light while the source
stays dark, highlighted code recoloured with them; a name Sublime Text cannot
find is ignored, with no modal dialog to stop the editor; the editor changes
scheme under a preview that has its own, which stays put; and an empty setting
hands the preview back to the editor.
"""

import re

from mdglance_probe import phase

DARK = "Mariana.sublime-color-scheme"
OTHER_DARK = "Monokai.sublime-color-scheme"
LIGHT = "Breakers.sublime-color-scheme"
LIGHT_BACKGROUND = "#fcfdfd"
SETTINGS = "MarkdownGlance.sublime-settings"
PROBE = "output.mdglance-scheme"


def _container(ctx):
    return ctx.container()


def _surfaces(ctx):
    """The preview's view and the contents panel's, by role."""
    container = _container(ctx)
    found = {}
    for role, stage in (
        ("preview", container.manager.stage(ctx.window.id())),
        ("panel", container.panel.stage(ctx.window.id())),
    ):
        if stage is None or stage.surface is None:
            continue
        found[role] = next(
            (view for view in ctx.window.views() if view.id() == stage.surface.id),
            None,
        )
    return found


def _scheme_of(view):
    return view.settings().get("color_scheme") if view is not None else None


def _background_of(view):
    return (view.style() or {}).get("background") if view is not None else None


def _colours(snap):
    return {
        match.group(1)
        for match in re.finditer(r"color: (#[0-9a-f]+)", snap["body_html"])
    }


def _surface_state(ctx):
    surfaces = _surfaces(ctx)
    return {
        role: {"scheme": _scheme_of(view), "background": _background_of(view)}
        for role, view in surfaces.items()
    }


class Seen:
    dark_colours = set()
    light_colours = set()


def start(ctx):
    ctx.set_setting("Preferences.sublime-settings", "color_scheme", DARK)
    ctx.open_fixture("highlight.md")


def follow_rendered(ctx, snap):
    return ctx.settled(snap) and bool(_colours(snap))


def open_panel(ctx):
    ctx.run("mdglance_toggle_outline")


def panel_open(ctx, snap):
    return "panel" in _surfaces(ctx)


def check_follow(ctx, snap):
    Seen.dark_colours = _colours(snap)
    surfaces = _surface_state(ctx)
    ctx.write("follow-surfaces.json", surfaces)
    return {
        "theme is dark": snap["theme"]["is_dark"],
        "preview on the editor's scheme": surfaces["preview"]["scheme"] == DARK,
        "panel on the editor's scheme": surfaces["panel"]["scheme"] == DARK,
        "code coloured": bool(Seen.dark_colours),
    }


def go_light(ctx):
    ctx.set_setting(SETTINGS, "color_scheme", LIGHT)


def light_rendered(ctx, snap):
    return (
        ctx.settled(snap)
        and not snap["theme"]["is_dark"]
        and _colours(snap) != Seen.dark_colours
    )


def check_light(ctx, snap):
    Seen.light_colours = _colours(snap)
    surfaces = _surface_state(ctx)
    ctx.write("light-surfaces.json", surfaces)
    return {
        "theme is the light scheme's": snap["theme"]["background"]
        == LIGHT_BACKGROUND,
        "preview surface on the light scheme": surfaces["preview"]["scheme"]
        == LIGHT,
        "preview surface resolves light": surfaces["preview"]["background"]
        == LIGHT_BACKGROUND,
        "panel surface on the light scheme": surfaces["panel"]["scheme"] == LIGHT,
        "source still dark": _background_of(ctx.view) != LIGHT_BACKGROUND
        and _scheme_of(ctx.view) == DARK,
        "code recoloured": bool(Seen.light_colours)
        and Seen.light_colours != Seen.dark_colours,
        "no probe panel left behind": PROBE not in ctx.window.panels(),
        "no error card": snap["error_cards"] == 0,
    }


def go_missing(ctx):
    ctx.set_setting(SETTINGS, "color_scheme", "Nope.sublime-color-scheme")


def back_to_dark(ctx, snap):
    return ctx.settled(snap) and snap["theme"]["is_dark"]


def check_missing(ctx, snap):
    surfaces = _surface_state(ctx)
    return {
        "the name is dropped": _container(ctx).settings.get().color_scheme == "",
        "preview follows the editor again": surfaces["preview"]["scheme"] == DARK,
        "panel follows the editor again": surfaces["panel"]["scheme"] == DARK,
    }


def light_then_editor_switch(ctx):
    ctx.set_setting(SETTINGS, "color_scheme", LIGHT)
    ctx.set_setting("Preferences.sublime-settings", "color_scheme", OTHER_DARK)


def editor_switched(ctx, snap):
    return (
        ctx.settled(snap)
        and not snap["theme"]["is_dark"]
        and _scheme_of(ctx.view) == OTHER_DARK
    )


def check_editor_switch(ctx, snap):
    surfaces = _surface_state(ctx)
    return {
        "source on the new editor scheme": _scheme_of(ctx.view) == OTHER_DARK,
        "preview keeps its own scheme": surfaces["preview"]["scheme"] == LIGHT,
        "panel keeps its own scheme": surfaces["panel"]["scheme"] == LIGHT,
        "theme still light": snap["theme"]["background"] == LIGHT_BACKGROUND,
    }


def clear(ctx):
    ctx.set_setting(SETTINGS, "color_scheme", "")


def follows_again(ctx, snap):
    return ctx.settled(snap) and snap["theme"]["is_dark"]


def check_cleared(ctx, snap):
    surfaces = _surface_state(ctx)
    return {
        "preview on the editor's scheme": surfaces["preview"]["scheme"]
        == OTHER_DARK,
        "panel on the editor's scheme": surfaces["panel"]["scheme"] == OTHER_DARK,
        "theme matches the source": snap["theme"]["background"]
        == _background_of(ctx.view),
    }


def restore(ctx):
    ctx.set_setting("Preferences.sublime-settings", "color_scheme", DARK)


PHASES = [
    phase("follow-open", action=start, done=follow_rendered, screenshot=False),
    phase("follow", action=open_panel, done=panel_open, check=check_follow),
    phase("light", action=go_light, done=light_rendered, check=check_light),
    phase(
        "missing",
        action=go_missing,
        done=back_to_dark,
        check=check_missing,
        screenshot=False,
    ),
    phase(
        "editor-switch",
        action=light_then_editor_switch,
        done=editor_switched,
        check=check_editor_switch,
    ),
    phase("cleared", action=clear, done=follows_again, check=check_cleared),
    phase("restore", action=restore, screenshot=False),
]
