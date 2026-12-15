import json
import os.path
import time
import traceback
from typing import Optional

import sublime

from ..application.errors import describe
from ..application.panel import PanelController
from ..application.ports import SurfaceHandle
from ..application.render_pipeline import render
from ..application.scheduler import GenerationScheduler
from ..application.session import CloseCause, PreviewSession
from ..application.session_manager import SessionManager
from ..application.usecases import UseCases, gesture_for
from ..assets import (
    AssetCache,
    AssetResolver,
    ImageFetcher,
    MermaidRenderer,
    NetworkPolicy,
    SvgRasteriser,
)
from ..domain.contracts import RenderRequest, ThemeSnapshot
from ..domain.paths import HOST
from ..presentation import window_record
from ..presentation.layout import LayoutOwner
from ..presentation.phantom_view import OWNER_KEY, PhantomViewBackend
from ..renderer import selection
from ..renderer.errors import ERROR_NOTE, LIBRARIES_NOTE
from ..renderer.markdown_engine import library_failure
from ..renderer.stylesheet import line_px, root_font_px
from ..renderer.tables import budgets
from .clock import SublimeClock
from .executors import OwnedExecutors
from .highlighter import SyntaxHighlighter
from .settings import SettingsAdapter
from .source_access import caret_row, read_source, reveal_line
from .theme import theme_snapshot

# ST reports no view-resize event, so a maximised or dragged window is noticed
# by polling. Only a change in the table budget triggers a re-render.
VIEWPORT_POLL_MS = 500

# How many of each timing to keep for `mdglance_copy_diagnostics`.
TIMING_HISTORY = 20

# Two clicks on one block this close together are a double click, which keeps
# it selected rather than taking it away again.
DOUBLE_CLICK_S = 0.5


def _window(window_id: int):
    return next(
        (window for window in sublime.windows() if window.id() == window_id), None
    )


