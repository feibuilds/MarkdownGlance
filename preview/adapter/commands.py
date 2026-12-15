import importlib
import json
import os
import platform
import sys

import sublime
import sublime_plugin

from ..presentation.contexts import FIND_PANEL_KEY
from .container import container


def _active_view(window):
    sheet = window.active_sheet()
    return sheet.view() if sheet is not None else None


def _panel_focused(window):
    view = _active_view(window)
    return bool(
        view is not None
        and container.panel
        and container.panel.owns_surface(view.id())
    )


def _preview_open(window):
    """The window has a preview, whether or not it has the focus."""
    return bool(container.manager and container.manager.stage(window.id()))


def _owned_session(window):
    # Sheets and views have separate id spaces; surfaces are keyed by view id.
    view = _active_view(window)
    return (
        container.manager.for_surface(view.id())
        if view is not None and container.manager
        else None
    )


LIBRARIES_MESSAGE = (
    "MarkdownGlance needs the Package Control librar{plural} {names}, which "
    "{verb} not installed.\n\n"
    "Run \"Package Control: Satisfy Libraries\" from the Command Palette, then "
    "restart Sublime Text. Package Control installs them with the package; a "
    "manual install has to ask for them."
)


UNUSABLE_MESSAGE = (
    "MarkdownGlance cannot load its Package Control libraries under Python "
    "{python}.\n\n"
    "{error}\n\n"
    "{found}\n\n"
    "Run \"Package Control: Satisfy Libraries\" from the Command Palette, then "
    "restart Sublime Text."
)


def _unusable_message(error):
    from ..renderer.markdown_engine import library_locations, other_python

    found = []
    for library, location in sorted(library_locations().items()):
        python = other_python(location)
        found.append(
            "{}: {}{}".format(
                library,
                location,
                " (installed for Python {})".format(python) if python else "",
            )
        )
    return UNUSABLE_MESSAGE.format(
        python="{}.{}".format(*sys.version_info[:2]),
        error="{}: {}".format(type(error).__name__, error),
        found="\n".join(found),
    )


def libraries_missing(report=True, load=True):
    """True, after telling the user what to do, when the parser cannot be used.

    The libraries are first looked up without being imported, which is cheap
    and cannot itself fail. With `load` they are then loaded as a render
    would load them, because one that is found may still be the copy another
    Python left behind; see `library_failure`.
    """
    from ..renderer.markdown_engine import library_failure, missing_libraries

    names = missing_libraries()
    if names:
        if report:
            sublime.error_message(
                LIBRARIES_MESSAGE.format(
                    plural="ies" if len(names) > 1 else "y",
                    names=" and ".join(names),
                    verb="are" if len(names) > 1 else "is",
                )
            )
        return True
    error = library_failure() if load else None
    if error is None:
        return False
    if report:
        sublime.error_message(_unusable_message(error))
    return True


class MdglanceOpenSideBySideCommand(sublime_plugin.WindowCommand):
    def run(self):
        if libraries_missing():
            return
        container.usecases.open_side_by_side(self.window)

    def is_enabled(self):
        if not container.loaded:
            return False
        view = self.window.active_view()
        return bool(_owned_session(self.window)) or bool(
            view and view.match_selector(0, "text.html.markdown")
        )


class MdglanceToggleFullScreenCommand(sublime_plugin.WindowCommand):
    def run(self):
        if libraries_missing():
            return
        container.usecases.toggle_full_screen(self.window)

    def is_enabled(self):
        if not container.loaded:
            return False
        view = self.window.active_view()
        return bool(_owned_session(self.window)) or bool(
            view and view.match_selector(0, "text.html.markdown")
        )


class MdglanceToggleOutlineCommand(sublime_plugin.WindowCommand):
    """The panel beside the document: the source outline, or the rendered
    table of contents while the preview has the focus.

    The command id still says `outline` because it is the one people have
    bound in their own keymaps since 0.3.0; only what it opens has changed.
    """

    def run(self):
        if not container.loaded:
            return
        container.reconcile(self.window)
        container.panel.toggle(self.window)

    def is_enabled(self):
        if not container.loaded:
            return False
        view = _active_view(self.window)
        return _panel_focused(self.window) or bool(
            _owned_session(self.window)
        ) or bool(view and view.match_selector(0, "text.html.markdown"))


