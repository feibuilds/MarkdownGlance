"""The syntax a fence's code was coloured with, read off the scope of its first
character in the highlighter's panel (ADR 0021, ADR 0032)."""

import types
import unittest

from MarkdownGlance.tests.unit.test_phantom_view import SUBLIME  # noqa: F401  the stub

from MarkdownGlance.preview.adapter.highlighter import (  # noqa: E402
    SyntaxHighlighter,
    embedded_syntax,
)


def syntax(path, scope, hidden=False):
    return types.SimpleNamespace(path=path, scope=scope, hidden=hidden)


PYTHON = syntax("Packages/Python/Python.sublime-syntax", "source.python")
MARKDOWN = syntax("Packages/Markdown/Markdown.sublime-syntax", "text.html.markdown")
SYNTAXES = {"source.python": [PYTHON], "text.html.markdown": [MARKDOWN]}


def find(scope):
    return SYNTAXES.get(scope, [])


class EmbeddedSyntaxTest(unittest.TestCase):
    def test_the_first_scope_that_names_a_syntax_after_the_markdown(self):
        scope = (
            "text.html.markdown markup.raw.code-fence.python.markdown-gfm "
            "source.python meta.function.python "
        )
        self.assertEqual(embedded_syntax(scope, find), PYTHON.path)

    def test_a_language_the_markdown_does_not_know_has_none(self):
        scope = "text.html.markdown markup.raw.code-fence.markdown-gfm "
        self.assertEqual(embedded_syntax(scope, find), "")

    def test_a_markdown_fence_has_none_so_the_preview_is_never_a_source(self):
        scope = (
            "text.html.markdown markup.raw.code-fence.markdown.markdown-gfm "
            "text.html.markdown meta.paragraph.markdown "
        )
        self.assertEqual(embedded_syntax(scope, find), "")

    def test_a_shown_syntax_wins_over_a_hidden_one(self):
        hidden = syntax("Packages/Python/Hidden.sublime-syntax", "source.python", True)
        scope = "text.html.markdown markup.raw.code-fence.python.markdown-gfm source.python"
        both = {"source.python": [hidden, PYTHON]}.get
        self.assertEqual(embedded_syntax(scope, lambda name: both(name, [])), PYTHON.path)

    def test_a_language_not_seen_yet_or_without_a_syntax_gives_none(self):
        highlighter = SyntaxHighlighter()
        highlighter._syntaxes["cobol"] = ""
        self.assertIsNone(highlighter.syntax_for("python"))
        self.assertIsNone(highlighter.syntax_for("cobol"))


if __name__ == "__main__":
    unittest.main()
