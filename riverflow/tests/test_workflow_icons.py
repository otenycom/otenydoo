"""Guard: every riverflow icon must resolve to a glyph in Odoo 20's icon font.

Odoo 20 ships Material Symbols (plus Odoo UI icons) listed in
``odoo.addons.web.icons.ICONS``. Legacy ``fa-*`` icon names on workflows,
transitions, and transition actions are mapped through
``oteny_shortcut/static/src/fields/fa_icon/fa_icons.js``. An unmapped or
unknown icon renders as a broken glyph wherever the workflow or transition is
shown, so this test validates every icon across all installed modules.
"""

from odoo.addons.oteny_shortcut.icons import resolve_icon, valid_material_icons
from odoo.tests import TransactionCase, tagged


@tagged("riverflow", "post_install", "-at_install", "test_workflow_icons")
class TestWorkflowIcons(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.valid_icons = valid_material_icons()
        if not cls.valid_icons:
            raise AssertionError("Odoo 20 web.icons.ICONS yielded no glyph names")

    def _assert_icons_valid(self, records, label):
        for record in records:
            if not record.icon:
                continue
            resolved = resolve_icon(record.icon)
            self.assertIn(
                resolved,
                self.valid_icons,
                f"{label} '{record.display_name}' uses icon '{record.icon}' "
                f"(resolved to '{resolved}') which does not exist in Odoo 20's "
                "Material Symbols / Odoo UI icon set.",
            )

    def test_all_riverflow_icons_exist_in_fontawesome(self):
        env_no_active_test = self.env["riverflow.workflow"].with_context(
            active_test=False
        )
        self._assert_icons_valid(env_no_active_test.search([]), "Workflow")
        self._assert_icons_valid(
            self.env["riverflow.transition"].with_context(active_test=False).search([]),
            "Transition",
        )
        self._assert_icons_valid(
            self.env["riverflow.transition.action"]
            .with_context(active_test=False)
            .search([]),
            "Transition action",
        )
