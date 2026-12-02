"""Close the last Markdown source with the real close key: preview and contents panel, three groups."""
import subprocess
import threading
from mdglance_probe import phase


def start(ctx):
    ctx.run("close_all")
    ctx.window.set_project_data({"folders": [{"path": ctx.fixtures}]})
    ctx.window.set_layout({"cols": [0.0, 1.0], "rows": [0.0, 1.0], "cells": [[0, 0, 1, 1]]})
    ctx.set_setting("MarkdownGlance.sublime-settings", "enable_toc", False)
    ctx.open_fixture("toc-alpha.md")


def panel(ctx):
    ctx.run("mdglance_toggle_outline")


def close(ctx):
    ctx.window.focus_view(ctx.view)
    threading.Thread(target=lambda: subprocess.call(["xdotool", "key", "--clearmodifiers", "ctrl+w"]), daemon=True).start()


def gone(ctx, snap):
    from MarkdownGlance.preview.adapter.container import container
    return not ctx.view.is_valid() and container.manager.stage(ctx.window.id()) is None


PHASES = [phase("open", action=start, done=lambda ctx, snap: ctx.settled(snap), screenshot=False)]
PHASES.append(phase("panel", action=panel, screenshot=False, done=lambda ctx, snap: ctx.window.num_groups() == 3))
PHASES.append(phase("close", action=close, done=gone, timeout=10, screenshot=False,
                    check=lambda ctx, snap: {"source, preview and panel gone, one group": gone(ctx, snap) and ctx.window.num_groups() == 1}))
