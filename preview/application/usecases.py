import os.path
from dataclasses import dataclass, replace
from typing import Callable, Optional, Tuple

from ..assets.math import formula_appearance
from ..assets.mermaid import diagram_appearance
from ..domain.contracts import (
    AssetKind,
    DiagnosticStage,
    PreviewDocument,
    PreviewMode,
    RenderSettings,
    ThemeSnapshot,
)
from ..domain.paths import HOST
from ..renderer import selection
from ..renderer.errors import ERROR_NOTE, error_card
from ..renderer.find import anchors_of, locate, status
from ..renderer.stylesheet import represent
from ..renderer.toc import heading_labels, reading_heading
from .ports import GroupRole
from .session import CloseCause, PreviewSession, SessionState
from .stage import FindState, SelectionState


class Gesture:
    """What a click on a block in the preview does to the selection."""

    # Select the block alone; a second click on it alone takes it away.
    CLICK = "click"
    # Shift: every block from the one clicked before to this one.
    EXTEND = "extend"
    # Ctrl, Cmd on macOS: add the block, or take it out.
    TOGGLE = "toggle"
    # The second click of a double click: the block stays selected.
    KEEP = "keep"


def gesture_for(held, repeated: bool) -> str:
    """The gesture a click on a block makes.

    `held` is the modifier keys down at the click, as Sublime names them in a
    click's event: `primary` is Ctrl, or Cmd on macOS. `repeated` is whether
    the same block was clicked a moment ago.
    """
    if "shift" in held:
        return Gesture.EXTEND
    if "primary" in held:
        return Gesture.TOGGLE
    return Gesture.KEEP if repeated else Gesture.CLICK


def _has_asset(document: Optional[PreviewDocument], kind: AssetKind) -> bool:
    return document is not None and any(
        key.kind == kind for key in document.asset_dependencies
    )


def _baked_colours_stale(
    document: Optional[PreviewDocument], old: ThemeSnapshot, new: ThemeSnapshot
) -> bool:
    """Whether a theme change reaches a colour fixed when the document was parsed.

    A Mermaid diagram is baked for one background and a formula in one
    foreground; each is stale only when the part of the theme it can see has
    moved, and only when the document has one. Highlighted code carries the
    scheme's colour for every token, and can see all of it.
    """
    return (
        (
            diagram_appearance(new) != diagram_appearance(old)
            and _has_asset(document, AssetKind.MERMAID)
        )
        or (
            formula_appearance(new) != formula_appearance(old)
            and _has_asset(document, AssetKind.MATH)
        )
        or (new != old and document is not None and document.highlighted)
    )


@dataclass
class HeadingOverlay:
    """The headings a Go to Heading quick panel offers, and what it changed.

    Made when the panel opens and handed back with every highlight and with
    the final answer, so that each can check the preview is still showing the
    document the list was made from.
    """

    session_id: str
    surface_id: int
    slugs: Tuple[str, ...]
    labels: Tuple[str, ...]
    # The entry the panel opens on: the section being read.
    selected: int
    # Where the preview was, to go back to on Escape.
    scroll: float
    # The entry the preview is scrolled to, and whether a highlight moved it.
    shown: int = -1
    moved: bool = False


