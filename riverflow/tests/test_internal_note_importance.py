from datetime import datetime

from odoo import Command, fields
from odoo.addons.mail.tools.discuss import Store
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged("post_install", "-at_install", "riverflow", "test_internal_note_importance")
class TestInternalNoteImportance(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        service_model = cls.env["ir.model"]._get("riverflow.service")
        cls.workflow = cls.env["riverflow.workflow"].create(
            {"model_id": service_model.id, "name": "Importance Note WF"}
        )
        cls.state_open = cls.env["riverflow.state"].create(
            {"workflow_id": cls.workflow.id, "name": "Open", "sequence": 10}
        )
        cls.state_booked = cls.env["riverflow.state"].create(
            {"workflow_id": cls.workflow.id, "name": "Booked", "sequence": 20}
        )
        cls.transition_book = cls.env["riverflow.transition"].create(
            {
                "name": "Enter Ticket",
                "from_state_id": cls.state_open.id,
                "to_state_id": cls.state_booked.id,
            }
        )

    def _make_service(self, name="Importance Service"):
        return self.env["riverflow.service"].create(
            {
                "name": name,
                "workflow_id": self.workflow.id,
                "state_id": self.state_open.id,
            }
        )

    def _post_note(self, service, body, riverflow_importance=0):
        return service.message_post(
            body=body,
            message_type="comment",
            subtype_xmlid="mail.mt_note",
            riverflow_importance=riverflow_importance,
        )

    def test_important_note_sorts_ahead_of_newer_regular_notes(self):
        service = self._make_service("Sort Priority")
        self._post_note(service, "RGN - BKK | 8M 331 | ARR 18:15 LT | 26-Aug-26", riverflow_importance=1)
        self._post_note(service, "Regular note 1")
        self._post_note(service, "Regular note 2")
        self._post_note(service, "Regular note 3")
        self._post_note(service, "Regular note 4")

        lines = service.internal_notes_summary.splitlines()
        self.assertEqual(len(lines), 3)
        self.assertEqual(lines[0], "RGN - BKK | 8M 331 | ARR 18:15 LT | 26-Aug-26")
        self.assertEqual(lines[1], "Regular note 4")
        self.assertEqual(lines[2], "Regular note 3")
        self.assertEqual(service.state_record_id.internal_notes_summary, service.internal_notes_summary)

    def test_important_note_is_not_truncated_while_regular_note_is(self):
        service = self._make_service("Truncation")
        long_important = "AMS - SIN - RGN | SQ 323 / SQ 761 | DEP 11:15 LT | ARR 18:15 LT | 26-Aug-26 | Booking ref ABCDEF123456"
        long_regular = "X" * 130
        self.assertGreater(len(long_important), 100)
        self.assertGreater(len(long_regular), 100)

        self._post_note(service, long_important, riverflow_importance=1)
        self._post_note(service, long_regular, riverflow_importance=0)

        lines = service.internal_notes_summary.splitlines()
        self.assertEqual(lines[0], long_important)
        self.assertEqual(len(lines[1]), 100)
        self.assertTrue(lines[1].endswith("..."))

    def test_empty_notes_do_not_consume_top_three_slots(self):
        service = self._make_service("Empty Note Filter")
        self._post_note(service, "Visible note 1")
        self._post_note(service, "Visible note 2")
        self._post_note(service, "Visible note 3")
        empty_msg = self._post_note(service, "Temporary")
        empty_msg.sudo().write({"body": "<p><br></p>"})

        lines = service.internal_notes_summary.splitlines()
        self.assertEqual(lines, ["Visible note 3", "Visible note 2", "Visible note 1"])

    def test_changing_importance_triggers_summary_recompute(self):
        service = self._make_service("Depends Importance")
        msg_old = self._post_note(service, "Old note to promote")
        self._post_note(service, "Newer 1")
        self._post_note(service, "Newer 2")
        self._post_note(service, "Newer 3")

        self.assertNotIn("Old note to promote", service.internal_notes_summary)

        msg_old.riverflow_importance = 1
        lines = service.internal_notes_summary.splitlines()
        self.assertEqual(lines[0], "Old note to promote")
        self.assertEqual(service.state_record_id.internal_notes_summary, service.internal_notes_summary)

        msg_old.riverflow_importance = 0
        self.assertNotIn("Old note to promote", service.internal_notes_summary)
        self.assertEqual(service.state_record_id.internal_notes_summary, service.internal_notes_summary)

    def test_skip_user_write_date_update_suppresses_churn(self):
        service = self._make_service("Skip User Write Date")
        msg = self._post_note(service, "Promoted during migration")
        self._post_note(service, "Newer 1")
        self._post_note(service, "Newer 2")
        self._post_note(service, "Newer 3")
        self.assertTrue(service.internal_notes_summary)

        past = datetime(2026, 1, 10, 9, 0, 0)
        service.user_write_date = past

        service_ctx = service.with_context(skip_user_write_date_update=True)
        msg.with_context(skip_user_write_date_update=True).write({"riverflow_importance": 1})
        self.assertTrue(service_ctx.internal_notes_summary.startswith("Promoted during migration"))
        self.assertEqual(service.user_write_date, past)

        # Without the context flag, a summary change still updates user_write_date.
        msg.write({"riverflow_importance": 0})
        self.assertFalse(service.internal_notes_summary.startswith("Promoted during migration"))
        self.assertGreater(service.user_write_date, past)

    def test_airline_ticket_wizard_manual_note_supersedes_prior_important_note(self):
        service = self._make_service("Ticket Wizard Supersede")
        regular_note = self._post_note(service, "Regular chatter note", riverflow_importance=0)
        prior_important = self._post_note(service, "OLD ROUTE | KL 875", riverflow_importance=1)

        wizard = self.env["riverflow.enter.airline.ticket.wizard"].create(
            {
                "transition_id": self.transition_book.id,
                "records_to_transition_ids": [Command.set([service.id])],
                "date": fields.Date.today(),
                "supply_unit_price": 450.0,
                "use_existing_attachment": True,
                "new_note": "<p>AMS - BKK | KL 875 | ARR 10:00 LT</p>",
            }
        )
        wizard.action_save()

        self.assertEqual(
            prior_important.riverflow_importance, 0, "Prior important note should be demoted, not overwritten"
        )
        self.assertIn("OLD ROUTE | KL 875", prior_important.body)
        self.assertEqual(regular_note.riverflow_importance, 0)

        important_notes = service.internal_note_ids.filtered(lambda m: m.riverflow_importance > 0)
        self.assertEqual(len(important_notes), 1)
        self.assertEqual(important_notes.riverflow_importance, 1)
        self.assertIn("AMS - BKK | KL 875 | ARR 10:00 LT", important_notes.body)
        self.assertTrue(service.internal_notes_summary.startswith("AMS - BKK | KL 875 | ARR 10:00 LT"))

    def test_airline_ticket_wizard_blank_note_preserves_existing_important_note(self):
        service = self._make_service("Ticket Wizard Blank Note")
        existing_important = self._post_note(service, "Wilma parsed route | KL 875", riverflow_importance=1)

        wizard = self.env["riverflow.enter.airline.ticket.wizard"].create(
            {
                "transition_id": self.transition_book.id,
                "records_to_transition_ids": [Command.set([service.id])],
                "date": fields.Date.today(),
                "supply_unit_price": 450.0,
                "use_existing_attachment": True,
                "new_note": "<p><br></p>",
            }
        )
        wizard.action_save()

        self.assertEqual(
            existing_important.riverflow_importance, 1, "Blank new_note must not demote existing important note"
        )
        self.assertEqual(len(service.internal_note_ids), 1)

    def test_importance_in_message_store_payload_and_views(self):
        service = self._make_service("Store And Views")
        msg_imp = self._post_note(service, "Important note", riverflow_importance=1)
        msg_reg = self._post_note(service, "Regular note", riverflow_importance=0)

        payload = Store().add(msg_imp | msg_reg).get_result()
        by_id = {row["id"]: row for row in payload.get("mail.message", [])}
        self.assertEqual(by_id[msg_imp.id]["riverflow_importance"], 1)
        self.assertEqual(by_id[msg_reg.id]["riverflow_importance"], 0)

        # Verify inherited Settings -> Technical -> Discuss -> Messages views compile cleanly
        # and include the riverflow_importance field for debug-mode users.
        admin_with_debug = self.env.user
        group_no_one = self.env.ref("base.group_no_one")
        admin_with_debug.write({"group_ids": [Command.link(group_no_one.id)]})
        MailMessage = self.env["mail.message"].with_user(admin_with_debug)
        list_view = MailMessage.get_view(view_id=self.env.ref("mail.view_message_tree").id, view_type="list")
        form_view = MailMessage.get_view(view_id=self.env.ref("mail.mail_message_view_form").id, view_type="form")
        self.assertIn('name="riverflow_importance"', list_view["arch"])
        self.assertIn('name="riverflow_importance"', form_view["arch"])
