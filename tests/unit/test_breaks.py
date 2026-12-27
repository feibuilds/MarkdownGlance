import os.path
import re
import unittest

from MarkdownGlance.preview.domain.contracts import RenderRequest, RenderSettings, ThemeSnapshot
from MarkdownGlance.preview.renderer import parse, serialise
from MarkdownGlance.preview.renderer.breaks import BREAK, allow_breaks
from MarkdownGlance.preview.renderer.stylesheet import represent


def shown(html):
    """The breaks as bars, which can be read in a test."""
    return allow_breaks(html).replace(BREAK, "|")


def painted(markdown):
    request = RenderRequest(
        "session", 1, markdown, "/", 1.0, RenderSettings(), ThemeSnapshot(), "token"
    )
    document = serialise(parse(request), {}, request)
    html = represent(document.body_html, ThemeSnapshot(), 1.0, "")
    return document, html.split("</style>\n", 1)[1]


class AllowBreaksTest(unittest.TestCase):
    def test_text_without_cjk_is_returned_as_it_is(self):
        for html in ("", "<p>plain words — it’s “quoted”</p>", "<p>한국어 문장입니다.</p>"):
            self.assertIs(allow_breaks(html), html)

    def test_a_break_between_any_two_characters(self):
        self.assertEqual(shown("<p>预览会换行</p>"), "<p>预|览|会|换|行</p>")

    def test_latin_words_stay_whole_beside_cjk(self):
        self.assertEqual(shown("用Sublime打开3个"), "用|Sublime|打|开|3|个")

    def test_a_space_is_a_break_already(self):
        self.assertEqual(shown("一 b 二\n三\u00a0四"), "一 b 二\n三\u00a0四")

    def test_no_line_starts_with_closing_punctuation(self):
        self.assertEqual(
            shown("开，关。（见）《书》！“引”：100％"),
            "开，|关。|（见）|《书》！|“引”：|100％",
        )

    def test_no_line_starts_with_a_small_kana_or_a_length_mark(self):
        self.assertEqual(shown("ちょっとサーバー"), "ちょっ|と|サー|バー")

    def test_a_combining_mark_stays_with_its_character(self):
        self.assertEqual(shown("か\u3099き葛\U000e0100城"), "か\u3099|き|葛\U000e0100|城")

    def test_characters_beyond_the_basic_plane(self):
        self.assertEqual(shown("\U00020bb7野家"), "\U00020bb7|野|家")

    def test_korean_breaks_at_its_spaces_only(self):
        self.assertEqual(shown("한국어 문장 中文"), "한국어 문장 中|文")

    def test_an_entity_is_not_cut_and_keeps_its_neighbours(self):
        self.assertEqual(
            shown("或者&quot;full&quot;先看&lt;b&gt;吧"), "或|者&quot;full&quot;先|看&lt;b&gt;吧"
        )

    def test_attributes_are_not_text(self):
        html = '<a href="中文.md" title="中文">x</a>'
        self.assertEqual(shown(html), html)

    def test_characters_either_side_of_a_tag_are_neighbours(self):
        self.assertEqual(
            shown("用<code>a</code>、<code>b</code>、<strong><em>粗</em></strong>体"),
            "用|<code>a</code>、|<code>b</code>、|<strong><em>粗</em></strong>|体",
        )

    def test_punctuation_after_a_tag_stays_with_what_is_in_it(self):
        self.assertEqual(shown("（<em>见</em>）<b>图</b>。"), "（<em>见</em>）|<b>图</b>。")

    def test_a_break_either_side_of_an_image(self):
        self.assertEqual(
            shown('设<img src="x" />为<img src="y" />。'), '设|<img src="x" />|为|<img src="y" />。'
        )

    def test_blocks_and_line_breaks_are_not_neighbours(self):
        html = "<p>一</p><p>二</p><pre><code>三<br />四</code></pre>五"
        self.assertEqual(shown(html), html)

    def test_a_table_is_left_as_it_is(self):
        table = (
            '<div class="md-table md-table-cjk"><div class="md-table-row">'
            '<span class="md-table-cell">表格</span></div></div>'
        )
        self.assertEqual(shown(table + "<p>正文</p>"), table + "<p>正|文</p>")


class PaintTest(unittest.TestCase):
    MARKDOWN = (
        "# 很长的标题\n\n没有空格的`代码`和[链接](https://example.com)。\n\n- 列表项\n\n"
        "> 引用\n\n```\n注释\n```\n\n| 列一 |\n| --- |\n| 单元格 |\n"
    )

    def test_the_document_keeps_no_breaks_and_the_paint_adds_them(self):
        document, html = painted(self.MARKDOWN)
        self.assertNotIn(BREAK, document.body_html)
        self.assertEqual(html.replace(BREAK, ""), document.body_html)
        for text in ("标|题", "空|格", "代|码", "链|接", "列|表|项", "引|用", "注|释"):
            self.assertIn(text, html.replace(BREAK, "|"))
        self.assertIn("单元格", html)

    def test_what_is_copied_has_no_breaks(self):
        document, _ = painted(self.MARKDOWN)
        self.assertEqual(document.blocks[1].text, "没有空格的代码和链接。")

    def test_the_break_is_tiny_but_not_of_size_zero(self):
        # On Windows `font-size: 0` is the default size: a gap at every break.
        css = os.path.join(
            os.path.dirname(__file__), "..", "..", "resources", "preview.css"
        )
        with open(css, encoding="utf-8") as handle:
            size = re.search(r"\nu \{\s*font-size: ([0-9.]+)px;", handle.read())
        self.assertIsNotNone(size)
        self.assertTrue(0 < float(size.group(1)) <= 0.1)

    def test_the_break_is_a_tag_the_serialiser_never_writes(self):
        # A document's own `<u>` would be drawn with no size.
        document, html = painted("<u>under</u>lined 中文")
        self.assertNotIn("<u>", document.body_html)
        self.assertEqual(re.findall(r"<u>.*?</u>", html), [BREAK])


if __name__ == "__main__":
    unittest.main()