class MdglanceLinkCommand(sublime_plugin.TextCommand):
    """A click on a link in a preview or the contents panel.

    Every link on a surface is a `subl:` link to this command (ADR 0031),
    because a command that wants the event is told which modifier keys were
    held and where the click was, which a phantom's `on_navigate` is not.
    """

    def want_event(self):
        return True

    def run(self, edit, href="", event=None):
        if container.loaded:
            container.follow_link(self.view, href, event)


class MdglanceSetTextCommand(sublime_plugin.TextCommand):
    """Internal: the editor text a preview shows while one of its blocks is
    selected (ADR 0032). The view stays read-only to everyone else."""

    def run(self, edit, text=""):
        view = self.view
        view.set_read_only(False)
        try:
            view.replace(edit, sublime.Region(0, view.size()), text)
        finally:
            view.set_read_only(True)

    def is_visible(self):
        return False


class MdglanceOutlineNavigateCommand(sublime_plugin.WindowCommand):
    def run(self, token="", line=-1, event=None):
        if container.loaded:
            container.panel.navigate(self.window, token, line=line)


class MdglanceZoomCommand(sublime_plugin.WindowCommand):
    def run(self, delta=0.0, reset=False):
        if not container.loaded:
            return
        if container.panel.adjust_zoom(self.window, float(delta), bool(reset)):
            return
        container.usecases.adjust_zoom(self.window, float(delta), bool(reset))

    def is_enabled(self):
        return bool(
            container.loaded
            and (
                _owned_session(self.window)
                or _panel_focused(self.window)
                or _preview_open(self.window)
            )
        )


class MdglanceScrollCommand(sublime_plugin.TextCommand):
    """The arrow keys, Page Up and Page Down, and Home and End in the preview
    or the panel. `by` is `lines`, `pages` or `document`."""

    def run(self, edit, by="lines", forward=True):
        if container.loaded:
            container.scroll_surface(self.view.id(), str(by), bool(forward))


class MdglanceCopySelectionCommand(sublime_plugin.TextCommand):
    """Copy in a preview: the text of the blocks selected by clicking.

    The editor's own `copy` is turned into this one for a preview (see
    `on_text_command`), so the key, the Edit menu and the context menu all
    reach it. With nothing selected it says how to select, and leaves the
    clipboard alone: the plain `copy` of an empty buffer would empty it.
    """

    def run(self, edit):
        if not container.loaded:
            return
        text, count = container.usecases.selected_text(self.view.id())
        window = self.view.window()
        if not text:
            if window is not None:
                window.status_message(
                    "Click text in the preview to select it; Shift+click to extend"
                )
            return
        sublime.set_clipboard(text)
        if window is not None:
            window.status_message(
                "Copied {} block{} from the preview".format(
                    count, "" if count == 1 else "s"
                )
            )


class MdglanceSelectAllCommand(sublime_plugin.TextCommand):
    """Select All in a preview selects every block, for Copy to take."""

    def run(self, edit):
        if container.loaded:
            container.usecases.select_all(self.view.id())


class MdglanceClearSelectionCommand(sublime_plugin.TextCommand):
    """Escape in a preview with blocks selected."""

    def run(self, edit):
        if container.loaded:
            container.usecases.clear_selection(self.view.id())


class MdglanceNavigateCommand(sublime_plugin.WindowCommand):
    def run(self, token="", slug="", event=None):
        if container.loaded:
            container.panel.navigate(self.window, token, slug=slug)