class UseCases:
    def __init__(
        self,
        manager,
        scheduler,
        backend,
        layout_owner,
        source_snapshot: Callable[[PreviewSession, int], object],
        settings_provider: Callable[[], RenderSettings],
        theme_provider: Callable[[object], ThemeSnapshot],
        theme_observer: Callable[[object, str], None],
        base_css: str,
        panel=None,
        record=None,
    ) -> None:
        self.manager = manager
        self.scheduler = scheduler
        self.backend = backend
        self.layout_owner = layout_owner
        self.source_snapshot = source_snapshot
        self.settings_provider = settings_provider
        self.theme_provider = theme_provider
        self.theme_observer = theme_observer
        self.base_css = base_css
        # The panel beside the preview. It owns its own surface and its own
        # lifetime; a render only hands it the headings it produced.
        self.panel = panel
        # What this window leaves behind for the process after it: the groups
        # (written by the layout owner) and the document on them. See ADR 0018.
        self.record = record
        # The views `auto_open_preview` has already acted for, by view id: it
        # acts once per view, so that a preview closed by hand stays closed.
        self._auto_opened = set()

    def _is_markdown(self, view) -> bool:
        return bool(view and view.match_selector(0, "text.html.markdown"))

    def _source_name(self, view) -> str:
        return view.name() or os.path.basename(view.file_name() or "") or "Untitled"

    def _base_path(self, view, window) -> Optional[str]:
        if view.file_name():
            return os.path.dirname(view.file_name())
        folders = window.folders() if window is not None else []
        return HOST.normalise(folders[0]) if folders else None

    def _active_view_id(self, sheet) -> Optional[int]:
        # A sheet carries its own id, distinct from the id of the view inside
        # it. Surfaces are keyed by view id, so always take the sheet's view.
        view = sheet.view() if sheet is not None else None
        return view.id() if view is not None else None

    def _session_for_active(self, window) -> Optional[PreviewSession]:
        sheet = window.active_sheet()
        if sheet is not None:
            view = sheet.view()
            if view is not None:
                session = self.manager.for_surface(view.id())
                if session is not None:
                    return session
                return self.manager.for_source(window.id(), view.buffer_id())
        return None

    def _session_for_action_token(self, window, token: str) -> Optional[PreviewSession]:
        if not token:
            return None
        return next(
            (
                session
                for session in self.manager.sessions_in(window.id())
                if session.action_token == token
            ),
            None,
        )

    def _create(self, window, source) -> PreviewSession:
        """A document the window can show. It has no surface of its own."""
        source_group, _ = window.get_view_index(source)
        session = self.manager.new_session(
            window.id(),
            source.buffer_id(),
            source.sheet().id(),
            source_group,
            self._source_name(source),
        )
        session.settings = self.settings_provider()
        session.theme = self.theme_provider(source)
        self.theme_observer(source, session.id)
        session.base_path = self._base_path(source, window)
        session.state = SessionState.RENDERING
        self.scheduler.request_render(session.id, "open")
        return session

    def _open_surface(
        self, window, stage, source_group: int, focus: bool, group: Optional[int] = None
    ) -> None:
        """Make the window's one preview surface, in the group its mode wants.

        `group` names a pane that is already there -- the one a previous
        process left behind, on the restore path -- and is adopted rather than
        split off, so that it is released and collapsed like any other.
        """
        # `new_file` focuses the view it makes, and splitting a group off
        # focuses the new, empty group, so a surface the user did not ask for
        # has to put the focus back where it found it -- read before either.
        was_focused = None if focus else window.active_view()
        if group is not None:
            self.layout_owner.adopt(window, group, GroupRole.PREVIEW, stage.id)
        elif stage.mode == PreviewMode.SIDE_BY_SIDE:
            group = self.layout_owner.acquire(
                window, source_group, GroupRole.PREVIEW, stage.id
            )
        else:
            group = source_group
        stage.surface = self.backend.create(window, group, "Preview", stage.id)
        self.backend.set_role(stage.surface, "preview")
        if focus:
            self.backend.focus(stage.surface)
        elif was_focused is not None:
            window.focus_view(was_focused)

    def show(self, stage, session: PreviewSession) -> None:
        """Put a document on the stage.

        The manager decides which document; this paints it. Everything the
        surface carries belongs to the document going on it -- the title, the
        heading ratios navigation uses, the colour scheme -- so all of it is
        reasserted here rather than at creation.
        """
        outgoing = self.manager.get(stage.showing) if stage.showing else None
        if outgoing is not None and stage.surface is not None:
            stage.scroll[outgoing.id] = self.backend.scroll_ratio(stage.surface)
        stage.showing = session.id
        if stage.find is not None and stage.find.session_id != session.id:
            stage.find = None
        if stage.selection is not None and stage.selection.session_id != session.id:
            stage.selection = None
        if stage.surface is None or not self.backend.is_alive(stage.surface):
            return
        self.backend.set_title(
            stage.surface, "Preview: {}".format(session.source_name)
        )
        document = session.last_document
        self.backend.set_heading_ratios(
            stage.surface,
            {head.slug: head.position_ratio for head in document.headings}
            if document is not None
            else {},
        )
        self._paint(stage, session, document.body_html if document else "")
        self.backend.restore_scroll(stage.surface, stage.scroll.get(session.id, 0.0))
        self._remember(stage, session)

    def _stage_focused(self, window, stage) -> bool:
        """True when the active view is the stage's own surface."""
        if stage is None or stage.surface is None:
            return False
        return self._active_view_id(window.active_sheet()) == stage.surface.id

    def open_side_by_side(self, window, source=None) -> None:
        self.reconcile(window)
        stage = self.manager.stage(window.id())
        if source is None and self._stage_focused(window, stage):
            # Asked for from inside the preview, and with no document named:
            # the one on it is the one that was meant.
            if stage.mode != PreviewMode.SIDE_BY_SIDE:
                self.switch_mode(stage, PreviewMode.SIDE_BY_SIDE)
            else:
                self.backend.focus(stage.surface)
            return
        source = source or window.active_view()
        if not self._is_markdown(source):
            return
        session = self.manager.for_source(
            window.id(), source.buffer_id()
        ) or self._create(window, source)
        if stage is None:
            stage = self.manager.open_stage(window.id(), PreviewMode.SIDE_BY_SIDE)
            source_group, _ = window.get_view_index(source)
            self._open_surface(window, stage, source_group, focus=True)
            self.show(stage, session)
            return
        if stage.mode != PreviewMode.SIDE_BY_SIDE:
            self.switch_mode(stage, PreviewMode.SIDE_BY_SIDE)
        self.show(stage, session)
        self.backend.focus(stage.surface)

    def toggle_full_screen(self, window) -> None:
        self.reconcile(window)
        stage = self.manager.stage(window.id())
        source = window.active_view()
        if stage is None:
            if not self._is_markdown(source):
                return
            stage = self.manager.open_stage(window.id(), PreviewMode.FULL_SCREEN)
            session = self.manager.for_source(
                window.id(), source.buffer_id()
            ) or self._create(window, source)
            source_group, _ = window.get_view_index(source)
            self._open_surface(window, stage, source_group, focus=True)
            self.show(stage, session)
            return
        if stage.mode == PreviewMode.SIDE_BY_SIDE:
            self.switch_mode(stage, PreviewMode.FULL_SCREEN)
            return
        if self._stage_focused(window, stage):
            # The preview stands in for the source in this mode, so the second
            # press from inside it is how the user gets their file back.
            session = self.manager.get(stage.showing) if stage.showing else None
            back_to = self._find_source(session) if session else None
            self.manager.close_preview(window.id())
            if back_to is not None:
                window.focus_view(back_to)
        elif stage.surface is not None:
            self.backend.focus(stage.surface)

    def switch_mode(self, stage, mode: PreviewMode) -> None:
        if stage.mode == mode or stage.surface is None:
            return
        window = self.manager.window_for_id(stage.window_id)
        if window is None:
            return
        session = self.manager.get(stage.showing) if stage.showing else None
        source_group = self._source_group(window, session, stage)
        self.backend.move(stage.surface, source_group)
        self.layout_owner.release_all(window, stage.id, restore=True)
        if mode == PreviewMode.SIDE_BY_SIDE:
            group = self.layout_owner.acquire(
                window, source_group, GroupRole.PREVIEW, stage.id
            )
            self.backend.move(stage.surface, group)
        stage.mode = mode
        self.backend.focus(stage.surface)
        if session is not None:
            self.represent(session)

    def _source_group(self, window, session, stage) -> int:
        """Where the showing document's own view is, read live.

        The number recorded when the session opened goes stale the moment the
        user drags the source tab to another group.
        """
        source = self._find_source(session) if session is not None else None
        if source is not None:
            group, _ = window.get_view_index(source)
            return group
        return session.source_group if session is not None else 0

    def _paint(self, stage, session: PreviewSession, body_html: str) -> None:
        """Repaint the stage, reasserting the source's colour scheme first.

        The scheme has to travel with every paint rather than being set once at
        creation: `markdownediting: select color scheme` moves it under a
        preview that is already open.
        """
        if stage.surface is None:
            return
        body_html = self._mark_found(stage, session, body_html)
        # After Find: its marks are placed by offsets into the plain body.
        body_html = self._mark_selected(stage, session, body_html)
        self.backend.apply_theme(stage.surface, session.theme)

        def styled(html: str) -> str:
            return represent(
                html,
                session.theme,
                stage.zoom,
                self.base_css,
                font_family=session.settings.font_family,
            )

        live = self._live_block(stage, session, body_html)
        if live is not None:
            above, below, block = live
            self.backend.update_live(
                stage.surface,
                styled(above),
                styled(below),
                block.text,
                block.kind,
                stage.zoom,
                block.language,
            )
            return
        self.backend.update(stage.surface, styled(body_html))

    def _live_block(self, stage, session: PreviewSession, body_html: str):
        """The body either side of the block laid out as editor text, and the
        block; None when no block is (ADR 0032)."""
        chosen = self._selection(stage, session)
        if chosen is None or not chosen.live or len(chosen.blocks) != 1:
            return None
        index = next(iter(chosen.blocks))
        halves = selection.split(body_html, index)
        if halves is None:
            # Painted whole after all: Copy must then be the preview's again.
            stage.selection = replace(chosen, live=False)
            return None
        return halves[0], halves[1], session.last_document.blocks[index]

    def _mark_found(self, stage, session: PreviewSession, body_html: str) -> str:
        """The body with a Find in preview's matches marked, if one is open.

        Every paint goes through here, so an edit, a zoom or a theme change
        under an open Find keeps its marks; the matches are looked for again
        only when the body itself changed.
        """
        find = stage.find
        if find is None or find.session_id != session.id or not body_html:
            return body_html
        matches = find.matches
        if matches is None or matches.body_html is not body_html:
            document = session.last_document
            matches = locate(
                body_html,
                find.query,
                anchors_of(document.headings) if document is not None else {},
            )
            find.matches = matches
        if not len(matches):
            return body_html
        find.current = min(find.current, len(matches) - 1)
        return matches.mark(find.current)

    def _find_stage(self, window):
        """The stage of the focused preview, and the document on it."""
        stage = self.manager.stage(window.id())
        if stage is None or stage.surface is None or not stage.showing:
            return None, None
        session = self.manager.get(stage.showing)
        if session is None or session.last_document is None:
            return None, None
        return stage, session

    def find_available(self, window) -> bool:
        """Whether Find in preview has something to search: the focus is on a
        preview with a document on it."""
        stage, _ = self._find_stage(window)
        return stage is not None and self._stage_focused(window, stage)

    def find_query(self, window) -> str:
        stage, _ = self._find_stage(window)
        return stage.last_query if stage is not None else ""

    def find(self, window, query: str) -> str:
        """Look for `query`, starting at the top of the viewport. Returns the
        status line to show. Asking again for what is already found is a no-op,
        so the panel can report every change it sees."""
        stage, session = self._find_stage(window)
        if stage is None:
            return ""
        find = stage.find
        if find is not None and find.session_id == session.id and find.query == query:
            return status(len(find.matches or ()), find.current, query)
        stage.last_query = query
        if not query.strip():
            stage.find = None
            self.represent(session)
            return ""
        find = FindState(session.id, query)
        stage.find = find
        document = session.last_document
        find.matches = locate(
            document.body_html, query, anchors_of(document.headings)
        )
        top, _ = self.backend.viewport_ratios(stage.surface)
        find.current = find.matches.first_from(top)
        self.represent(session)
        self._reveal_found(stage)
        return status(len(find.matches), find.current, query)

    def find_step(self, window, forward: bool = True) -> str:
        """Go to the next match, or the previous one, wrapping at the ends."""
        stage, session = self._find_stage(window)
        find = stage.find if stage is not None else None
        if find is None or find.session_id != session.id or find.matches is None:
            return ""
        count = len(find.matches)
        if count:
            find.current = (find.current + (1 if forward else -1)) % count
            self.represent(session)
            self._reveal_found(stage)
        return status(count, find.current, find.query)

    def find_close(self, window) -> None:
        """The panel closed: the marks go, the preview stays where it is."""
        stage, session = self._find_stage(window)
        if stage is None or stage.find is None:
            return
        stage.find = None
        self.represent(session)

    def _reveal_found(self, stage) -> None:
        """Scroll the current match into view, unless it is already well in it.

        The position is an estimate, so a match is put a third of the way down
        rather than at the edge, where a small error would hide it.
        """
        find = stage.find
        if find is None or not find.matches:
            return
        ratio = find.matches.ratios[find.current]
        top, bottom = self.backend.viewport_ratios(stage.surface)
        span = bottom - top
        if span > 0 and top + 0.1 * span <= ratio <= bottom - 0.2 * span:
            return
        self.backend.scroll_to_ratio(stage.surface, max(0.0, ratio - 0.3 * span))

    # -- Select and copy (ADR 0030) ----------------------------------------

    def _selection(self, stage, session: PreviewSession) -> Optional[SelectionState]:
        """The stage's selection, while it still means the document on it."""
        chosen = stage.selection
        document = session.last_document
        if (
            chosen is None
            or chosen.session_id != session.id
            or document is None
            or len(document.blocks) != chosen.count
        ):
            return None
        return chosen

    def _mark_selected(self, stage, session: PreviewSession, body_html: str) -> str:
        chosen = self._selection(stage, session)
        if chosen is None:
            stage.selection = None
            return body_html
        return selection.mark(body_html, chosen.blocks)

    def _surface_stage(self, surface_id: int):
        """The stage a preview surface belongs to, and the document on it."""
        stage = self.manager.stage_for_surface(surface_id)
        if stage is None or not stage.showing:
            return None, None
        session = self.manager.get(stage.showing)
        if session is None or session.last_document is None:
            return None, None
        return stage, session

    def select_block(
        self, surface_id: int, index: int, gesture: str = Gesture.CLICK
    ) -> None:
        """A block's text was clicked."""
        stage, session = self._surface_stage(surface_id)
        if stage is None:
            return
        count = len(session.last_document.blocks)
        if not 0 <= index < count:
            return
        current = self._selection(stage, session)
        chosen = set(current.blocks) if current is not None else set()
        anchor = current.anchor if current is not None else index
        # A click on a block alone lays it out as editor text, where a drag
        # selects characters (ADR 0032); a table is copied whole, as its cells.
        live = selection.promotable(session.last_document.blocks[index])
        if gesture == Gesture.EXTEND and current is not None:
            low, high = sorted((anchor, index))
            chosen = set(range(low, high + 1))
            live = False
        elif gesture == Gesture.TOGGLE:
            chosen ^= {index}
            anchor = index
            live = False
        elif gesture in (Gesture.KEEP, Gesture.EXTEND):
            chosen, anchor = {index}, index
        else:
            # A second click on the only selected block clears it. A live
            # block cannot be clicked: its text is the editor's.
            chosen = set() if chosen == {index} and not live else {index}
            anchor = index
        self._choose(stage, session, chosen, anchor, live and len(chosen) == 1)

    def select_all(self, surface_id: int) -> None:
        stage, session = self._surface_stage(surface_id)
        if stage is None:
            return
        count = len(session.last_document.blocks)
        self._choose(stage, session, set(range(count)), 0)

    def clear_selection(self, surface_id: int) -> None:
        stage, session = self._surface_stage(surface_id)
        if stage is not None and stage.selection is not None:
            self._choose(stage, session, set(), 0)

    def has_selection(self, surface_id: int) -> bool:
        stage, session = self._surface_stage(surface_id)
        return stage is not None and self._selection(stage, session) is not None

    def is_live(self, surface_id: int) -> bool:
        """Whether a block of this preview is laid out as editor text, where
        Copy and the rest are the editor's own (ADR 0032)."""
        stage, session = self._surface_stage(surface_id)
        chosen = self._selection(stage, session) if stage is not None else None
        return chosen is not None and chosen.live

    def selected_text(self, surface_id: int) -> Tuple[str, int]:
        """What copying puts on the clipboard, and how many blocks it is."""
        stage, session = self._surface_stage(surface_id)
        chosen = self._selection(stage, session) if stage is not None else None
        if chosen is None:
            return "", 0
        text = selection.copy_text(session.last_document.blocks, chosen.blocks)
        return text, len(chosen.blocks)

    def _choose(
        self, stage, session: PreviewSession, chosen, anchor: int, live: bool = False
    ) -> None:
        before = stage.selection
        stage.selection = (
            SelectionState(
                session.id,
                frozenset(chosen),
                anchor,
                len(session.last_document.blocks),
                live,
            )
            if chosen
            else None
        )
        if stage.selection != before:
            self.represent(session)

    def _showing_stage(self, session: PreviewSession):
        """The stage this document is on, or None while it is not on one.

        Everything that paints goes through here. A hidden document still
        renders -- an edit from Find in Files, a reload from disk, a settings
        change -- and its result must not land on a surface showing something
        else.
        """
        stage = self.manager.stage(session.window_id)
        return stage if stage is not None and stage.is_showing(session.id) else None

    def present(self, session: PreviewSession, document: PreviewDocument) -> None:
        stage = self._showing_stage(session)
        if stage is not None and self.backend.is_alive(stage.surface):
            self.backend.set_heading_ratios(
                stage.surface,
                {head.slug: head.position_ratio for head in document.headings},
            )
            self._paint(stage, session, document.body_html)
        if self.panel is not None:
            self.panel.document_rendered(
                session.window_id, session.source_buffer_id, document
            )

    def present_error(
        self,
        session: PreviewSession,
        diagnostic: DiagnosticStage,
        message: str,
        note: str = ERROR_NOTE,
    ) -> None:
        stage = self._showing_stage(session)
        if stage is None:
            return
        previous = session.last_document.body_html if session.last_document else ""
        self._paint(stage, session, "{}{}".format(
            error_card(diagnostic, message, note), previous
        ))

    def represent(self, session: PreviewSession) -> None:
        stage = self._showing_stage(session)
        if stage is not None and session.last_document is not None:
            self._paint(stage, session, session.last_document.body_html)

    def adjust_zoom(self, window, delta: float = 0.0, reset: bool = False) -> None:
        stage = self.manager.stage(window.id())
        if stage is None or self._session_for_active(window) is None:
            return
        # Zoom belongs to the pane, not to the document. With a surface each it
        # was per document and jumped every time you switched files.
        stage.zoom = 1.0 if reset else max(0.5, min(3.0, stage.zoom + delta))
        session = self.manager.get(stage.showing) if stage.showing else None
        if session is not None:
            self.represent(session)
            self._remember(stage, session)

    def scroll_preview(self, window_id: int, buffer_id: int, slug: str) -> bool:
        """Scroll a document's preview to one heading. The panel's click path."""
        return self._scroll(self.manager.for_source(window_id, buffer_id), slug)

    def navigate_for_surface(self, surface_id: int, slug: str) -> None:
        """A `#slug` link clicked inside the preview body."""
        session = self.manager.for_surface(surface_id)
        if self._scroll(session, slug) and self.panel is not None:
            self.panel.heading_shown(
                session.window_id, session.source_buffer_id, slug
            )

    def _scroll(self, session: Optional[PreviewSession], slug: str) -> bool:
        if session is None or session.last_document is None:
            return False
        stage = self._showing_stage(session)
        if stage is None or not any(
            heading.slug == slug for heading in session.last_document.headings
        ):
            return False
        return self.backend.navigate(stage.surface, slug)

    def heading_overlay(self, window) -> Optional[HeadingOverlay]:
        """What a Go to Heading quick panel over the focused preview lists.

        None unless the focus is on a preview whose document has headings: the
        source has Sublime Text's own Goto Symbol for the same list.
        """
        sheet = window.active_sheet()
        view = sheet.view() if sheet is not None else None
        session = self.manager.for_surface(view.id()) if view is not None else None
        if session is None or session.last_document is None:
            return None
        headings = tuple(session.last_document.headings)
        stage = self._showing_stage(session)
        if stage is None or not headings:
            return None
        top, bottom = self.backend.viewport_ratios(stage.surface)
        record = (
            self.panel.document(session.window_id, session.source_buffer_id)
            if self.panel is not None
            else None
        )
        selected = reading_heading(
            headings, top, bottom, record.active_slug if record else None
        )
        return HeadingOverlay(
            session.id,
            stage.surface.id,
            tuple(heading.slug for heading in headings),
            heading_labels(headings),
            selected,
            self.backend.scroll_ratio(stage.surface),
            shown=selected,
        )

    def _overlay_session(self, overlay: HeadingOverlay, index: int):
        """The session the overlay was made for, if it is still on screen and
        `index` is one of its entries."""
        session = self.manager.get(overlay.session_id)
        if session is None or not 0 <= index < len(overlay.slugs):
            return None
        stage = self._showing_stage(session)
        if stage is None or stage.surface.id != overlay.surface_id:
            return None
        return session

    def show_heading(self, overlay: HeadingOverlay, index: int) -> None:
        """An entry was highlighted: scroll the preview to it, and only that.

        The caret stays where it is until an entry is chosen, so that Escape
        has only the preview to put back. The entry the panel opens on is
        already the one being read, and is not scrolled to.
        """
        if index == overlay.shown:
            return
        session = self._overlay_session(overlay, index)
        if session is not None and self._scroll(session, overlay.slugs[index]):
            overlay.shown = index
            overlay.moved = True

    def choose_heading(self, overlay: HeadingOverlay, index: int) -> None:
        """An entry was chosen: go there as a `#slug` link in the body would,
        which moves the caret and the contents panel's highlight as well."""
        session = self._overlay_session(overlay, index)
        if session is None:
            return
        slug = overlay.slugs[index]
        if self._scroll(session, slug) and self.panel is not None:
            self.panel.heading_shown(
                session.window_id, session.source_buffer_id, slug
            )

    def dismiss_heading_overlay(self, overlay: HeadingOverlay) -> None:
        """Escape: the preview goes back to where it was before the panel."""
        if not overlay.moved:
            return
        session = self.manager.get(overlay.session_id)
        stage = self._showing_stage(session) if session is not None else None
        if stage is not None and stage.surface.id == overlay.surface_id:
            self.backend.scroll_to_ratio(stage.surface, overlay.scroll)

    def open_relative(self, window, token: str, path: int) -> None:
        session = self._session_for_action_token(window, token)
        if (
            session is None
            or session.last_document is None
            or not isinstance(path, int)
            or path < 0
            or path >= len(session.last_document.links)
        ):
            return
        target = HOST.expand(session.last_document.links[path])
        if session.base_path is None or HOST.is_absolute(target):
            return
        window.open_file(HOST.resolve_keeping_links(session.base_path, target))

    def source_modified(self, view) -> None:
        window = view.window()
        session = (
            self.manager.for_source(window.id(), view.buffer_id()) if window else None
        )
        if session is not None:
            self.scheduler.request_render(session.id, "edit")

    def source_saved(self, view) -> None:
        window = view.window()
        session = (
            self.manager.for_source(window.id(), view.buffer_id()) if window else None
        )
        if session is not None:
            session.base_path = self._base_path(view, window)
            session.source_name = self._source_name(view)
            stage = self._showing_stage(session)
            if stage is not None:
                self.backend.set_title(
                    stage.surface, "Preview: {}".format(session.source_name)
                )
            self.scheduler.request_render(session.id, "save")

    def source_closed(self, window, buffer_id: int) -> None:
        """The source showing `buffer_id` has left `window`. Called after the
        view is gone, so nothing here may ask the view for anything."""
        session = self.manager.for_source(window.id(), buffer_id)
        if session is not None:
            self.manager.close(session, CloseCause.SOURCE_CLOSED)

    def surface_closed(self, view) -> None:
        self.manager.surface_closed(view.id())

    def window_closed(self, window) -> None:
        self.manager.close_window(window.id())

    def reconcile(self, window) -> None:
        self.manager.reconcile(window)

    def _remember(self, stage, session: PreviewSession) -> None:
        """Keep the record's half of the story current: what is on the stage.

        Only into a record that already has groups in it. A full-screen
        preview owns no group, so it leaves nothing behind and must not start
        a record of its own -- there would be no pane to restore into. A
        document with no file of its own records `None`, which is honest: an
        unsaved buffer cannot be found again by name after a restart, and the
        pane it was in is tidied away instead.
        """
        window = self.manager.window_for_id(stage.window_id)
        if window is None or self.record is None:
            return
        source = self._find_source(session)
        self.record.update_existing(
            window,
            document=source.file_name() if source is not None else None,
            zoom=stage.zoom,
        )

    def restore(self, window) -> bool:
        """Put the preview back into the pane a previous process left for it.

        The other half of ADR 0018. The layout of a window outlives the process
        that made it and the preview in it does not, so a restart used to leave
        blank panes; this fills them again with what was in them -- the same
        document, in the same pane, at the same zoom -- and falls back to
        `reclaim`, which takes the panes away, whenever it cannot.

        It cannot when the document is not open in the window any more, when it
        was an unsaved buffer with no name to find it by, or when only a panel
        was recorded and the document to outline is gone. Doing nothing at all
        is the answer while a group still holds a sheet: a restored window has
        not settled yet, and the sweep runs again on the next activation.
        """
        if self.manager.stage(window.id()) is not None or self.record is None:
            return False
        free = self.layout_owner.free_groups(window)
        if not free:
            return False
        source = self._recorded_source(window, self.record.read(window).get("document"))
        if source is not None and source.is_loading():
            # Sublime has the file but not its syntax yet, so there is no
            # telling whether it is Markdown. Come back on the next sweep.
            return False
        if source is None or not self._is_markdown(source):
            return self.layout_owner.reclaim(window)
        source_group, _ = window.get_view_index(source)
        preview_group = free.get(GroupRole.PREVIEW)
        panel_group = free.get(GroupRole.PANEL)
        restored = False
        if preview_group is not None:
            stage = self.manager.open_stage(window.id(), PreviewMode.SIDE_BY_SIDE)
            # Before the render: the zoom is part of what the surface is
            # measured and laid out for, not something applied to it after.
            stage.zoom = self._recorded_zoom(window)
            session = self.manager.for_source(
                window.id(), source.buffer_id()
            ) or self._create(window, source)
            # The focus stays on whatever Sublime restored it to. A preview
            # that steals it on startup would be worse than the blank pane.
            self._open_surface(
                window, stage, source_group, focus=False, group=preview_group
            )
            self.show(stage, session)
            restored = True
        if panel_group is not None and self.panel is not None:
            restored = self.panel.restore(window, source, panel_group) or restored
        return restored or self.layout_owner.reclaim(window)

    def _recorded_source(self, window, path):
        """The view the record names, if the window still has it open."""
        if not isinstance(path, str) or not path:
            return None
        return next(
            (view for view in window.views() if view.file_name() == path), None
        )

    def _recorded_zoom(self, window) -> float:
        zoom = self.record.read(window).get("zoom")
        if not isinstance(zoom, (int, float)) or isinstance(zoom, bool):
            return 1.0
        return max(0.5, min(3.0, float(zoom)))

    def _find_source(self, session: PreviewSession):
        window = self.manager.window_for_id(session.window_id)
        if window is None:
            return None
        return next(
            (
                view
                for view in window.views(include_transient=True)
                if view.buffer_id() == session.source_buffer_id
            ),
            None,
        )

    def settings_changed(self, render_required: bool, policy_changed: bool) -> None:
        settings = self.settings_provider()
        for session in list(self.manager._by_id.values()):
            session.settings = settings
            if render_required or policy_changed:
                self.scheduler.request_render(session.id, "settings")

    def follow_focus(self, view) -> None:
        """Put the focused document on the window's preview.

        One surface, so this is the whole of "which document am I previewing".
        A document the window has never rendered gets a session here; one it
        has is simply shown again, which costs a repaint and no render.
        """
        window = view.window()
        if window is None or not self._is_markdown(view):
            return
        stage = self.manager.stage(window.id())
        if stage is None:
            return
        # `restore_scroll` and `focus` both move the focus about, and Sublime
        # activates views on the way past. Only the view the window has come
        # to rest on decides what the preview shows.
        active = window.active_view()
        if active is None or active.id() != view.id():
            return
        session = self.manager.for_source(window.id(), view.buffer_id())
        if session is None:
            session = self._create(window, view)
        self.manager.show(session)

    def auto_open(self, view) -> None:
        """Open the preview by itself for a Markdown file come to the front.

        What `auto_open_preview` asks for (#16, ADR 0026). Once per view, the
        first time it is the window's active view and a file of its own, so a
        preview closed by hand stays closed until another file comes along.
        A file Goto Anything is only showing is not one yet: it is transient
        until Enter, and Escape takes it away again. Nor is anything while a
        previous process's pane is still waiting for the restore of ADR 0018,
        which goes first and is retried on the next activation.

        "side_by_side" opens beside the file and leaves the focus in it, since
        the user came to the file, not to the preview. "full_screen" opens in
        the file's place, so the preview takes the focus. A window that
        already has a preview keeps its mode -- it follows the focus already
        -- except that "full_screen" brings a full-screen one to the front.
        """
        mode = self.settings_provider().auto_open_preview
        if mode not in ("side_by_side", "full_screen"):
            return
        window = view.window() if view is not None else None
        if window is None or not self._is_markdown(view):
            return
        sheet = view.sheet()
        if view.id() in self._auto_opened or sheet is None or sheet.is_transient():
            return
        active = window.active_view()
        if active is None or active.id() != view.id():
            return
        if self.layout_owner.free_groups(window):
            return
        self._auto_opened.add(view.id())
        stage = self.manager.stage(window.id())
        source_group, _ = window.get_view_index(view)
        if stage is None:
            full_screen = mode == "full_screen"
            stage = self.manager.open_stage(
                window.id(),
                PreviewMode.FULL_SCREEN if full_screen else PreviewMode.SIDE_BY_SIDE,
            )
            session = self.manager.for_source(
                window.id(), view.buffer_id()
            ) or self._create(window, view)
            self._open_surface(window, stage, source_group, focus=full_screen)
            self.show(stage, session)
            return
        if (
            mode == "full_screen"
            and stage.mode == PreviewMode.FULL_SCREEN
            and stage.surface is not None
            and self.backend.is_alive(stage.surface)
        ):
            if self.backend.group_of(stage.surface) != source_group:
                self.backend.move(stage.surface, source_group)
            self.backend.focus(stage.surface)

    def theme_changed(self, view) -> None:
        window = view.window()
        session = (
            self.manager.for_source(window.id(), view.buffer_id()) if window else None
        )
        if session is not None:
            theme = self.theme_provider(view)
            if theme == session.theme:
                # `on_activated` asks on every focus change, and the answer is
                # almost always the same one. Repainting anyway costs a full
                # minihtml layout of the whole document.
                return
            stale = _baked_colours_stale(session.last_document, session.theme, theme)
            session.theme = theme
            self.represent(session)
            if stale:
                # A repaint recolours the document, but not a Mermaid diagram
                # or a formula: those are images the server baked for one
                # palette, and their URLs are fixed when the Markdown is
                # parsed. Nor highlighted code, whose colours are written into
                # the HTML at the same point. Without a render the document
                # would come back in the new palette carrying those in the old.
                self.scheduler.request_render(session.id, "theme")
