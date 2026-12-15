import re
import unittest

from MarkdownGlance.preview.application.render_pipeline import render
from MarkdownGlance.preview.domain.contracts import SelectableBlock
from MarkdownGlance.preview.renderer.find import locate
from MarkdownGlance.preview.renderer.selection import (
    copy_text,
    index_of,
    mark,
    promotable,
    split,
    wrap,
)
from MarkdownGlance.tests.unit.test_highlight import FakeHighlighter, rendered
from MarkdownGlance.tests.unit.test_renderer import FakeResolver, bare, request

TARGET = re.compile(r'<a class="mg-t" href="select:(\d+)">(.*?)</a>', re.S)


def document(markdown):
    return render(request(markdown), FakeResolver())


def targets(html):
    """(index, inner HTML) of every target, in order."""
    return [(int(index), inner) for index, inner in TARGET.findall(html)]


class WrappingTest(unittest.TestCase):
    """Each block's text is one click target, carrying its index (ADR 0030)."""

    def test_each_paragraph_and_heading_is_a_block_in_document_order(self):
        rendered = document("# Title\n\nFirst para.\n\nSecond para.\n")
        self.assertEqual(
            targets(rendered.body_html),
            [(0, "Title"), (1, "First para."), (2, "Second para.")],
        )
        self.assertEqual(
            [block.text for block in rendered.blocks],
            ["Title", "First para.", "Second para."],
        )

    def test_inline_markup_is_inside_the_target(self):
        rendered = document("Some **bold** and `code` here.\n")
        self.assertEqual(
            targets(rendered.body_html),
            [(0, "Some <strong>bold</strong> and <code>code</code> here.")],
        )

    def test_a_real_link_stays_a_link_between_two_targets_of_one_block(self):
        rendered = document("Before [site](https://example.test) after.\n")
        self.assertIn(
            '<a class="mg-t" href="select:0">Before </a>'
            '<a href="https://example.test">site</a>'
            '<a class="mg-t" href="select:0"> after.</a>',
            rendered.body_html,
        )
        self.assertEqual(rendered.blocks, (SelectableBlock("Before site after."),))

    def test_markup_holding_a_link_is_wrapped_around_it(self):
        rendered = document("*see [site](https://example.test) now*\n")
        self.assertIn(
            '<em><a class="mg-t" href="select:0">see </a>'
            '<a href="https://example.test">site</a>'
            '<a class="mg-t" href="select:0"> now</a></em>',
            rendered.body_html,
        )

    def test_a_block_with_no_text_takes_no_index(self):
        rendered = document("[only a link](https://example.test)\n\nText.\n")
        self.assertEqual(targets(rendered.body_html), [(0, "Text.")])
        self.assertEqual([block.text for block in rendered.blocks], ["Text."])

    def test_list_items_are_items_and_a_nested_list_is_its_own(self):
        rendered = document("- one\n  - inner\n- two\n")
        self.assertEqual(
            [(block.text, block.item) for block in rendered.blocks],
            [("one", True), ("inner", True), ("two", True)],
        )

    def test_a_loose_items_paragraphs_are_the_blocks(self):
        rendered = document("- one\n\n- two\n")
        self.assertEqual(
            [(block.text, block.item) for block in rendered.blocks],
            [("one", False), ("two", False)],
        )

    def test_an_ordered_item_copies_with_its_number(self):
        rendered = document("1. first\n2. second\n")
        self.assertEqual(
            [(block.text, block.item) for block in rendered.blocks],
            [("1. first", True), ("2. second", True)],
        )

    def test_a_quoted_paragraph_is_a_block(self):
        rendered = document("> quoted\n")
        self.assertIn(
            '<blockquote><p><a class="mg-t" href="select:0">quoted</a></p>',
            rendered.body_html.replace("\n", ""),
        )

    def test_a_code_block_is_one_target_and_copies_as_written(self):
        rendered = document("```\ndef f():\n    return  1\n```\n")
        self.assertEqual(len(targets(rendered.body_html)), 1)
        self.assertEqual(
            rendered.blocks, (SelectableBlock("def f():\n    return  1", False, "pre"),)
        )

    def test_a_table_is_one_block_that_copies_as_tab_separated_rows(self):
        rendered = document("| A | B |\n| --- | --- |\n| 1 | two words |\n")
        self.assertEqual({index for index, _ in targets(rendered.body_html)}, {0})
        self.assertEqual(
            rendered.blocks, (SelectableBlock("A\tB\n1\ttwo words", False, "table"),)
        )

    def test_a_line_break_copies_as_a_newline(self):
        rendered = document("one  \ntwo\nthree\n")
        self.assertEqual(rendered.blocks, (SelectableBlock("one\ntwo three"),))

    def test_whitespace_between_blocks_is_not_a_target(self):
        rendered = document("- a\n- b\n")
        self.assertNotIn('select:0">\n', rendered.body_html)
        self.assertEqual(len(targets(rendered.body_html)), 2)

    def test_task_items_keep_their_box_inside_the_target(self):
        rendered = document("- [x] done\n")
        self.assertIn('select:0"><span class="mg-task-checkbox', rendered.body_html)
        self.assertEqual(rendered.blocks, (SelectableBlock("done", True, "li"),))

    def test_an_inline_formula_copies_as_its_source(self):
        from MarkdownGlance.preview.domain.contracts import RenderSettings

        rendered = render(
            request("Area $a^2$ here.\n", settings=RenderSettings(enable_math=True)),
            FakeResolver(),
        )
        self.assertEqual(rendered.blocks, (SelectableBlock("Area $a^2$ here."),))
        # The placeholder is drawn beside the targets, never inside one.
        self.assertNotIn("placeholder", "".join(inner for _, inner in targets(rendered.body_html)))

    def test_without_the_targets_the_markup_is_unchanged(self):
        markdown = "# T\n\nA *b* [c](https://example.test).\n\n- x\n"
        self.assertNotIn("mg-t", bare(document(markdown).body_html))

    def test_find_matches_across_a_target_and_a_link(self):
        rendered = document("Before [site](https://example.test) after.\n")
        self.assertEqual(len(locate(rendered.body_html, "before site after")), 1)


