"""Tests for ``riverflow.state.mixin._enter_state_programmatically`` and the
shared ``_run_state_entry_cascades`` post-write cascade helper."""

from datetime import date, timedelta

from odoo import fields
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged("post_install", "-at_install", "riverflow", "test_enter_state_programmatically")
class TestEnterStateProgrammatically(TransactionCase):
    enable_audit_logging = True

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Workflow = cls.env["riverflow.workflow"]
        State = cls.env["riverflow.state"]
        Transition = cls.env["riverflow.transition"]
        service_model = cls.env["ir.model"]._get("riverflow.service")
        default_action = cls.env.ref("riverflow.transition_action_default")

        cls.Service = cls.env["riverflow.service"].with_context(bot_no_inline_dispatch=True)
        cls.today = fields.Date.today()

        # Main workflow exercising deadline_on_entry modes, bot_stage, and child cascades.
        cls.workflow = Workflow.create({
            "name": "Programmatic Entry WF",
            "model_id": service_model.id,
        })
        cls.state_open = State.create({
            "workflow_id": cls.workflow.id,
            "name": "Open",
            "sequence": 10,
        })
        cls.state_keep = State.create({
            "workflow_id": cls.workflow.id,
            "name": "Keep",
            "sequence": 20,
            "deadline_on_entry": "keep",
        })
        cls.state_rule = State.create({
            "workflow_id": cls.workflow.id,
            "name": "On Rule",
            "sequence": 30,
            "deadline_on_entry": "rule",
            "deadline_rule_from": "root",
            "deadline_days": -3,
        })
        cls.state_followup = State.create({
            "workflow_id": cls.workflow.id,
            "name": "Follow-up",
            "sequence": 40,
            "deadline_on_entry": "followup",
            "deadline_days": 7,
        })
        cls.state_clear = State.create({
            "workflow_id": cls.workflow.id,
            "name": "No Deadline",
            "sequence": 50,
            "deadline_on_entry": "clear",
        })
        cls.state_waiting_children = State.create({
            "workflow_id": cls.workflow.id,
            "name": "Waiting Children",
            "sequence": 60,
            "auto_progress_on_children_done": True,
        })
        cls.state_after_children = State.create({
            "workflow_id": cls.workflow.id,
            "name": "After Children",
            "sequence": 70,
        })
        cls.state_done_today = State.create({
            "workflow_id": cls.workflow.id,
            "name": "Done",
            "sequence": 80,
            "is_end_state": True,
            "deadline_on_entry": "today",
            "auto_done_children_on_enter": True,
        })
        cls.state_cancelled_subtree = State.create({
            "workflow_id": cls.workflow.id,
            "name": "Cancelled Subtree",
            "sequence": 90,
            "is_end_state": True,
            "is_cancelled_state": True,
            "auto_done_children_on_enter": True,
            "hide_in_statusbar": True,
        })
        cls.state_signal_cancel = State.create({
            "workflow_id": cls.workflow.id,
            "name": "Ended With Signal",
            "sequence": 100,
            "is_end_state": True,
            "execute_child_transitions": "cancel",
            "hide_in_statusbar": True,
        })
        cls.state_bot_run = State.create({
            "workflow_id": cls.workflow.id,
            "name": "Bot Running",
            "sequence": 110,
            "bot_stage": "in_progress",
            "is_owned_by_bot": True,
            "bot_timeout_minutes": 30,
            "hide_in_statusbar": True,
        })

        # Child workflow with unstarted->cancelled transition matching parent signal "cancel".
        cls.child_workflow = Workflow.create({
            "name": "Programmatic Child WF",
            "model_id": service_model.id,
        })
        cls.child_open = State.create({
            "workflow_id": cls.child_workflow.id,
            "name": "Not Started",
            "sequence": 10,
        })
        cls.child_started = State.create({
            "workflow_id": cls.child_workflow.id,
            "name": "In Progress",
            "sequence": 20,
        })
        cls.child_done = State.create({
            "workflow_id": cls.child_workflow.id,
            "name": "Done",
            "sequence": 30,
            "is_end_state": True,
        })
        cls.child_cancelled = State.create({
            "workflow_id": cls.child_workflow.id,
            "name": "Cancelled",
            "sequence": 40,
            "is_end_state": True,
            "is_cancelled_state": True,
        })
        cls.child_cancel_transition = Transition.create({
            "name": "Cancel",
            "workflow_id": cls.child_workflow.id,
            "from_state_id": cls.child_open.id,
            "to_state_id": cls.child_cancelled.id,
            "action_id": default_action.id,
            "execute_on_parent_transitions": "cancel",
        })

        cls.root_deadline = date(2030, 8, 20)
        cls.root = cls.Service.create({
            "name": "Root Service",
            "workflow_id": cls.workflow.id,
            "state_id": cls.state_open.id,
            "use_project_deadline_from": "self",
            "project_deadline": cls.root_deadline,
        })

    def _service(self, name, workflow, state, parent=None, **vals):
        return self.Service.create({
            "name": name,
            "workflow_id": workflow.id,
            "state_id": state.id,
            "parent_id": parent.id if parent else False,
            "use_project_deadline_from": "self",
            "project_deadline": date(2029, 2, 1),
            **vals,
        })

    def _remarks(self, service, key=None):
        if "oteny.audit.log" not in self.env:
            return None
        domain = [
            ("model_name", "=", "riverflow.service"),
            ("record_id", "=", service.id),
            ("change_type", "=", "r"),
        ]
        if key:
            domain.append(("field_name", "=", key))
        return self.env["oteny.audit.log"].search(domain, order="id")

    def test_applies_deadline_on_entry_modes(self):
        service = self._service("Deadline Modes", self.workflow, self.state_open, parent=self.root)

        self.assertTrue(service._enter_state_programmatically(self.state_keep))
        self.assertEqual(service.state_id, self.state_keep)
        self.assertEqual((service.use_project_deadline_from, service.project_deadline), ("self", date(2029, 2, 1)))

        self.assertTrue(service._enter_state_programmatically(self.state_rule))
        self.assertEqual(service.use_project_deadline_from, "root")
        self.assertEqual(service.deadline, self.root_deadline - timedelta(days=3))

        self.assertTrue(service._enter_state_programmatically(self.state_followup))
        self.assertEqual(
            (service.use_project_deadline_from, service.project_deadline),
            ("self", self.today + timedelta(days=7)),
        )

        self.assertTrue(service._enter_state_programmatically(self.state_clear))
        self.assertEqual((service.use_project_deadline_from, service.project_deadline), ("self", False))

        self.assertTrue(service._enter_state_programmatically(self.state_done_today))
        self.assertEqual((service.use_project_deadline_from, service.project_deadline), ("self", self.today))

    def test_preserves_explicit_deadline_override_in_vals(self):
        custom = date(2031, 4, 15)

        # Explicit project_deadline + use_project_deadline_from overrides state's today rule.
        service_fixed = self._service("Explicit Fixed", self.workflow, self.state_open, parent=self.root)
        caller_vals = {
            "use_project_deadline_from": "self",
            "project_deadline": custom,
            "days_relative_to_project": 0,
        }
        snapshot = dict(caller_vals)
        self.assertTrue(service_fixed._enter_state_programmatically(self.state_done_today, vals=caller_vals))
        self.assertEqual(caller_vals, snapshot, "caller vals dict must not be mutated")
        self.assertEqual((service_fixed.use_project_deadline_from, service_fixed.project_deadline), ("self", custom))

        # Explicit deadline key overrides state's today rule.
        service_deadline = self._service("Explicit Deadline", self.workflow, self.state_open, parent=self.root)
        self.assertTrue(service_deadline._enter_state_programmatically(self.state_done_today, vals={"deadline": custom}))
        self.assertEqual((service_deadline.use_project_deadline_from, service_deadline.deadline), ("self", custom))

        # Explicit use_project_deadline_from rule overrides state's today rule.
        service_rule = self._service("Explicit Rule", self.workflow, self.state_open, parent=self.root)
        self.assertTrue(
            service_rule._enter_state_programmatically(
                self.state_done_today,
                vals={"use_project_deadline_from": "root", "days_relative_to_project": -4},
            )
        )
        self.assertEqual(service_rule.use_project_deadline_from, "root")
        self.assertEqual(service_rule.deadline, self.root_deadline - timedelta(days=4))

        # Non-deadline vals still apply target_state's deadline_on_entry.
        service_non_dl = self._service("Non-deadline Vals", self.workflow, self.state_open, parent=self.root)
        self.assertTrue(
            service_non_dl._enter_state_programmatically(self.state_done_today, vals={"name": "Renamed"})
        )
        self.assertEqual(service_non_dl.name, "Renamed")
        self.assertEqual(service_non_dl.project_deadline, self.today)

    def test_audit_log_remark_logged_with_state_change_transaction(self):
        if "oteny.audit.log" not in self.env:
            self.skipTest("oteny_audit is not installed")
        service = self._service("Audited", self.workflow, self.state_open)
        self.env.flush_all()
        self.env.cr.precommit.data.pop("oteny_audit", None)

        self.assertTrue(
            service._enter_state_programmatically(self.state_done_today, remark="Closed by automated rule.")
        )
        # Trigger oteny_audit's deferred scalar-write flush mid-test (normally
        # runs automatically at transaction commit) to assert the state_id row
        # shares the remark's transaction_id.
        self.env.flush_all()

        remarks = self._remarks(service, "process")
        self.assertEqual(remarks.mapped("new_value_display_name"), ["Closed by automated rule."])
        self.assertEqual(remarks.field_display_name, "Transition")

        state_row = self.env["oteny.audit.log"].search([
            ("model_name", "=", "riverflow.service"),
            ("record_id", "=", service.id),
            ("field_name", "=", "state_id"),
            ("change_type", "=", "u"),
        ])
        self.assertEqual(len(state_row), 1)
        self.assertEqual(remarks.transaction_id, state_row.transaction_id)

        # Without remark, no remark row is added.
        silent = self._service("Silent", self.workflow, self.state_open)
        self.assertTrue(silent._enter_state_programmatically(self.state_keep))
        self.assertFalse(self._remarks(silent, "process"))

    def test_creates_deferred_children_on_entry(self):
        template = self.Service.create({
            "name": "Deferred Parent Template",
            "workflow_id": self.workflow.id,
            "state_id": self.state_open.id,
            "is_this_a_template": True,
        })
        self.Service.create({
            "name": "Deferred Child Template",
            "parent_id": template.id,
            "workflow_id": self.child_workflow.id,
            "state_id": self.child_open.id,
            "create_on_state_id": self.state_followup.id,
        })

        service = self.Service.with_context(
            default_res_model="res.partner",
            default_res_id=self.env.company.partner_id.id,
        )._create_services_from_template(template.id)
        self.assertFalse(service.child_ids, "deferred child must not exist before target state")

        self.assertTrue(service._enter_state_programmatically(self.state_followup))
        self.assertEqual(service.child_ids.mapped("name"), ["Deferred Child Template"])

    def test_check_parent_auto_progress_on_child_entry(self):
        parent = self._service("Waiting Parent", self.workflow, self.state_waiting_children)
        child = self._service("Only Child", self.child_workflow, self.child_open, parent=parent)

        self.assertTrue(child._enter_state_programmatically(self.child_done))

        self.assertEqual(child.state_id, self.child_done)
        self.assertEqual(parent.state_id, self.state_after_children)
        if "oteny.audit.log" in self.env:
            self.assertEqual(
                self._remarks(parent, "process").mapped("new_value_display_name"),
                ["After Children. Executed by child services."],
            )

    def test_cascade_done_and_cancel_to_children(self):
        # Done cascade (direct children move to first non-cancelled end state).
        parent_done = self._service("Done Parent", self.workflow, self.state_open)
        child_a = self._service("Open Child", self.child_workflow, self.child_open, parent=parent_done)
        self.assertTrue(parent_done._enter_state_programmatically(self.state_done_today))
        self.assertEqual(child_a.state_id, self.child_done)
        if "oteny.audit.log" in self.env:
            self.assertEqual(
                self._remarks(child_a, "process").mapped("new_value_display_name"),
                ["Done. Executed by parent."],
            )

        # Cancel cascade (full subtree moves to cancelled end state).
        parent_cancel = self._service("Cancel Parent", self.workflow, self.state_open)
        done_mid = self._service("Done Marker", self.child_workflow, self.child_done, parent=parent_cancel)
        open_leaf = self._service("Open Grandchild", self.child_workflow, self.child_open, parent=done_mid)
        self.assertTrue(parent_cancel._enter_state_programmatically(self.state_cancelled_subtree))
        self.assertEqual(done_mid.state_id, self.child_done, "already-closed child stays Done")
        self.assertEqual(open_leaf.state_id, self.child_cancelled, "open grandchild is cancelled")

    def test_execute_child_transitions_on_entry(self):
        parent = self._service("Signal Parent", self.workflow, self.state_open)
        unstarted = self._service("Unstarted Child", self.child_workflow, self.child_open, parent=parent)
        started = self._service("Started Child", self.child_workflow, self.child_started, parent=parent)

        self.assertTrue(parent._enter_state_programmatically(self.state_signal_cancel))

        self.assertEqual(unstarted.state_id, self.child_cancelled)
        self.assertEqual(started.state_id, self.child_started, "started child without signal stays open")

    def test_bot_claim_fence_skips_live_run(self):
        # Live bot claim: in_progress + bot_work_started_at + bot_run_started_at within SLA.
        parent = self._service("Bot Claimed", self.workflow, self.state_bot_run)
        parent.bot_run_started_at = fields.Datetime.now()
        child = self._service("Protected Child", self.child_workflow, self.child_open, parent=parent)
        self.assertTrue(parent._bot_claim_is_live())

        result = parent._enter_state_programmatically(
            self.state_done_today,
            vals={"name": "Must Not Change"},
            remark="Must Not Log",
        )
        self.assertFalse(result)
        self.assertEqual(parent.state_id, self.state_bot_run)
        self.assertEqual(parent.name, "Bot Claimed")
        self.assertEqual(child.state_id, self.child_open, "cascades must not run when skipped")
        if "oteny.audit.log" in self.env:
            self.assertFalse(self._remarks(parent, "process"))

        # Bot caller context bypasses the human fence (matches _bot_assert_human_transition_allowed).
        result_bot = parent.with_context(riverflow_bot_caller=True)._enter_state_programmatically(
            self.state_done_today,
            remark="Finished by bot.",
        )
        self.assertTrue(result_bot)
        self.assertEqual(parent.state_id, self.state_done_today)
        self.assertEqual(child.state_id, self.child_done)

        # Claimed but unconsumed dispatch (bot_run_started_at unset) is NOT live -> allowed.
        unconsumed = self._service("Unconsumed", self.workflow, self.state_bot_run)
        self.assertFalse(unconsumed._bot_claim_is_live())
        self.assertTrue(unconsumed._enter_state_programmatically(self.state_done_today))
        self.assertEqual(unconsumed.state_id, self.state_done_today)

        # Expired SLA (past bot_timeout_minutes) is NOT live -> allowed.
        expired = self._service("Expired", self.workflow, self.state_bot_run)
        expired.write({
            "bot_work_started_at": fields.Datetime.now() - timedelta(minutes=45),
            "bot_run_started_at": fields.Datetime.now() - timedelta(minutes=44),
        })
        self.assertFalse(expired._bot_claim_is_live())
        self.assertTrue(expired._enter_state_programmatically(self.state_done_today))
        self.assertEqual(expired.state_id, self.state_done_today)

    def test_same_state_update_and_idempotent_noop(self):
        historical = date(2025, 11, 10)
        done_service = self._service(
            "Already Done",
            self.workflow,
            self.state_done_today,
            project_deadline=historical,
        )

        # Same state with no vals -> idempotent no-op, historical deadline preserved, no remark.
        self.assertFalse(
            done_service._enter_state_programmatically(self.state_done_today, remark="Duplicate close")
        )
        self.assertEqual(done_service.project_deadline, historical)
        if "oteny.audit.log" in self.env:
            self.assertFalse(self._remarks(done_service, "process"))

        # Empty target_state -> clean False.
        self.assertFalse(done_service._enter_state_programmatically(self.env["riverflow.state"]))

        # Same state WITH explicit vals -> writes vals, logs remark, skips state-entry cascades.
        open_service = self._service("Stay Open", self.workflow, self.state_followup)
        refreshed = date(2030, 5, 1)
        self.assertTrue(
            open_service._enter_state_programmatically(
                self.state_followup,
                vals={
                    "use_project_deadline_from": "self",
                    "project_deadline": refreshed,
                    "days_relative_to_project": 0,
                },
                remark="Deadline refreshed in same state.",
            )
        )
        self.assertEqual(open_service.state_id, self.state_followup)
        self.assertEqual(open_service.project_deadline, refreshed)
        if "oteny.audit.log" in self.env:
            self.assertEqual(
                self._remarks(open_service, "process").mapped("new_value_display_name"),
                ["Deadline refreshed in same state."],
            )