class MdglanceGoToHeadingCommand(sublime_plugin.WindowCommand):
    """The preview's headings in a quick panel over it.

    Sublime Text has no surface that floats over a view and stays there, so
    the floating table of contents is one you call up: it opens on the section
    being read, scrolls the preview as you move through it, and Escape puts
    the preview back. See ADR 0027.
    """

    def run(self):
        if not container.loaded:
            return
        overlay = container.usecases.heading_overlay(self.window)
        if overlay is None:
            return

        def on_highlight(index):
            container.usecases.show_heading(overlay, index)

        def on_done(index):
            if index < 0:
                container.usecases.dismiss_heading_overlay(overlay)
            else:
                container.usecases.choose_heading(overlay, index)

        self.window.show_quick_panel(
            list(overlay.labels),
            on_done,
            selected_index=overlay.selected,
            on_highlight=on_highlight,
            placeholder="Go to heading",
        )

    def is_enabled(self):
        return bool(
            container.loaded and container.usecases.heading_overlay(self.window)
        )


# Every keystroke would otherwise cost a full minihtml layout.
FIND_DELAY_MS = 150
# The open Find in preview panel: its view, and a counter that retires the
# searches a later keystroke has made stale.
_find = {"panel": None, "pending": 0}


def _find_report(window, text):
    if text:
        window.status_message(text)


def _find_panel_text():
    panel = _find["panel"]
    if panel is None or not panel.is_valid():
        return None
    return panel.substr(sublime.Region(0, panel.size()))


class MdglanceFindCommand(sublime_plugin.WindowCommand):
    """Find in preview: search the rendered text, not the source.

    The preview is an empty buffer under one phantom, so Sublime Text's Find
    panel has nothing to search. This opens an input panel instead; matches
    are marked as you type, Enter and Shift+Enter step through them, and
    Escape takes the marks away and leaves the preview where it is.
    """

    def run(self):
        if not container.loaded or not container.usecases.find_available(self.window):
            return
        window = self.window
        usecases = container.usecases

        def search(text):
            _find["pending"] += 1
            _find_report(window, usecases.find(window, text))

        def on_change(text):
            _find["pending"] += 1
            token = _find["pending"]

            def later():
                if token == _find["pending"]:
                    _find_report(window, usecases.find(window, text))

            sublime.set_timeout(later, FIND_DELAY_MS)

        def finish():
            _find["pending"] += 1
            if panel.is_valid():
                panel.settings().erase(FIND_PANEL_KEY)
            if _find["panel"] is not None and _find["panel"].id() == panel.id():
                _find["panel"] = None
            usecases.find_close(window)

        def on_done(text):
            # Enter is bound to the next match while the panel is ours; this
            # runs only if that binding did not, and leaves the preview at
            # the match.
            search(text)
            finish()

        initial = usecases.find_query(window)
        panel = window.show_input_panel(
            "Find in preview:", initial, on_done, on_change, finish
        )
        panel.settings().set(FIND_PANEL_KEY, True)
        panel.sel().clear()
        panel.sel().add(sublime.Region(0, panel.size()))
        _find["panel"] = panel
        if initial:
            search(initial)

    def is_enabled(self):
        return bool(
            container.loaded and container.usecases.find_available(self.window)
        )


class MdglanceFindNextCommand(sublime_plugin.WindowCommand):
    """The next match, or the previous one with `forward` false.

    From inside the panel, text typed faster than the search delay is looked
    for first. From a preview with no panel open, it opens one.
    """

    def run(self, forward=True):
        if not container.loaded:
            return
        text = _find_panel_text()
        if text is None:
            self.window.run_command("mdglance_find")
            return
        usecases = container.usecases
        if text != usecases.find_query(self.window):
            _find["pending"] += 1
            _find_report(self.window, usecases.find(self.window, text))
            return
        _find_report(self.window, usecases.find_step(self.window, forward))


class MdglanceOpenRelativeCommand(sublime_plugin.WindowCommand):
    def run(self, token="", path=-1, event=None):
        container.usecases.open_relative(self.window, token, path)


def _library_report():
    from ..renderer.markdown_engine import LIBRARIES

    report = {}
    for module_name, library in LIBRARIES:
        try:
            module = importlib.import_module(module_name)
        except Exception as error:  # an import can fail with anything
            report[library] = {"error": "{}: {}".format(type(error).__name__, error)}
            continue
        report[library] = {
            "version": str(getattr(module, "__version__", "")),
            "location": os.path.dirname(getattr(module, "__file__", "") or ""),
        }
    return report


