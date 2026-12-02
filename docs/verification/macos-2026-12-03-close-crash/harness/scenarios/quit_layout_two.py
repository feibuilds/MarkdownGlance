"""Layout left on screen for a quit test: two documents sharing one preview."""
import os
from mdglance_probe import phase


def _groups(ctx):
    return ctx.window.num_groups()


def start(ctx):
    ctx.open_fixture("toc-alpha.md")


def second(ctx):
    ctx.window.focus_group(0)
    ctx.open_fixture("toc-beta.md")


PHASES = [
    phase("first", action=start, done=lambda ctx, snap: ctx.settled(snap), screenshot=False),
    phase("second", action=second, done=lambda ctx, snap: ctx.settled(snap),
          check=lambda ctx, snap: {"one preview group": _groups(ctx) == 2}),
]
