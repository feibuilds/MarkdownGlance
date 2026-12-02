"""Minimal stand-in for a preview pane, to see what makes Cmd+Q crash.

quit_repro {"mode": ...} builds a two-group layout: a scratch Markdown buffer
on the left, a read-only scratch view with a block phantom on the right.
Modes say what happens when the window or the source is closed:
  none      nothing
  window    on_pre_close_window closes the preview view at once
  source    the source's on_pre_close closes the preview view and drops the
            second group at once
  source_close   the source's on_pre_close only closes the preview view
  source_layout  the source's on_pre_close only drops the second group
  deferred  both of the above, each through sublime.set_timeout(..., 0)
"""
import sublime
import sublime_plugin

STATE = {}
ONE = {"cols": [0.0, 1.0], "rows": [0.0, 1.0], "cells": [[0, 0, 1, 1]]}
TWO = {"cols": [0.0, 0.5, 1.0], "rows": [0.0, 1.0], "cells": [[0, 0, 1, 1], [1, 0, 2, 1]]}


class QuitReproCommand(sublime_plugin.WindowCommand):
    def run(self, mode="none"):
        w = self.window
        w.set_layout(TWO)
        w.focus_group(0)
        src = w.new_file()
        src.set_scratch(True)
        src.run_command("append", {"characters": "# Hello\n\nBody.\n"})
        src.settings().set("quit_repro_source", True)
        w.focus_group(1)
        prev = w.new_file()
        prev.set_scratch(True)
        prev.set_name("Preview: hello")
        prev.set_read_only(True)
        phantoms = sublime.PhantomSet(prev, "quit_repro")
        phantoms.update([sublime.Phantom(sublime.Region(0), "<h1>Preview</h1><p>Body.</p>", sublime.LAYOUT_BLOCK)])
        STATE.update(mode=mode, preview=prev, phantoms=phantoms, window=w)
        w.focus_view(src)


def _close_preview(drop_group):
    prev = STATE.get("preview")
    w = STATE.get("window")
    if prev is not None and prev.is_valid():
        prev.close()
    if drop_group and w is not None and w.is_valid():
        w.set_layout(ONE)


def _trace(event, detail=""):
    if STATE.get("mode") == "trace":
        with open("/private/tmp/claude-501/-Users-liup-dev-MarkdownGlance/4f3f2d8b-476d-4210-a90a-556924eebc16/scratchpad/quit-order.log", "a") as handle:
            handle.write("{} {}\n".format(event, detail))


class QuitReproListener(sublime_plugin.EventListener):
    def on_pre_close_window(self, window):
        _trace("on_pre_close_window", window.id())
        mode = STATE.get("mode")
        if mode == "window":
            _close_preview(False)
        elif mode == "deferred":
            sublime.set_timeout(lambda: _close_preview(False), 0)

    def on_pre_close(self, view):
        _trace("on_pre_close", "source" if view.settings().get("quit_repro_source") else view.name() or view.id())
        if not view.settings().get("quit_repro_source"):
            return
        mode = STATE.get("mode")
        if mode == "source":
            _close_preview(True)
        elif mode == "source_close":
            _close_preview(False)
        elif mode == "source_layout":
            w = STATE.get("window")
            if w is not None and w.is_valid():
                w.set_layout(ONE)
        elif mode == "deferred":
            sublime.set_timeout(lambda: _close_preview(True), 0)