class MdglanceCopyDiagnosticsCommand(sublime_plugin.WindowCommand):
    def run(self):
        settings = container.settings.get()
        payload = {
            "package": "MarkdownGlance",
            "version": "0.11.0",
            "sublime_build": sublime.version(),
            "platform": sublime.platform(),
            "architecture": sublime.arch(),
            "python": platform.python_version(),
            "settings": {
                "update_delay_ms": settings.update_delay_ms,
                "enable_mermaid": settings.enable_mermaid,
                "mermaid_timeout_seconds": settings.mermaid_timeout_seconds,
                # As for the SVG renderer: found or not, never the path.
                "mermaid_renderer_found": container.mermaid_renderer_found(),
                "enable_math": settings.enable_math,
                "allow_insecure_remote_images": settings.allow_insecure_remote_images,
                "remote_timeout_seconds": settings.remote_timeout_seconds,
                "remote_max_bytes": settings.remote_max_bytes,
                "remote_max_dimension": settings.remote_max_dimension,
                "enable_svg": settings.enable_svg,
                "svg_timeout_seconds": settings.svg_timeout_seconds,
                # Whether a renderer was found, not where it is: the path is
                # the user's, and "my SVGs do not appear" only needs the
                # boolean.
                "svg_renderer_found": container.svg_renderer_found(),
                "enable_syntax_highlighting": settings.enable_syntax_highlighting,
                # A `Packages/...` name, never a path on the user's disk.
                "color_scheme": settings.color_scheme,
                "toc_minimum_length": settings.toc_minimum_length,
                "toc_minimum_headings": settings.toc_minimum_headings,
                "debug_logging": settings.debug_logging,
            },
            "recent_stages": list(container.recent_stages),
            # Python render cost and Sublime paint cost for the last few
            # repaints. A `skipped` paint is one the backend dropped because
            # the HTML had not changed.
            "recent_renders": list(container.recent_renders),
            "recent_paints": list(container.recent_paints),
            # The last render or snapshot failure with its traceback, or None.
            "last_error": container.last_error,
            # The last time fenced code could not be tokenised, or None. Such
            # a block is shown plain rather than failing the render.
            "highlighter_error": container.highlighter.last_error
            if container.highlighter is not None
            else None,
            # Which Markdown and pymdown-extensions this host imports, from
            # where -- or why it cannot. `find_spec` at load only says the
            # module exists; an import is what a render actually does.
            "libraries": _library_report(),
        }
        sublime.set_clipboard(json.dumps(payload, indent=2, sort_keys=True))
        sublime.status_message("MarkdownGlance diagnostics copied")


class MdglanceOpenInBrowserCommand(sublime_plugin.WindowCommand):
    """Write the document as a standalone page and hand it to the browser.

    The preview stays in the editor; this is for the moment a page has to be
    seen the way a browser lays it out, or sent to someone. The page is the
    parser's own output, unsanitised, since it is the user's file opened
    locally, and it goes under the temporary directory, one file per source
    path.
    """

    def run(self):
        import hashlib
        import pathlib
        import tempfile
        import webbrowser

        if libraries_missing():
            return
        from ..renderer.export import standalone_html

        view = self.window.active_view()
        if view is None:
            return
        source = view.substr(sublime.Region(0, view.size()))
        name = view.file_name() or ""
        title = os.path.basename(name) or "Untitled"
        page = standalone_html(source, title, os.path.dirname(name))
        # The page may hold an unsaved buffer, so the directory and the file
        # are private to the user on hosts that honour modes; the file is
        # created fresh each time rather than followed if something else has
        # put an entry under that name.
        directory = os.path.join(tempfile.gettempdir(), "MarkdownGlance")
        stem = os.path.splitext(title)[0]
        digest = hashlib.sha1((name or str(view.id())).encode("utf-8")).hexdigest()[:8]
        target = os.path.join(directory, "{}-{}.html".format(stem, digest))
        try:
            os.makedirs(directory, mode=0o700, exist_ok=True)
            if os.path.lexists(target):
                os.remove(target)
            descriptor = os.open(
                target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600
            )
            with os.fdopen(descriptor, "w", encoding="utf-8") as sink:
                sink.write(page)
        except OSError as error:
            sublime.error_message(
                "MarkdownGlance could not write the page for the browser.\n\n"
                "{}\n\n{}".format(target, error)
            )
            return
        if webbrowser.open(pathlib.Path(target).as_uri()):
            sublime.status_message(
                "MarkdownGlance: opened {} in the browser".format(title)
            )
        else:
            sublime.error_message(
                "MarkdownGlance wrote the page but no browser could be started. "
                "Open it yourself:\n\n{}".format(target)
            )

    def is_enabled(self):
        view = self.window.active_view()
        return bool(view and view.match_selector(0, "text.html.markdown"))


