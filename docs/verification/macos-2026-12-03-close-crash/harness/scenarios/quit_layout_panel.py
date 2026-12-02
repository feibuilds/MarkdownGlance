"""Layout left on screen for a quit test: preview and contents panel, three groups."""
import os
from mdglance_probe import phase


def _groups(ctx):
    return ctx.window.num_groups()


def start(ctx):
    ctx.open_fixture("toc-long.md")


def panel(ctx):
    ctx.run("mdglance_toggle_outline")


PHASES = [
    phase("preview", action=start, done=lambda ctx, snap: ctx.settled(snap), screenshot=False),
    phase("panel", action=panel, done=lambda ctx, snap: _groups(ctx) == 3,
          check=lambda ctx, snap: {"three groups": _groups(ctx) == 3}),
]
