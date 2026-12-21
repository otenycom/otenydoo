from datetime import timedelta
from unittest import SkipTest

from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


def _end_tx(env):
    env.flush_all()
    env.cr.precommit.data.pop("oteny_audit", None)


@tagged("post_install", "-at_install", "riverflow", "test_staged_draft_and_bulk_multi_state")
class TestStagedDraftAndBulkMultiState(TransactionCase):
    enable_audit_logging = True

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.today = fields.Date.today()
        cls.Service = cls.env["riverflow.service"].with_context(bot_no_inline_dispatch=True)
        cls.Workflow = cls.env["riverflow.workflow"]
        cls.State = cls.env["riverflow.state"]
        cls.Transition = cls.env["riverflow.transition"]
        cls.Chooser = cls.env["riverflow.bulk.transition.wizard"]
        default_action = cls.env.ref("riverflow.transition_action_default")
        service_model = cls.env["ir.model"]._get("riverflow.service")
        partner_model = cls.env["ir.model"]._get("res.partner")

        cls.wf = cls.Workflow.create({
            "name": "Phase3 Draft & Multi-State WF",
            "model_id": service_model.id,
            "enforce_single_open": True,
        })
        cls.st_not_started = cls.State.create({
            "workflow_id": cls.wf.id,
            "name": "Not Started",
            "sequence": 10,
        })
        cls.st_to_renew = cls.State.create({
            "workflow_id": cls.wf.id,
            "name": "To Renew",
            "sequence": 12,
        })
        cls.st_requested = cls.State.create({
            "workflow_id": cls.wf.id,
            "name": "Requested",
            "sequence": 15,
            "deadline_on_entry": "followup",
            "deadline_days": 7,
        })
        cls.st_done = cls.State.create({
            "workflow_id": cls.wf.id,
            "name": "Done",
            "sequence": 20,
            "is_end_state": True,
        })

        cls.child_wf = cls.Workflow.create({
            "name": "Phase3 Draft Child WF",
            "model_id": service_model.id,
        })
        cls.st_child_open = cls.State.create({
            "workflow_id": cls.child_wf.id,
            "name": "Open",
            "sequence": 10,
        })

        cls.t_send_ns = cls.Transition.create({
            "name": "Send Request",
            "from_state_id": cls.st_not_started.id,
            "to_state_id": cls.st_requested.id,
            "action_id": default_action.id,
            "allow_bulk": True,
            "sequence": 10,
            "action_context": "{'followup_in_days': 7}",
        })
        cls.t_send_renew = cls.Transition.create({
            "name": "Send Request",
            "from_state_id": cls.st_to_renew.id,
            "to_state_id": cls.st_requested.id,
            "action_id": default_action.id,
            "allow_bulk": True,
            "sequence": 10,
            "action_context": "{'followup_in_days': 7}",
        })
        cls.t_print = cls.Transition.create({
            "name": "Print Form",
            "from_state_id": cls.st_not_started.id,
            "to_state_id": cls.st_not_started.id,
            "action_id": default_action.id,
            "allow_bulk": False,
            "sequence": 15,
        })
        cls.t_diff_ctx = cls.Transition.create({
            "name": "Send Request",
            "from_state_id": cls.st_requested.id,
            "to_state_id": cls.st_requested.id,
            "action_id": default_action.id,
            "allow_bulk": True,
            "sequence": 20,
            "action_context": "{'followup_in_days': 14}",
        })

        cls.template = cls.Service.create({
            "name": "Collect Draftable Doc",
            "is_this_a_template": True,
            "workflow_id": cls.wf.id,
            "state_id": cls.st_not_started.id,
            "allowed_subject_model_ids": [Command.set([partner_model.id])],
        })
        cls.child_template = cls.Service.create({
            "name": "Immediate Draft Child",
            "is_this_a_template": True,
            "parent_id": cls.template.id,
            "workflow_id": cls.child_wf.id,
            "state_id": cls.st_child_open.id,
            "can_be_root_service": False,
        })
        cls.deferred_child_template = cls.Service.create({
            "name": "Deferred On Requested Child",
            "is_this_a_template": True,
            "parent_id": cls.template.id,
            "workflow_id": cls.child_wf.id,
            "state_id": cls.st_child_open.id,
            "create_on_state_id": cls.st_requested.id,
            "can_be_root_service": False,
        })

        cls.p1 = cls.env["res.partner"].create({"name": "Draft Partner One"})
        cls.p2 = cls.env["res.partner"].create({"name": "Draft Partner Two"})
        cls.p3 = cls.env["res.partner"].create({"name": "Draft Partner Three"})
        cls.p4 = cls.env["res.partner"].create({"name": "Draft Partner Four"})

    def _audit_rows(self, record_ids):
        if "oteny.audit.log" not in self.env:
            return self.env["ir.model"]
        return self.env["oteny.audit.log"].search([
            ("model_name", "=", "riverflow.service"),
            ("record_id", "in", list(record_ids)),
        ])

    def test_staged_draft_invisible_audit_silent_and_24h_cleanup_cron(self):
        """Staged drafts stay archived, produce zero audit rows across create/write/unlink, and clean up after 24h."""
        draft = self.Service._stage_draft_service_from_template(
            self.template.id,
            {"default_res_model": "res.partner", "default_res_id": self.p1.id},
        )
        self.assertFalse(draft.active)
        self.assertTrue(draft.is_draft)
        self.assertTrue(draft._oteny_audit_ignore_record())
        self.assertTrue(self.Service._oteny_audit_ignore_record(draft))
        self.assertEqual(draft.use_project_deadline_from, "self")
        self.assertEqual(draft.project_deadline, self.today + timedelta(days=14))
        self.assertEqual(draft.auto_add_context_ref, "initial")
        self.assertFalse(draft.state_record_id, "draft must not create a riverflow.state.record before activation")
        self.assertFalse(self.Service.search([("id", "=", draft.id)]), "archived draft invisible to normal search")

        draft_children = self.Service.with_context(active_test=False).search([("parent_id", "=", draft.id)])
        self.assertEqual(len(draft_children), 1, "only non-deferred child is staged")
        self.assertFalse(draft_children.active)
        self.assertTrue(draft_children.is_draft)

        # Simulate wizard-open preview write in next transaction
        _end_tx(self.env)
        draft.write({"name": "Preview updated name"})
        _end_tx(self.env)
        if "oteny.audit.log" in self.env:
            self.assertFalse(
                self._audit_rows(draft.ids + draft_children.ids),
                "cancelled draft create + preview write must leave 0 oteny.audit.log rows",
            )

        # Fresh (< 24h) draft is kept by cleanup cron
        self.Service._cron_cleanup_stale_draft_services()
        self.assertTrue(draft.exists())

        # Backdate > 24h -> cron unlinks draft and child cleanly with 0 audit rows
        draft_ids = draft.ids + draft_children.ids
        stale_ts = fields.Datetime.now() - timedelta(hours=25)
        self.env.cr.execute(
            "UPDATE riverflow_service SET create_date = %s WHERE id IN %s",
            (stale_ts, tuple(draft_ids)),
        )
        self.Service._cron_cleanup_stale_draft_services()
        _end_tx(self.env)
        self.assertFalse(self.Service.with_context(active_test=False).search([("id", "in", draft_ids)]))
        if "oteny.audit.log" in self.env:
            self.assertFalse(
                self._audit_rows(draft_ids),
                "cron unlink of abandoned draft must leave 0 oteny.audit.log rows",
            )

    def test_draft_atomic_activation_deadlines_and_audit(self):
        """Confirming a wizard activates root + child, creates state_record, audits, and preserves deadline precedence."""
        # Case 1: Send Request (followup_in_days=7) -> Requested (+7d), spawns deferred child
        draft = self.Service._stage_draft_service_from_template(
            self.template.id,
            {"default_res_model": "res.partner", "default_res_id": self.p1.id},
        )
        _end_tx(self.env)

        action = draft.with_context(transition_id=self.t_send_ns.id)._prepare_transition_action()
        wiz = self.env[action["res_model"]].with_context(**action["context"]).create({})
        wiz.with_context(**action["context"]).action_save()
        _end_tx(self.env)

        self.assertTrue(draft.active)
        self.assertFalse(draft.is_draft)
        self.assertEqual(draft.state_id, self.st_requested)
        self.assertEqual(draft.project_deadline, self.today + timedelta(days=7))
        self.assertTrue(draft.state_record_id)
        active_children = self.Service.search([("parent_id", "=", draft.id)])
        self.assertEqual(len(active_children), 2, "staged child activated + deferred child created on Requested")
        self.assertTrue(all(not c.is_draft and c.active for c in active_children))
        if "oteny.audit.log" in self.env:
            self.assertTrue(self._audit_rows(draft.ids), "activated service must be audited")

        # Case 2: Self-loop Print Form (no deadline keys) -> Not Started, keeps staged +14d deadline
        draft2 = self.Service._stage_draft_service_from_template(
            self.template.id,
            {"default_res_model": "res.partner", "default_res_id": self.p2.id},
        )
        _end_tx(self.env)
        action2 = draft2.with_context(transition_id=self.t_print.id)._prepare_transition_action()
        wiz2 = self.env[action2["res_model"]].with_context(**action2["context"]).create({})
        wiz2.with_context(**action2["context"]).action_save()
        self.assertTrue(draft2.active)
        self.assertFalse(draft2.is_draft)
        self.assertEqual(draft2.state_id, self.st_not_started)
        self.assertEqual(draft2.project_deadline, self.today + timedelta(days=14))

    def test_draft_activation_concurrency_conflict_raises_user_error(self):
        """If another user starts the same single-open workflow before save, activation raises the exact UserError."""
        draft = self.Service._stage_draft_service_from_template(
            self.template.id,
            {"default_res_model": "res.partner", "default_res_id": self.p3.id},
        )
        self.Service.create({
            "name": "Existing Open Service",
            "workflow_id": self.wf.id,
            "state_id": self.st_not_started.id,
            "res_model": "res.partner",
            "res_id": self.p3.id,
        })
        action = draft.with_context(transition_id=self.t_send_ns.id)._prepare_transition_action()
        wiz = self.env[action["res_model"]].with_context(**action["context"]).create({})
        with self.assertRaises(UserError) as ctx:
            wiz.with_context(**action["context"]).action_save()
        self.assertEqual(
            str(ctx.exception),
            "Another user already started this service. Please refresh and continue that service.",
        )
        self.assertTrue(draft.is_draft)
        self.assertFalse(draft.active)

    def test_multi_from_state_bulk_merges_transitions_and_deferred_specs(self):
        """Not Started + To Renew + deferred Missing merge into one Send Request line; drafts stage only on choice."""
        s_ns = self.Service.create({
            "name": "Svc NS",
            "workflow_id": self.wf.id,
            "state_id": self.st_not_started.id,
            "res_model": "res.partner",
            "res_id": self.p1.id,
        })
        s_ren = self.Service.create({
            "name": "Svc To Renew",
            "workflow_id": self.wf.id,
            "state_id": self.st_to_renew.id,
            "res_model": "res.partner",
            "res_id": self.p2.id,
        })
        s_req = self.Service.create({
            "name": "Svc Already Requested",
            "workflow_id": self.wf.id,
            "state_id": self.st_requested.id,
            "res_model": "res.partner",
            "res_id": self.p3.id,
        })

        deferred_specs = [{
            "template_id": self.template.id,
            "from_state_id": self.st_not_started.id,
            "res_model": "res.partner",
            "res_id": self.p4.id,
            "subject_label": self.p4.name,
        }]
        pre_skipped = [{"subject": "Pre Skipped Row", "message": "Left out: already covered"}]

        # Opening chooser must NOT create any draft yet
        before_drafts = self.Service.with_context(active_test=False).search_count([("is_draft", "=", True)])
        chooser_action = self.Chooser._open_for(
            s_ns | s_ren | s_req,
            deferred_specs=deferred_specs,
            pre_skipped=pre_skipped,
        )
        after_open_drafts = self.Service.with_context(active_test=False).search_count([("is_draft", "=", True)])
        self.assertEqual(before_drafts, after_open_drafts, "drafts must not be staged until user chooses transition")

        chooser = self.Chooser.browse(chooser_action["res_id"])
        send_lines = chooser.line_ids.filtered(lambda l: l.transition_id in (self.t_send_ns | self.t_send_renew))
        self.assertEqual(len(send_lines), 1, "Not Started and To Renew Send Request merge into one line")
        self.assertEqual(set(send_lines.transition_ids.ids), {self.t_send_ns.id, self.t_send_renew.id})
        self.assertEqual(send_lines.eligible_count, 3)
        self.assertIn("Not Started, To Renew → Requested", send_lines.label)
        self.assertIn("3 of 5", send_lines.label)

        # Different action_context (followup_in_days=14) stays a separate line
        diff_lines = chooser.line_ids.filtered(lambda l: l.transition_id == self.t_diff_ctx)
        self.assertEqual(len(diff_lines), 1)
        self.assertEqual(diff_lines.eligible_count, 1)

        # Choosing merged Send Request stages the deferred draft and passes all 3 + 2 skipped
        trans_action = send_lines.action_choose()
        ctx = trans_action["context"]
        self.assertEqual(len(ctx["active_ids"]), 3)
        self.assertEqual(set(ctx["riverflow_bulk_transition_ids"]), {self.t_send_ns.id, self.t_send_renew.id})
        self.assertEqual(len(ctx["riverflow_bulk_skipped"]), 2)

        staged = self.Service.with_context(active_test=False).search([
            ("res_model", "=", "res.partner"),
            ("res_id", "=", self.p4.id),
            ("parent_id", "=", False),
            ("is_draft", "=", True),
        ])
        self.assertEqual(len(staged), 1)

        wiz = self.env[trans_action["res_model"]].with_context(**ctx).create({})
        findings = wiz._save_check()
        self.assertEqual(len([f for f in findings if f.get("kind") == "bulk_skipped"]), 2)
        hold = wiz.with_context(**ctx).action_save()
        self.assertEqual(hold.get("tag"), "riverflow_save_check_hold")
        self.assertEqual(wiz.save_check_state, "warning")
        wiz.save_check_confirmed = True
        wiz.with_context(**ctx).action_save()

        self.assertEqual(s_ns.state_id, self.st_requested)
        self.assertEqual(s_ren.state_id, self.st_requested)
        self.assertTrue(staged.active)
        self.assertFalse(staged.is_draft)
        self.assertEqual(staged.state_id, self.st_requested)
        self.assertEqual(s_req.state_id, self.st_requested)