class MdglanceRunContractTestsCommand(sublime_plugin.WindowCommand):
    def run(self):
        from ..presentation.phantom_view import PhantomViewBackend

        backend = PhantomViewBackend()
        original_layout = self.window.layout()
        dummy = None
        handle = None
        results = []
        try:
            if self.window.num_groups() < 2:
                self.window.set_layout(
                    {
                        "cols": [0.0, 0.5, 1.0],
                        "rows": [0.0, 1.0],
                        "cells": [[0, 0, 1, 1], [1, 0, 2, 1]],
                    }
                )
            self.window.focus_group(1)
            dummy = self.window.new_file()
            dummy.set_scratch(True)
            dummy.set_name("MarkdownGlance contract user sheet")
            self.window.focus_group(0)
            handle = backend.create(self.window, 0, "Contract preview", "contract")
            backend.update(handle, '<h1 id="top">Top</h1><p>Body</p>')
            backend.set_heading_ratios(handle, {"top": 0.0})
            assert backend.is_alive(handle)
            assert (
                backend.owner_of(
                    next(
                        sheet
                        for sheet in self.window.sheets()
                        if sheet.view() is not None
                        and sheet.view().id() == handle.id
                    )
                )
                == "contract"
            )
            assert handle in backend.live_handles(self.window)
            assert backend.navigate(handle, "top")
            backend.move(handle, 1)
            assert backend.group_of(handle) == 1
            self.window.focus_group(0)
            backend.restore_scroll(handle, 0.0)
            assert backend.scroll_ratio(handle) == 0.0
            assert self.window.active_group() == 0
            backend.focus(handle)
            assert self.window.active_sheet().view().id() == handle.id
            backend.set_title(handle, "Contract renamed")
            results.append({"backend": "phantom_view", "result": "pass"})
        except Exception as error:
            results.append(
                {"backend": "phantom_view", "result": "fail", "error": repr(error)}
            )
        finally:
            if handle is not None and backend.is_alive(handle):
                backend.close(handle)
            if dummy is not None and dummy.window() is not None:
                dummy.close()
            self.window.set_layout(original_layout)
            path = os.path.join(
                sublime.packages_path(),
                "MarkdownGlance",
                "docs",
                "verification",
                "st{}-contract.json".format(sublime.version()),
            )
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as output:
                json.dump(results, output, indent=2, sort_keys=True)
                output.write("\n")
            sublime.status_message("MarkdownGlance contract results: {}".format(path))


class MdglanceRunBenchmarkCommand(sublime_plugin.WindowCommand):
    def run(self):
        from MarkdownGlance.tests.benchmark import run

        package_root = os.path.join(sublime.packages_path(), "MarkdownGlance")
        result = run(package_root)
        result["sublime_build"] = sublime.version()
        path = os.path.join(
            package_root,
            "docs",
            "verification",
            "st{}-benchmark.json".format(sublime.version()),
        )
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as output:
            json.dump(result, output, indent=2, sort_keys=True)
            output.write("\n")
        sublime.status_message("MarkdownGlance benchmark: {}".format(path))
