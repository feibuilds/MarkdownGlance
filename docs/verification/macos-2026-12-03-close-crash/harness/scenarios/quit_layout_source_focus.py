"""Layout left on screen for a quit test: preview open, the focus back on the source."""
from mdglance_probe import phase


def start(ctx):
    ctx.open_fixture("preview.md")


def focus(ctx):
    ctx.window.focus_view(ctx.view)


PHASES = [
    phase("preview", action=start, done=lambda ctx, snap: ctx.settled(snap), screenshot=False),
    phase("focus", action=focus, done=lambda ctx, snap: ctx.window.active_view() == ctx.view,
          check=lambda ctx, snap: {"source focused": ctx.window.active_view() == ctx.view}),
]
