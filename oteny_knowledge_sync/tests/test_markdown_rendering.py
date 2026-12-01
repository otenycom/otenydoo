"""Tests for markdown_utils.markdown_to_html entity and escaping behavior."""

from odoo.tests import TransactionCase, tagged

from ..tools.markdown_utils import markdown_to_html


@tagged("oteny_knowledge_sync", "post_install", "-at_install", "test_markdown_rendering")
class TestMarkdownRendering(TransactionCase):
    """Verify OdooHTMLRenderer decodes CommonMark entities once without double-escaping
    and keeps raw HTML tags and code spans/blocks safely escaped."""

    def test_html_entities_in_prose_are_not_double_escaped(self):
        """Entities such as &lt;Employee&gt;, &amp;, and &mdash; render once instead of
        appearing literally as &amp;lt;Employee&amp;gt; in Knowledge articles."""
        html = markdown_to_html(
            "**VHF Exam | &lt;Employee&gt;** — AT &amp; FB, A & B, foo &mdash; bar\n\n"
            "| Column |\n|---|\n| &lt;Ship&gt; |\n\n"
            "- [x] Check &lt;Name&gt;\n"
        )
        self.assertIn("<strong>VHF Exam | &lt;Employee&gt;</strong>", html)
        self.assertNotIn("&amp;lt;", html)
        self.assertNotIn("&amp;gt;", html)
        self.assertIn("AT &amp; FB, A &amp; B", html)
        self.assertNotIn("&amp;amp;", html)
        self.assertIn("foo — bar", html)
        self.assertIn("<td>&lt;Ship&gt;</td>", html)
        self.assertIn('<li class="o_checked">Check &lt;Name&gt;</li>', html)

    def test_raw_html_and_entity_script_tags_stay_escaped(self):
        """Both raw <script> tags and entity-encoded &lt;script&gt; stay safely escaped."""
        html_raw = markdown_to_html("<script>alert(1)</script>")
        self.assertNotIn("<script>", html_raw)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html_raw)

        html_ent = markdown_to_html("&lt;script&gt;alert(1)&lt;/script&gt;")
        self.assertNotIn("<script>", html_ent)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html_ent)

    def test_code_spans_and_fenced_blocks_stay_literal(self):
        """Code spans and fenced blocks preserve literal entity notation without decoding."""
        html = markdown_to_html("`&lt;script&gt;` and `<script>`\n\n```html\n&lt;div&gt;\n```\n")
        self.assertIn("<code>&amp;lt;script&amp;gt;</code>", html)
        self.assertIn("<code>&lt;script&gt;</code>", html)
        self.assertIn("<pre>&amp;lt;div&amp;gt;\n</pre>", html)
