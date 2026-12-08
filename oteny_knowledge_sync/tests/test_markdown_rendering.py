"""Tests for markdown_utils.markdown_to_html entity and escaping behavior."""

from odoo.tests import BaseCase, tagged

from ..tools.markdown_utils import markdown_to_html


@tagged("oteny_knowledge_sync", "post_install", "-at_install", "test_markdown_rendering")
class TestMarkdownRendering(BaseCase):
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

    def test_br_tags_render_as_line_breaks_in_tables_and_prose(self):
        """Bare <br>, <br/>, and <br /> tags render as HTML line breaks instead of literal text."""
        html = markdown_to_html(
            "| Step | Action |\n"
            "|---|---|\n"
            "| Review | Line 1<br>Line 2<br/>Line 3<br />Line 4 |\n\n"
            "First<BR>Second\n\n"
            "<br>\n"
        )
        self.assertIn("<td>Line 1<br/>Line 2<br/>Line 3<br/>Line 4</td>", html)
        self.assertIn("<p>First<br/>Second</p>", html)
        self.assertNotIn("&lt;br", html.lower())

    def test_br_with_attributes_and_code_or_entity_br_stay_escaped(self):
        """<br> with attributes, code spans/blocks, and &lt;br&gt; entities remain escaped."""
        html = markdown_to_html(
            '<br onclick="alert(1)"> and `&lt;br&gt;` and `<br>` and &lt;br&gt;\n\n'
            "```mermaid\n"
            'flowchart LR\n    A["Line 1<br/>Line 2"]\n'
            "```\n"
        )
        self.assertNotIn("onclick=", html.replace("&lt;br onclick=", ""))
        self.assertIn('&lt;br onclick=&quot;alert(1)&quot;&gt;', html)
        self.assertIn("<code>&lt;br&gt;</code>", html)
        self.assertIn("and &lt;br&gt;", html)
        self.assertIn('<pre class="mermaid">', html)
        self.assertIn("&lt;br/&gt;", html)

    def test_headings_get_github_style_ids(self):
        """Headings receive GitHub-style slug ids, with numeric suffixes on duplicates."""
        from odoo.tools import html_sanitize

        html = markdown_to_html(
            "# Commercial Register Extract — User Guide (Example)\n\n"
            "## Supported countries, real document formats, and pitfalls\n\n"
            "### Half-Hour Rounding (`_compute_billable_overtime_hours`)\n\n"
            "### AÜG Compliance\n\n"
            "## Summary\n\n"
            "## Summary\n"
        )
        self.assertIn('<h1 id="commercial-register-extract--user-guide-example">', html)
        self.assertIn('<h2 id="supported-countries-real-document-formats-and-pitfalls">', html)
        self.assertIn('<h3 id="half-hour-rounding-_compute_billable_overtime_hours">', html)
        self.assertIn('<h3 id="aüg-compliance">', html)
        self.assertIn('<h2 id="summary">Summary</h2>', html)
        self.assertIn('<h2 id="summary-1">Summary</h2>', html)

        # Odoo's HTML sanitizer must keep the heading id attributes intact.
        sanitized = html_sanitize(html)
        self.assertIn('id="supported-countries-real-document-formats-and-pitfalls"', sanitized)
        self.assertIn('id="summary-1"', sanitized)