class Container:
    def __init__(self) -> None:
        self.loaded = False
        self.backend = None
        self.layout = None
        self.manager = None
        self.panel = None
        self.scheduler = None
        self.usecases = None
        self.settings = None
        self.executors = None
        self.resolver = None
        self.rasteriser = None
        self.mermaid_renderer = None
        self.highlighter = None
        self.clock = None
        self.policy_revision = 0
        # Goto Anything views shown in a preview's or panel's pane, to be
        # moved beside the source if Enter keeps them. See `place`.
        self._unplaced = set()
        self.recent_stages = []
        # Rolling windows of what each half of a repaint cost. `recent_renders`
        # is Python -- parse, table rewrite, serialise -- on the render pool.
        # `recent_paints` is what Sublime charged for the minihtml layout, and
        # it is the only view of that cost there is from here.
        self.recent_renders = []
        self.recent_paints = []
        # The last failure's stage, one-line description and traceback, for
        # `mdglance_copy_diagnostics`: the card in the preview shows the line,
        # an issue needs the frames.
        self.last_error = None
        self._theme_callbacks = {}
        # The last block clicked, to tell a double click (ADR 0030).
        self._last_click = None

    def build(self) -> None:
        if self.loaded:
            return
        self.clock = SublimeClock()
        self.executors = OwnedExecutors()
        self.backend = PhantomViewBackend(self.record_paint, self.fence_syntax)
        self.layout = LayoutOwner()
        self.settings = SettingsAdapter(self._settings_changed)
        cache = AssetCache()
        # One rasteriser for both halves, so that the renderer is looked up
        # once and a local drawing and a remote badge are drawn the same way.
        self.rasteriser = SvgRasteriser()
        self.mermaid_renderer = MermaidRenderer()
        self.highlighter = SyntaxHighlighter()
        self.resolver = AssetResolver(
            cache,
            ImageFetcher(self.rasteriser),
            self.policy,
            self.executors.network,
            lambda callback: sublime.set_timeout(callback, 0),
            lambda key, waiters: self.scheduler.asset_available(key, waiters),
            self.rasteriser,
            self.mermaid_renderer,
        )
        self.manager = SessionManager(
            self.backend,
            self.layout,
            self.resolver,
            _window,
            self.session_closed,
            lambda surface_id: self.panel is not None
            and self.panel.owns_surface(surface_id),
            lambda stage, session: self.usecases.show(stage, session),
        )
        self.scheduler = GenerationScheduler(
            self.manager.get,
            self.snapshot,
            self.render,
            self.present,
            self.present_error,
            self.executors.render,
            self.clock,
            lambda callback: sublime.set_timeout(callback, 0),
            self.report_failure,
        )
        base_css = sublime.load_resource(
            "Packages/MarkdownGlance/resources/preview.css"
        )
        self.panel = PanelController(
            self.backend,
            self.layout,
            self.clock,
            _window,
            self.settings.get,
            self.theme,
            read_source,
            caret_row,
            reveal_line,
            base_css,
            lambda surface_id: self.manager.for_surface(surface_id),
            lambda window_id, buffer_id, slug: self.usecases.scroll_preview(
                window_id, buffer_id, slug
            ),
            window_record,
        )
        self.usecases = UseCases(
            self.manager,
            self.scheduler,
            self.backend,
            self.layout,
            self.snapshot,
            self.settings.get,
            self.theme,
            self.observe_theme,
            base_css,
            self.panel,
            window_record,
        )
        self.loaded = True
        for window in sublime.windows():
            self.reconcile(window)
            # The file in front when Sublime Text starts was activated before
            # the plugin could hear it, so `auto_open_preview` asks here, once
            # the restore above has had its turn. A file still loading is
            # asked about again when its load completes.
            self.usecases.auto_open(window.active_view())
        self._watch_viewports()

    def reconcile(self, window) -> None:
        """Both registries sweep the same window; the panel's must run first
        so that its surfaces are still claimed when the preview sweep looks.

        The restore runs before either, and is about a window rather than a
        surface: it fills the panes a *previous* process left behind, or takes
        them away, neither of which the two registries can see -- nothing in
        the window is theirs to find.
        """
        self.usecases.restore(window)
        self.panel.reconcile(window)
        self.usecases.reconcile(window)

    def place(self, view) -> None:
        """Move a file just opened into the preview's or panel's pane back
        beside its source. See ADR 0029.

        Sublime Text opens a file in the active group, and clicking the
        preview or the panel makes theirs active, so a file opened from the
        sidebar, Goto Anything or `Ctrl+N` landed behind the surface. Only a
        view being *opened* is moved -- this runs from `on_new` and `on_load`
        -- so a tab the user drags into one of those panes stays there.
        """
        window = view.window()
        if window is None or view.element() is not None:
            return
        settings = view.settings()
        if settings.get("is_widget") or settings.has(OWNER_KEY):
            return
        group, _ = window.get_view_index(view)
        home = self.layout.home_group(window, group)
        if home is None:
            return
        sheet = view.sheet()
        if sheet is not None and sheet.is_transient():
            # Goto Anything's, shown while the user types. Moved now, it would
            # become a tab of its own and Escape would no longer close it, so
            # it waits for Enter: see `place_kept`.
            self._unplaced.add(view.id())
            return
        # A sidebar single click's semi-transient view becomes a permanent tab
        # when it is moved; there is no API to open one in another group.
        # Only the first click from the preview or panel pays that: the focus
        # is beside the source afterwards, so the next click opens there.
        was_active = window.active_view() == view
        beside = window.active_view_in_group(home)
        index = (
            window.get_view_index(beside)[1] + 1
            if beside is not None
            else len(window.views_in_group(home))
        )
        window.set_view_index(view, home, index)
        if was_active:
            window.focus_view(view)

    def place_kept(self, view) -> None:
        """A Goto Anything view kept with Enter goes beside the source.

        Enter keeps the transient view it was showing and activates it again
        (ADR 0026), so this runs from every activation and acts only on a view
        `place` set aside that is no longer transient. Escape closes one
        instead, and `forget_placement` drops it.
        """
        if view.id() not in self._unplaced:
            return
        sheet = view.sheet()
        if sheet is not None and sheet.is_transient():
            return
        self._unplaced.discard(view.id())
        self.place(view)

    def forget_placement(self, view_id: int) -> None:
        self._unplaced.discard(view_id)

    def svg_renderer_found(self) -> bool:
        """Whether an SVG in a document would be drawn, for diagnostics."""
        if self.rasteriser is None or self.settings is None:
            return False
        return self.rasteriser.backend(self.settings.get()) is not None

    def mermaid_renderer_found(self) -> bool:
        """Whether a diagram would be drawn locally, for diagnostics."""
        if self.mermaid_renderer is None or self.settings is None:
            return False
        return self.mermaid_renderer.backend(self.settings.get()) is not None

    def theme(self, source) -> ThemeSnapshot:
        """What a preview of `source` is painted in: its own scheme, or the
        one the `color_scheme` setting names. Everything that paints asks here.
        """
        return theme_snapshot(source, self.settings.get().color_scheme)

    def policy(self) -> NetworkPolicy:
        return NetworkPolicy(self.settings.get(), self.policy_revision)

    def snapshot(self, session: PreviewSession, generation: int) -> RenderRequest:
        self.record_stage("snapshot")
        window = _window(session.window_id)
        if window is None:
            raise RuntimeError("source window is gone")
        # A file Goto Anything is showing while the user types is a transient
        # view, which `views()` leaves out unless asked; the preview follows
        # it there like any other focused document.
        source = next(
            (
                view
                for view in window.views(include_transient=True)
                if view.buffer_id() == session.source_buffer_id
            ),
            None,
        )
        if source is None:
            raise RuntimeError("source view is gone")
        folders = window.folders()
        session.base_path = (
            os.path.dirname(source.file_name())
            if source.file_name()
            else HOST.normalise(folders[0]) if folders else None
        )
        session.theme = self.theme(source)
        session.settings = self.settings.get()
        # Zoom and the table budget belong to the pane the document is shown
        # in, not to the document, so they come off the stage.
        stage = self.manager.stage(session.window_id)
        zoom = stage.zoom if stage is not None else 1.0
        viewport_width = self._viewport_width(stage)
        if stage is not None:
            stage.table_budget = self._table_budget(stage, viewport_width)
        return RenderRequest(
            session.id,
            generation,
            source.substr(sublime.Region(0, source.size())),
            session.base_path,
            zoom,
            session.settings,
            session.theme,
            session.action_token,
            viewport_width,
        )

    def _viewport_width(self, stage) -> float:
        handle = stage.surface if stage is not None else None
        if handle is None or not self.backend.is_alive(handle):
            return 0.0
        return self.backend.viewport_width(handle)

    def _table_budget(self, stage, viewport_width: float):
        return budgets(
            viewport_width,
            root_font_px(stage.zoom if stage is not None else 1.0),
            self.settings.get().table_max_columns,
        )

    def _watch_viewports(self) -> None:
        """Re-render the preview whose pane has been resized under it.

        One pane per window, so this is one measurement per window rather than
        one per document, and only the document on screen can be affected.
        """
        if not self.loaded:
            return
        for stage in self.manager.stages():
            if stage.table_budget is None or stage.showing is None:
                continue
            budget = self._table_budget(stage, self._viewport_width(stage))
            if budget != stage.table_budget:
                stage.table_budget = budget
                self.scheduler.request_render(stage.showing, "resize")
        sublime.set_timeout(self._watch_viewports, VIEWPORT_POLL_MS)

    def present(self, session, document) -> None:
        self.record_stage("present")
        self.usecases.present(session, document)

    def present_error(self, session, stage, message) -> None:
        self.record_stage("error:{}".format(stage.value))
        # A command loads the libraries before it opens a preview; one that
        # Sublime Text restores at startup renders without a command. If the
        # engine cannot be built, that is the failure, whatever the stage.
        note = LIBRARIES_NOTE if library_failure() is not None else ERROR_NOTE
        self.usecases.present_error(session, stage, message, note)

    def report_failure(self, session, stage, error) -> None:
        """Put the traceback where a reader can find it.

        The console always gets it, `debug_logging` or not: a preview that
        shows an error card and a console that says nothing about it was what
        issue #5 had to work with. The frames also go into the diagnostics,
        which is what an issue report carries.
        """
        frames = traceback.format_exception(type(error), error, error.__traceback__)
        self.last_error = {
            "stage": stage.value,
            "message": describe(error),
            "traceback": "".join(frames).rstrip().splitlines(),
        }
        print(
            "MarkdownGlance: {} failed for {}\n{}".format(
                stage.value, session.id, "".join(frames).rstrip()
            )
        )

    def _settings_changed(self, render_required: bool, policy_changed: bool) -> None:
        if policy_changed:
            self.policy_revision += 1
        if self.usecases is not None:
            self.usecases.settings_changed(render_required, policy_changed)
        if self.panel is not None:
            self.panel.settings_changed()

    def record_stage(self, stage: str) -> None:
        self.recent_stages.append(stage)
        del self.recent_stages[:-TIMING_HISTORY]

    def render(self, request: RenderRequest):
        """Render on the pool, timing the Python half of a repaint."""
        started = time.perf_counter()
        document = render(
            request, resolver=self.resolver, highlighter=self.highlighter
        )
        self.recent_renders.append(
            {
                "source_bytes": len(request.markdown),
                "html_bytes": len(document.body_html),
                "ms": round((time.perf_counter() - started) * 1000.0, 1),
            }
        )
        del self.recent_renders[:-TIMING_HISTORY]
        return document

    def fence_syntax(self, language: str):
        """The syntax fences naming `language` are coloured with, for a code
        block laid out as editor text (ADR 0032); None if there is none."""
        highlighter = self.highlighter
        return highlighter.syntax_for(language) if highlighter is not None else None

    def record_paint(
        self, handle, size: int, elapsed_ms: float, skipped: bool
    ) -> None:
        """Record what `PhantomSet.update` cost for one surface.

        This is wall clock around the Sublime call, so it measures the layout
        only to the extent Sublime does that work synchronously; if minihtml
        defers any of it to the next paint, that part lands outside the timer
        and the number here is a floor, not the whole cost.
        """
        self.recent_paints.append(
            {
                "role": self.backend.role_of(self._surface_view(handle)) or "unknown",
                "html_bytes": size,
                "ms": round(elapsed_ms, 1),
                "skipped": skipped,
            }
        )
        del self.recent_paints[:-TIMING_HISTORY]
        if self.settings is not None and self.settings.get().debug_logging:
            print(
                "MarkdownGlance: paint {} bytes in {:.1f} ms{}".format(
                    size, elapsed_ms, " (skipped, unchanged)" if skipped else ""
                )
            )

    def _surface_view(self, handle):
        window = _window(handle.window_id)
        if window is None:
            return None
        return next(
            (view for view in window.views() if view.id() == handle.id), None
        )

    def observe_theme(self, view, session_id: str) -> None:
        key = "mdglance.theme.{}".format(session_id)

        def changed() -> None:
            sublime.set_timeout(
                lambda: self.loaded and self.usecases.theme_changed(view), 0
            )

        view.settings().add_on_change(key, changed)
        self._theme_callbacks[session_id] = (view, key)

    def session_closed(self, session: PreviewSession) -> None:
        """Every path that ends a preview arrives here, so the panel learns
        that its table-of-contents half has nothing behind it any more."""
        callback = self._theme_callbacks.pop(session.id, None)
        if callback is not None:
            view, key = callback
            view.settings().clear_on_change(key)
        if self.panel is not None:
            self.panel.document_closed(session.window_id, session.source_buffer_id)

    def follow_link(self, view, href: str, event=None) -> None:
        """A link clicked on a surface, through `mdglance_link` (ADR 0031).

        `event` is Sublime's: the modifier keys held and where the click was.
        """
        window = view.window()
        if window is not None:
            self.handle_link(
                SurfaceHandle(self.backend.name, view.id(), window.id()), href, event
            )

    def handle_link(self, handle, href: str, event=None) -> None:
        window = _window(handle.window_id)
        if window is None or self.usecases is None:
            return
        if href.startswith("subl:"):
            command_and_args = href[len("subl:") :].split(" ", 1)
            command = command_and_args[0]
            try:
                args = (
                    json.loads(command_and_args[1])
                    if len(command_and_args) == 2
                    else {}
                )
            except (TypeError, ValueError):
                return
            # Both halves of the panel navigate through the same controller:
            # the table of contents by slug, the outline by source line.
            if command == "mdglance_navigate":
                self.panel.navigate(
                    window, args.get("token", ""), slug=args.get("slug", "")
                )
            elif command == "mdglance_outline_navigate":
                self.panel.navigate(
                    window, args.get("token", ""), line=args.get("line", -1)
                )
            elif command == "mdglance_open_relative":
                self.usecases.open_relative(
                    window, args.get("token", ""), args.get("path", -1)
                )
            return
        index = selection.index_of(href)
        if index >= 0:
            self.usecases.select_block(
                handle.id, index, self._gesture(handle.id, index, event)
            )
            return
        if href.startswith("#"):
            self.usecases.navigate_for_surface(handle.id, href[1:])
            return
        if href.startswith(("http://", "https://")):
            sublime.run_command("open_url", {"url": href})

    def _gesture(self, view_id: int, index: int, event=None) -> str:
        """What a click on block `index` of a preview does, from the keys held
        and the click before it."""
        held = (event or {}).get("modifier_keys") or {}
        now = time.monotonic()
        last, self._last_click = self._last_click, (view_id, index, now)
        repeated = (
            last is not None
            and last[:2] == (view_id, index)
            and now - last[2] < DOUBLE_CLICK_S
        )
        return gesture_for({key for key, down in held.items() if down}, repeated)

    def scroll_surface(self, surface_id: int, by: str, forward: bool) -> None:
        """A navigation key pressed in the preview or the panel.

        Each has a zoom of its own, and an arrow moves a line at that zoom.
        """
        stage = self.manager.stage_for_surface(
            surface_id
        ) or self.panel.stage_for_surface(surface_id)
        if stage is not None and stage.surface is not None:
            self.backend.scroll(stage.surface, by, forward, line_px(stage.zoom))

    def unload(self) -> None:
        if not self.loaded:
            return
        self.settings.detach()
        self.panel.close_all()
        self.manager.close_all(CloseCause.UNLOAD)
        self.executors.shutdown()
        self.loaded = False


container = Container()
