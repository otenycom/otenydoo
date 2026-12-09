"""Check results on a service: the riverflow mechanism, driven through its hooks."""
from unittest.mock import patch

from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged("post_install", "-at_install", "riverflow", "test_service_check_results")
class TestServiceCheckResults(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        service_model = cls.env["ir.model"]._get("riverflow.service")
        cls.workflow = cls.env["riverflow.workflow"].create({"model_id": service_model.id, "name": "Check WF"})
        State = cls.env["riverflow.state"]
        cls.state_a = State.create({"workflow_id": cls.workflow.id, "name": "A", "sequence": 10})
        cls.state_b = State.create({"workflow_id": cls.workflow.id, "name": "B", "sequence": 20})
        cls.state_end = State.create(
            {"workflow_id": cls.workflow.id, "name": "End", "sequence": 30, "is_end_state": True}
        )
        cls.service = cls.env["riverflow.service"].create(
            {"name": "Checked service", "workflow_id": cls.workflow.id, "state_id": cls.state_a.id}
        )
        # riverflow defines no check type of its own; an installed app adds them.
        values = cls.env["riverflow.check.result"]._fields["check_type"].get_values(cls.env)
        cls.check_type = values[0] if values else None

    def setUp(self):
        super().setUp()
        if not self.check_type:
            self.skipTest("no check type installed")

    def _producer(self, results):
        """Patch the three hooks: this service is claimed, with ``results``."""
        Service = type(self.service)
        check_type = self.check_type
        service = self.service

        def results_for(records):
            return [dict(r, service_id=service.id) for r in results] if service in records else []

        return [
            patch.object(Service, "_get_services_with_checks", lambda s: s & service),
            patch.object(Service, "_get_service_check_types", lambda s: [check_type]),
            patch.object(Service, "_get_service_check_results", results_for),
        ]

    def test_sync_keeps_the_equal_result_creates_the_new_and_retires_the_rest(self):
        CheckResult = self.env["riverflow.check.result"]
        base = {"check_type": self.check_type, "severity": "warning", "service_id": self.service.id}
        kept = CheckResult.create(dict(base, name="Still due"))
        gone = CheckResult.create(dict(base, name="No longer due"))

        self.service._sync_check_results(
            kept | gone,
            [dict(base, name="Still due"), dict(base, name="Newly due")],
            index_field="service_id",
        )

        self.assertFalse(kept.to_be_deleted, "the equal result is kept, not recreated")
        self.assertTrue(gone.to_be_deleted)
        live = CheckResult.search([("service_id", "=", self.service.id)])
        self.assertEqual(sorted(live.mapped("name")), ["Newly due", "Still due"])
        self.assertIn(kept, live)

    def test_a_result_follows_the_producer_and_routes_to_the_radar_row(self):
        note = {"check_type": self.check_type, "severity": "warning", "name": "A note"}
        patches = self._producer([note])
        for p in patches:
            p.start()
        try:
            self.service.state_id = self.state_b
            result = self.service.check_result_ids
            self.assertEqual(len(result), 1)
            self.assertEqual(result.name, "A note")
            self.assertEqual(result.state_record_id, self.service.state_record_id, "shows on the Radar row")

            self.service.state_id = self.state_a
            self.assertEqual(self.service.check_result_ids, result, "an unchanged result keeps its row")
        finally:
            for p in patches:
                p.stop()

        patches = self._producer([])
        for p in patches:
            p.start()
        try:
            self.service.state_id = self.state_end
            self.assertFalse(self.service.check_result_ids, "a resolved result goes")
        finally:
            for p in patches:
                p.stop()

    def test_a_service_no_producer_claims_is_left_alone(self):
        """Without a claim the compute never syncs, so it costs nothing and removes nothing."""
        manual = self.env["riverflow.check.result"].create(
            {"check_type": self.check_type, "severity": "info", "name": "Kept", "service_id": self.service.id}
        )
        Service = type(self.service)
        with patch.object(Service, "_get_services_with_checks", lambda s: s.browse()):
            self.service.state_id = self.state_b
            self.assertIn(manual, self.service.check_result_ids)

    def test_compare_normalizes_detail_html_and_detects_action_label_changes(self):
        """Equivalent raw HTML and html_sanitize output match in both dict and record
        branches of compare(); changing detail_html or action_label retires the old row."""
        CheckResult = self.env["riverflow.check.result"]
        raw_html = '<p>Contact <a href="/odoo/m-res.partner/1">Alpha BV</a> is a sub-company.</p>'
        base = {
            "check_type": self.check_type,
            "severity": "warning",
            "name": "Sub-contact is a company",
            "service_id": self.service.id,
            "detail_html": raw_html,
            "action_label": "Fix Sub-Company",
        }
        first = CheckResult.create(base)
        second = CheckResult.create(dict(base))

        self.assertTrue(first.compare(dict(base)), "raw HTML matches sanitized field value (dict)")
        self.assertTrue(first.compare(second), "identical records match (record)")

        # Re-sync with identical raw HTML keeps the existing row (no delete/recreate churn).
        self.service._sync_check_results(first, [dict(base)], index_field="service_id")
        self.assertFalse(first.to_be_deleted, "_sync_check_results must not churn unchanged HTML")

        # Changing detail_html retires the old row and creates the new one.
        updated_detail = dict(base, detail_html='<p>Updated details for <a href="/odoo/m-res.partner/2">Beta BV</a>.</p>')
        self.assertFalse(first.compare(updated_detail))
        self.service._sync_check_results(first, [updated_detail], index_field="service_id")
        self.assertTrue(first.to_be_deleted)
        live = CheckResult.search([("service_id", "=", self.service.id), ("id", "!=", second.id)])
        self.assertEqual(len(live), 1)
        self.assertIn("Beta BV", live.detail_html)

        # Changing action_label retires the old row and creates the new one.
        updated_action = dict(updated_detail, action_label="Fix Contact Hierarchy")
        self.assertFalse(live.compare(updated_action))
        self.service._sync_check_results(live, [updated_action], index_field="service_id")
        self.assertTrue(live.to_be_deleted)
        latest = CheckResult.search([("service_id", "=", self.service.id), ("id", "!=", second.id)])
        self.assertEqual(latest.action_label, "Fix Contact Hierarchy")

    def test_action_resolve_default_and_override(self):
        result = self.env["riverflow.check.result"].create(
            {
                "check_type": self.check_type,
                "severity": "warning",
                "name": "Fixable issue",
                "service_id": self.service.id,
                "action_label": "Fix",
            }
        )
        self.assertFalse(result.action_resolve())

        expected_action = {"type": "ir.actions.act_window", "res_model": "res.partner", "target": "new"}
        with patch.object(type(result), "action_resolve", lambda rec: expected_action):
            self.assertEqual(result.action_resolve(), expected_action)

    def test_sync_strips_ambient_default_context_keys(self):
        """A default_* key from an open wizard must not pollute newly synced check results."""
        CheckResult = self.env["riverflow.check.result"]
        base = {
            "check_type": self.check_type,
            "severity": "warning",
            "name": "Clean context check",
            "service_id": self.service.id,
        }
        self.service.with_context(default_action_label="LEAKED")._sync_check_results(
            CheckResult.browse(),
            [base],
            index_field="service_id",
        )
        created = CheckResult.search([("service_id", "=", self.service.id), ("name", "=", "Clean context check")])
        self.assertEqual(len(created), 1)
        self.assertFalse(created.action_label, "default_action_label from context must not leak")
