import unittest

from MarkdownGlance.preview.renderer.find import (
    MARK,
    MARK_CURRENT,
    MARK_END,
    locate,
    status,
)


class LocateTest(unittest.TestCase):
    def test_matches_ignore_case_and_are_counted_in_order(self):
        matches = locate("<p>System and system and SYSTEM</p>", "system")
        self.assertEqual(len(matches), 3)
        self.assertEqual(
            matches.mark(1),
            "<p>{0}System{2} and {1}system{2} and {0}SYSTEM{2}</p>".format(
                MARK, MARK_CURRENT, MARK_END
            ),
        )

    def test_markup_is_not_text(self):
        matches = locate('<p class="system"><a href="system.md">doc</a></p>', "system")
        self.assertEqual(len(matches), 0)

    def test_a_match_across_an_inline_tag_is_marked_in_pieces(self):
        body = "<p>run <code>mouse-jiggle</code> now</p>"
        matches = locate(body, "run mouse")
        self.assertEqual(len(matches), 1)
        self.assertEqual(
            matches.mark(0),
            "<p>{0}run {1}<code>{0}mouse{1}-jiggle</code> now</p>".format(
                MARK_CURRENT, MARK_END
            ),
        )

    def test_a_match_never_joins_two_blocks(self):
        matches = locate("<p>first</p>\n<p>second</p>", "first second")
        self.assertEqual(len(matches), 0)

    def test_entities_are_read_and_marked_whole(self):
        body = "<p>a &amp; b &lt;tag&gt;</p>"
        matches = locate(body, "& b <tag>")
        self.assertEqual(len(matches), 1)
        self.assertEqual(
            matches.mark(0),
            "<p>a {}&amp; b &lt;tag&gt;{}</p>".format(MARK_CURRENT, MARK_END),
        )

    def test_a_line_break_in_a_paragraph_is_a_space(self):
        self.assertEqual(len(locate("<p>editor\ncolours</p>", "editor colours")), 1)

    def test_code_lines_split_at_br(self):
        body = "<pre><code>one<br />two</code></pre>"
        self.assertEqual(len(locate(body, "onetwo")), 0)
        self.assertEqual(len(locate(body, "two")), 1)

    def test_an_empty_query_finds_nothing(self):
        matches = locate("<p>text</p>", "  ")
        self.assertEqual(len(matches), 0)
        self.assertEqual(matches.mark(0), "<p>text</p>")


class RatioTest(unittest.TestCase):
    def test_a_match_is_placed_between_the_headings_around_it(self):
        body = (
            '<h1 id="a">A</h1><p>xxxxxxxxxx</p>'
            '<h2 id="b">B</h2><p>needle</p><h2 id="c">C</h2><p>yyyy</p>'
        )
        matches = locate(body, "needle", {"a": 0.0, "b": 0.5, "c": 0.9})
        self.assertEqual(len(matches), 1)
        self.assertGreater(matches.ratios[0], 0.5)
        self.assertLess(matches.ratios[0], 0.9)

    def test_first_from_starts_at_the_viewport(self):
        body = "<p>hit</p>" + "<p>filler text</p>" * 20 + "<p>hit</p>"
        matches = locate(body, "hit")
        self.assertEqual(matches.first_from(0.0), 0)
        self.assertEqual(matches.first_from(0.5), 1)
        # Past the last match, it wraps to the first.
        self.assertEqual(matches.first_from(1.1), 0)


class StatusTest(unittest.TestCase):
    def test_status_lines(self):
        self.assertEqual(status(0, 0, ""), "")
        self.assertEqual(status(0, 0, "x"), 'Find in preview: no match for "x"')
        self.assertEqual(status(5, 2, "x"), 'Find in preview: 3 of 5 for "x"')


if __name__ == "__main__":
    unittest.main()
