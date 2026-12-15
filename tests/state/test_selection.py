"""Select and copy in the preview: what a click does to the selection.

The clicks arrive as `select_block` calls, the way the container hands on a
block link from the phantom; the paint is read off the fake backend.
"""

import os.path
import unittest

from MarkdownGlance.preview.application.usecases import Gesture, gesture_for
from MarkdownGlance.preview.domain.contracts import (
    PreviewDocument,
    SelectableBlock,
)
from MarkdownGlance.preview.renderer.selection import wrap
from MarkdownGlance.tests.state.test_usecases import (
    BASE,
    Fixture,
    Snapshot,
    View,
)

TEXTS = ("Title", "one", "two", "After.")
# A table is selected whole and never laid out as editor text (ADR 0032).
TABLE = "Table"


def document(texts=TEXTS, generation=1):
    return PreviewDocument(
        generation,
        "".join("<p>{}</p>".format(wrap(index, text)) for index, text in enumerate(texts)),
        (),
        (),
        (),
        (),
        blocks=tuple(
            SelectableBlock(
                text,
                text in ("one", "two"),
                "table" if text == TABLE else "li" if text in ("one", "two") else "p",
            )
            for text in texts
        ),
    )


class SelectionTest(Fixture):
    def setUp(self):
        super().setUp()
        self.usecases.source_snapshot = lambda session, generation: Snapshot("")
        self.usecases.open_side_by_side(self.window)
        self.session = self.manager.for_source(1, 10)
        self.session.last_document = document()
        self.usecases.present(self.session, self.session.last_document)
        self.surface_id = self.surface().id

    def click(self, index, gesture=Gesture.CLICK):
        self.usecases.select_block(self.surface_id, index, gesture)

    def selected(self):
        chosen = self.stage().selection
        return sorted(chosen.blocks) if chosen is not None else []

    def painted(self):
        return self.backend.updates[-1][1]

    def live(self):
        """The last paint, if it laid a block out as editor text."""
        last = self.backend.live_updates[-1] if self.backend.live_updates else None
        if last is None or self.backend.updates[-1][1] != last[1] + last[2]:
            return None
        return last

    def test_a_click_lays_the_block_out_as_editor_text(self):
        self.click(1)
        self.assertEqual(self.selected(), [1])
        self.assertTrue(self.usecases.is_live(self.surface_id))
        _, above, below, text, kind, zoom, language = self.live()
        self.assertEqual((text, kind, language), ("one", "li", ""))
        self.assertIn('href="select:0">Title</a>', above)
        self.assertIn('href="select:2">two</a>', below)
        self.assertNotIn("select:1", above + below)

    def test_a_coloured_code_block_hands_its_language_on(self):
        self.session.last_document = PreviewDocument(
            1,
            "<pre>{}</pre>".format(wrap(0, "<code>x = 1</code>")),
            (),
            (),
            (),
            (),
            blocks=(SelectableBlock("x = 1", False, "pre", "python"),),
        )
        self.usecases.present(self.session, self.session.last_document)
        self.click(0)
        _, _, _, text, kind, _, language = self.live()
        self.assertEqual((text, kind, language), ("x = 1", "pre", "python"))

    def test_a_click_on_a_table_selects_and_paints_it(self):
        self.session.last_document = document(("Title", TABLE, "After."))
        self.usecases.present(self.session, self.session.last_document)
        self.click(1)
        self.assertEqual(self.selected(), [1])
        self.assertFalse(self.usecases.is_live(self.surface_id))
        self.assertIsNone(self.live())
        self.assertIn('<a class="mg-t mg-sel" href="select:1">Table</a>', self.painted())
        self.assertNotIn('mg-sel" href="select:0"', self.painted())

    def test_a_second_click_on_the_only_selected_table_clears_it(self):
        self.session.last_document = document(("Title", TABLE, "After."))
        self.usecases.present(self.session, self.session.last_document)
        self.click(1)
        self.click(1)
        self.assertEqual(self.selected(), [])
        self.assertNotIn("mg-t mg-sel", self.painted())

    def test_shift_or_ctrl_go_back_to_whole_blocks(self):
        self.click(1)
        self.click(2, Gesture.EXTEND)
        self.assertFalse(self.usecases.is_live(self.surface_id))
        self.assertIsNone(self.live())
        self.assertIn('mg-sel" href="select:1">one</a>', self.painted())
        self.click(0)
        self.click(3, Gesture.TOGGLE)
        self.assertEqual(self.selected(), [0, 3])
        self.assertIsNone(self.live())

    def test_clearing_lays_the_whole_preview_out_again(self):
        self.click(1)
        self.usecases.clear_selection(self.surface_id)
        self.assertIsNone(self.live())
        self.assertIn('href="select:1">one</a>', self.painted())

    def test_a_block_that_cannot_be_split_out_is_painted_whole(self):
        self.click(1)
        self.session.last_document = PreviewDocument(
            2, "<p>no links</p>", (), (), (), (), blocks=document().blocks
        )
        self.usecases.present(self.session, self.session.last_document)
        self.assertEqual(self.selected(), [1])
        self.assertFalse(self.usecases.is_live(self.surface_id))
        self.assertIsNone(self.live())

    def test_a_double_click_keeps_the_block_live(self):
        self.click(1)
        self.click(1, Gesture.KEEP)
        self.assertEqual(self.selected(), [1])
        self.assertTrue(self.usecases.is_live(self.surface_id))

    def test_a_click_elsewhere_moves_the_selection(self):
        self.click(1)
        self.click(3)
        self.assertEqual(self.selected(), [3])

    def test_shift_extends_from_the_block_clicked_before(self):
        self.click(2)
        self.click(0, Gesture.EXTEND)
        self.assertEqual(self.selected(), [0, 1, 2])
        self.click(3, Gesture.EXTEND)
        self.assertEqual(self.selected(), [2, 3])

    def test_shift_with_nothing_selected_selects_the_block(self):
        self.click(2, Gesture.EXTEND)
        self.assertEqual(self.selected(), [2])

    def test_toggle_adds_and_takes_away(self):
        self.click(0)
        self.click(2, Gesture.TOGGLE)
        self.assertEqual(self.selected(), [0, 2])
        self.click(0, Gesture.TOGGLE)
        self.assertEqual(self.selected(), [2])

    def test_a_click_outside_the_document_does_nothing(self):
        self.click(1)
        painted = len(self.backend.updates)
        self.click(9)
        self.assertEqual(self.selected(), [1])
        self.assertEqual(len(self.backend.updates), painted)

    def test_copy_text_is_the_selected_blocks(self):
        self.click(0)
        self.click(2, Gesture.EXTEND)
        self.assertEqual(
            self.usecases.selected_text(self.surface_id), ("Title\n\none\ntwo", 3)
        )

    def test_select_all_and_clear(self):
        self.usecases.select_all(self.surface_id)
        self.assertEqual(self.selected(), [0, 1, 2, 3])
        self.assertTrue(self.usecases.has_selection(self.surface_id))
        self.usecases.clear_selection(self.surface_id)
        self.assertEqual(self.selected(), [])
        self.assertFalse(self.usecases.has_selection(self.surface_id))
        self.assertEqual(self.usecases.selected_text(self.surface_id), ("", 0))

    def test_a_render_with_the_same_blocks_keeps_the_selection(self):
        self.click(1)
        self.session.last_document = document(("Title", "one!", "two", "After."), 2)
        self.usecases.present(self.session, self.session.last_document)
        self.assertEqual(self.selected(), [1])
        self.assertEqual(self.live()[3], "one!")
        self.click(2, Gesture.EXTEND)
        self.session.last_document = document(("Title", "one", "two!", "After."), 3)
        self.usecases.present(self.session, self.session.last_document)
        self.assertIn('mg-sel" href="select:2">two!</a>', self.painted())

    def test_a_render_that_adds_a_block_drops_the_selection(self):
        self.click(1)
        self.session.last_document = document(TEXTS + ("New.",), 2)
        self.usecases.present(self.session, self.session.last_document)
        self.assertEqual(self.selected(), [])
        self.assertNotIn("mg-t mg-sel", self.painted())

    def test_another_document_on_the_stage_drops_the_selection(self):
        self.click(1)
        second = View(20, name="second.md", filename=os.path.join(BASE, "second.md"))
        second._window = self.window
        self.window._active = second.sheet()
        self.usecases.open_side_by_side(self.window, second)
        self.assertIsNone(self.stage().selection)

    def test_selection_marks_go_on_after_find_marks(self):
        self.window._active = self.backend.sheet_for(self.surface())
        self.usecases.find(self.window, "two")
        self.click(2, Gesture.TOGGLE)
        self.assertIn(
            '<a class="mg-t mg-sel" href="select:2"><span class="mg-find mg-find-current">two</span></a>',
            self.painted(),
        )


class GestureTest(unittest.TestCase):
    def test_modifiers_choose_the_gesture(self):
        # The keys as Sublime names them in a click's event: Ctrl on Linux
        # and Windows, Cmd on macOS, also arrives as `primary`.
        self.assertEqual(gesture_for(frozenset(), False), Gesture.CLICK)
        self.assertEqual(gesture_for(frozenset(), True), Gesture.KEEP)
        self.assertEqual(gesture_for({"shift"}, False), Gesture.EXTEND)
        self.assertEqual(gesture_for({"shift", "ctrl", "primary"}, True), Gesture.EXTEND)
        self.assertEqual(gesture_for({"ctrl", "primary"}, False), Gesture.TOGGLE)
        self.assertEqual(gesture_for({"super", "primary"}, False), Gesture.TOGGLE)
        # Ctrl on macOS is not `primary`: Ctrl+click is a right click there.
        self.assertEqual(gesture_for({"ctrl"}, False), Gesture.CLICK)
