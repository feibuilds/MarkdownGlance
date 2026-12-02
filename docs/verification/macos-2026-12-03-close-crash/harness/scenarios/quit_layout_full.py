"""Layout left on screen for a quit test: full-screen preview in the source's group."""
import os
from mdglance_probe import phase


def _groups(ctx):
    return ctx.window.num_groups()


def start(ctx):
    ctx.open_fixture("preview.md")


def full(ctx):
    ctx.window.focus_view(ctx.view)
    ctx.run("mdglance_toggle_full_screen")


def _full(ctx):
    from MarkdownGlance.preview.adapter.container import container
    stage = container.manager.stage(ctx.window.id())
    return stage is not None and stage.surface is not None and _groups(ctx) == 1


PHASES = [
    phase("preview", action=start, done=lambda ctx, snap: ctx.settled(snap), screenshot=False),
    phase("full", action=full, done=lambda ctx, snap: _full(ctx),
          check=lambda ctx, snap: {"full screen in one group": _full(ctx)}),
]
