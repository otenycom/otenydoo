"""Chronological and alphabetical sorting of synced Knowledge articles."""
import datetime
import tempfile
from pathlib import Path
from unittest.mock import patch

from odoo.tests import tagged
from odoo.tests.common import TransactionCase

from odoo.addons.oteny_knowledge_sync.models.knowledge_sync import KnowledgeSync
from odoo.addons.oteny_knowledge_sync.tools import markdown_utils


@tagged("post_install", "-at_install", "oteny_knowledge_sync")
class TestArticleSorting(TransactionCase):
    def test_parse_sort_date_formats_and_fallbacks(self):
        parse = markdown_utils.parse_sort_date
        self.assertEqual(parse(datetime.date(2026, 12, 9)), (2026, 12, 9))
        self.assertEqual(parse("2026-12-09"), (2026, 12, 9))
        self.assertEqual(parse("2026-11"), (2026, 11, 30))
        self.assertEqual(parse("2026-Q4"), (2026, 12, 31))
        self.assertEqual(parse("2026 Q2"), (2026, 6, 30))
        self.assertEqual(parse("2025"), (2025, 12, 31))
        self.assertEqual(
            parse(None, "skills/release-notes/references/2026-q4.md", "Release Notes — 2026 Q4"),
            (2026, 12, 31),
        )
        self.assertEqual(
            parse(None, "skills/release-notes/references/release-briefing-dec-2026-client.md"),
            (2026, 12, 31),
        )
        self.assertEqual(
            parse(None, "skills/release-notes/references/release-briefing-nov-2026-client.md"),
            (2026, 11, 30),
        )
        self.assertEqual(
            parse(None, "skills/notes/references/summary.md", "Summary — October 2026"),
            (2026, 10, 31),
        )
        self.assertIsNone(parse(None, "skills/notes/references/glossary.md", "Glossary"))

    def _run_sync_on_tree(self, root_dir, label="TestSort"):
        Sync = self.env["oteny.knowledge.sync"]
        with patch.object(KnowledgeSync, "_skill_roots", return_value=[(label, Path(root_dir))]):
            Sync.sync_skills_to_knowledge()

    def test_children_sort_date_desc_and_alpha_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            skills = Path(tmp) / ".claude" / "skills"
            skills.mkdir(parents=True)
            (skills / "SKILL.MD").write_text("# Test Root\n", encoding="utf-8")

            # Chronological newest-first parent (release notes pattern)
            rn_refs = skills / "release-notes" / "references"
            rn_refs.mkdir(parents=True)
            (skills / "release-notes" / "SKILL.md").write_text(
                "---\nname: release-notes\nknowledge_children_sort: date_desc\n---\n# Release Notes\n",
                encoding="utf-8",
            )
            (rn_refs / "2026-q2.md").write_text(
                "# Release Notes — 2026 Q2 (April – June 2026)\n", encoding="utf-8"
            )
            (rn_refs / "2026-q3.md").write_text(
                "# Release Notes — 2026 Q3 (July – September 2026)\n", encoding="utf-8"
            )
            (rn_refs / "2026-q4.md").write_text(
                "# Release Notes — 2026 Q4 (October – December 2026)\n", encoding="utf-8"
            )
            (rn_refs / "release-briefing-nov-2026-client.md").write_text(
                "# Client Release Briefing — November 2026\n", encoding="utf-8"
            )
            (rn_refs / "release-briefing-dec-2026-client.md").write_text(
                "# Client Release Briefing — December 2026\n", encoding="utf-8"
            )
            (rn_refs / "explicit-date.md").write_text(
                "---\ndate: 2027-01-15\n---\n# January 2027 Hotfix\n", encoding="utf-8"
            )
            (rn_refs / "undated-notes.md").write_text(
                "# Archive Policy\n", encoding="utf-8"
            )

            # Default alphabetical parent
            alpha_refs = skills / "alpha-skill" / "references"
            alpha_refs.mkdir(parents=True)
            (skills / "alpha-skill" / "SKILL.md").write_text(
                "---\nname: alpha-skill\n---\n# Alpha Skill\n", encoding="utf-8"
            )
            (alpha_refs / "2026-q4.md").write_text("# Z Guide\n", encoding="utf-8")
            (alpha_refs / "2026-q2.md").write_text("# A Guide\n", encoding="utf-8")

            # Chronological oldest-first parent
            asc_refs = skills / "asc-skill" / "references"
            asc_refs.mkdir(parents=True)
            (skills / "asc-skill" / "SKILL.md").write_text(
                "---\nname: asc-skill\nknowledge_children_sort: date_asc\n---\n# Asc Skill\n",
                encoding="utf-8",
            )
            (asc_refs / "2026-q4.md").write_text("# 2026 Q4\n", encoding="utf-8")
            (asc_refs / "2026-q2.md").write_text("# 2026 Q2\n", encoding="utf-8")

            self._run_sync_on_tree(tmp)

            Article = self.env["oteny.article"]
            rn = Article.search([("x_skill_root", "=", "TestSort"), ("name", "=", "Release Notes")])
            rn_children = Article.search([("parent_id", "=", rn.id)], order="sequence, id")
            self.assertEqual(
                rn_children.mapped("name"),
                [
                    "January 2027 Hotfix",
                    "Client Release Briefing — December 2026",
                    "Release Notes — 2026 Q4 (October – December 2026)",
                    "Client Release Briefing — November 2026",
                    "Release Notes — 2026 Q3 (July – September 2026)",
                    "Release Notes — 2026 Q2 (April – June 2026)",
                    "Archive Policy",
                ],
            )

            alpha = Article.search([("x_skill_root", "=", "TestSort"), ("name", "=", "Alpha Skill")])
            alpha_children = Article.search([("parent_id", "=", alpha.id)], order="sequence, id")
            self.assertEqual(alpha_children.mapped("name"), ["A Guide", "Z Guide"])

            asc = Article.search([("x_skill_root", "=", "TestSort"), ("name", "=", "Asc Skill")])
            asc_children = Article.search([("parent_id", "=", asc.id)], order="sequence, id")
            self.assertEqual(asc_children.mapped("name"), ["2026 Q2", "2026 Q4"])