class MarkAndCopyTest(unittest.TestCase):
    BODY = "<p>{}</p><p>{}{}</p>".format(
        wrap(0, "zero"), wrap(1, "one "), wrap(1, "more")
    )

    def test_only_the_selected_blocks_targets_are_marked(self):
        self.assertEqual(
            mark(self.BODY, {1}),
            '<p><a class="mg-t" href="select:0">zero</a></p>'
            '<p><a class="mg-t mg-sel" href="select:1">one </a>'
            '<a class="mg-t mg-sel" href="select:1">more</a></p>',
        )

    def test_nothing_selected_leaves_the_body_alone(self):
        self.assertIs(mark(self.BODY, ()), self.BODY)

    def test_blocks_copy_in_document_order_items_a_line_apart(self):
        blocks = (
            SelectableBlock("Heading"),
            SelectableBlock("one", True),
            SelectableBlock("two", True),
            SelectableBlock("After."),
        )
        self.assertEqual(
            copy_text(blocks, {3, 0, 1, 2}), "Heading\n\none\ntwo\n\nAfter."
        )
        self.assertEqual(copy_text(blocks, {9}), "")

    def test_a_link_names_a_block_only_with_the_prefix(self):
        self.assertEqual(index_of("select:12"), 12)
        self.assertEqual(index_of("select:x"), -1)
        self.assertEqual(index_of("https://example.test/select:1"), -1)


class KindTest(unittest.TestCase):
    def test_each_block_knows_what_it_is(self):
        rendered = document(
            "# Title\n\n## Sub\n\nPara.\n\n- item\n\n1. first\n\n"
            "```\ncode\n```\n\n| A |\n| --- |\n| 1 |\n"
        )
        self.assertEqual(
            [block.kind for block in rendered.blocks],
            ["h1", "h2", "p", "li", "li", "pre", "table"],
        )
        self.assertEqual(
            [promotable(block) for block in rendered.blocks],
            [True] * 6 + [False],
        )


class LanguageTest(unittest.TestCase):
    """A code block shown coloured takes its syntax as editor text, so it
    says which language it was coloured as (ADR 0032)."""

    CODE = "```python\ndef f():\n    return 1\n```\n\nPara.\n"

    def test_a_coloured_code_block_carries_its_language(self):
        blocks = rendered(self.CODE, FakeHighlighter()).blocks
        self.assertEqual([block.language for block in blocks], ["python", ""])

    def test_a_block_shown_plain_has_none(self):
        # Highlighting off, or a language the editor does not know.
        self.assertEqual(document(self.CODE).blocks[0].language, "")
        unknown = rendered(self.CODE, lambda blocks, theme: [None] * len(blocks))
        self.assertEqual(unknown.blocks[0].language, "")

    def test_a_fence_without_a_language_has_none(self):
        blocks = rendered("```\nplain\n```\n", FakeHighlighter()).blocks
        self.assertEqual(blocks[0].language, "")


class SplitTest(unittest.TestCase):
    """A selected block is cut out of the body, to be laid out as editor
    text between the two halves (ADR 0032)."""

    def halves(self, markdown, index):
        return split(document(markdown).body_html, index)

    def test_a_paragraph_goes_with_its_element(self):
        above, below = self.halves("First.\n\nSecond **bold**.\n\nThird.\n", 1)
        self.assertEqual(bare(above).strip(), "<p>First.</p>")
        self.assertEqual(bare(below).strip(), "<p>Third.</p>")

    def test_a_real_link_between_the_targets_goes_too(self):
        above, below = self.halves("A [site](https://example.test) b.\n\nNext.\n", 0)
        self.assertNotIn("example.test", above + below)
        self.assertEqual(bare(below).strip(), "<p>Next.</p>")

    def test_a_list_round_a_middle_item_is_closed_and_opened_again(self):
        above, below = self.halves("- one\n- two\n- three\n", 1)
        self.assertTrue(bare(above).replace("\n", "").endswith("<li>one</li></ul>"))
        self.assertTrue(bare(below).replace("\n", "").startswith("<ul><li>three</li>"))

    def test_an_item_with_a_nested_list_keeps_the_nested_list(self):
        above, below = self.halves("- outer\n    - inner\n- last\n", 0)
        flat = bare(below).replace("\n", "")
        self.assertTrue(flat.startswith("<ul><li><ul><li>inner</li></ul></li>"), flat)
        self.assertEqual(bare(above).replace("\n", ""), "<ul><li></li></ul>")

    def test_a_quote_left_empty_goes_with_its_paragraph(self):
        above, below = self.halves("> quoted\n\nAfter.\n", 0)
        self.assertNotIn("blockquote", above + below)

    def test_a_code_block_goes_with_its_pre(self):
        above, below = self.halves("Before.\n\n```\nx = 1\n```\n\nAfter.\n", 1)
        self.assertNotIn("<pre", above + below)
        self.assertNotIn("x = 1", above + below)

    def test_a_selected_block_is_found_too(self):
        body = mark(document("One.\n\nTwo.\n").body_html, {1})
        above, below = split(body, 1)
        self.assertNotIn("Two.", above + below)

    def test_no_such_block(self):
        self.assertIsNone(self.halves("One.\n", 4))
