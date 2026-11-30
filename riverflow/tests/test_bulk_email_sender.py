import base64

from odoo import Command
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "riverflow", "test_bulk_email_sender")
class TestBulkEmailSender(TransactionCase):
    """Bulk e-mail transitions on riverflow.service.email.sender.wizard:
    each service gets its own rendered subject, body, recipients, and attachment
    copies, and missing recipients block sending before any e-mail goes out."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Service = cls.env["riverflow.service"]
        cls.Partner = cls.env["res.partner"]
        cls.Workflow = cls.env["riverflow.workflow"]
        cls.State = cls.env["riverflow.state"]
        cls.Transition = cls.env["riverflow.transition"]

        cls.team = cls.Partner.create({
            "name": "Bulk Mail Team",
            "email": "team@example.com",
            "is_riverflow_team": True,
        })
        cls.partner_a = cls.Partner.create({
            "name": "Recipient Alpha",
            "email": "alpha@example.com",
        })
        cls.partner_b = cls.Partner.create({
            "name": "Recipient Beta",
            "email": "beta@example.com",
        })

        cls.workflow = cls.Workflow.create({
            "name": "Bulk Mail Test Workflow",
            "model_id": cls.env.ref("riverflow.model_riverflow_service").id,
        })
        cls.state_open = cls.State.create({
            "name": "Not Started",
            "workflow_id": cls.workflow.id,
            "sequence": 10,
        })
        cls.state_requested = cls.State.create({
            "name": "Requested",
            "workflow_id": cls.workflow.id,
            "sequence": 20,
        })

        cls.mail_template = cls.env["mail.template"].create({
            "name": "Bulk Request Template",
            "model_id": cls.env.ref("riverflow.model_riverflow_service").id,
            "subject": "Request for {{ object.name }}",
            "body_html": "<p>Hello for <t t-out='object.name'/></p>",
        })
        cls.static_att = cls.env["ir.attachment"].create({
            "name": "StaticForm.pdf",
            "datas": base64.b64encode(b"%PDF-1.4 static"),
            "mimetype": "application/pdf",
            "res_model": "mail.template",
            "res_id": cls.mail_template.id,
        })
        cls.mail_template.attachment_ids = [Command.link(cls.static_att.id)]

        cls.email_action = cls.env.ref("riverflow.transition_action_email_sender")
        cls.transition = cls.Transition.create({
            "name": "Send Bulk Request",
            "workflow_id": cls.workflow.id,
            "from_state_id": cls.state_open.id,
            "to_state_id": cls.state_requested.id,
            "action_id": cls.email_action.id,
            "mail_template_id": cls.mail_template.id,
            "allow_bulk": True,
            "action_context": "{'keep_service_name': True}",
        })

    def _make_service(self, name, follower=None):
        svc = self.Service.create({
            "name": name,
            "workflow_id": self.workflow.id,
            "state_id": self.state_open.id,
            "responsible_team_id": self.team.id,
        })
        if follower:
            svc.message_subscribe(partner_ids=[follower.id])
        return svc

    def _open_bulk_wizard(self, services, extra_vals=None):
        ctx = {
            "active_model": "riverflow.service",
            "active_ids": services.ids,
            "transition_id": self.transition.id,
            "keep_service_name": True,
            "riverflow_bulk": True,
        }
        Wizard = self.env["riverflow.service.email.sender.wizard"].with_context(**ctx)
        defaults = Wizard.default_get(list(Wizard._fields))
        if extra_vals:
            defaults.update(extra_vals)
        return Wizard.create(defaults)

    def test_bulk_send_renders_per_service_and_copies_uploads(self):
        svc_a = self._make_service("Ship Alpha WA", follower=self.partner_a)
        svc_b = self._make_service("Ship Beta WA", follower=self.partner_b)

        upload = self.env["ir.attachment"].create({
            "name": "ExtraNote.pdf",
            "datas": base64.b64encode(b"%PDF-1.4 extra"),
            "mimetype": "application/pdf",
            "res_model": "riverflow.service.email.sender.wizard",
            "res_id": 0,
        })
        wizard = self._open_bulk_wizard(svc_a | svc_b)
        self.assertTrue(wizard.is_bulk_mode)
        self.assertIn("2 of 2", wizard.bulk_recipient_summary)
        self.assertIn("alpha@example.com", wizard.bulk_recipient_summary)
        self.assertIn("beta@example.com", wizard.bulk_recipient_summary)
        self.assertIn(self.static_att, wizard.attachment_ids)
        wizard.attachment_ids = [Command.link(upload.id)]

        result = wizard.action_save()
        self.assertFalse(wizard._save_check_is_held(result))

        # Both services transitioned and kept their own names
        self.assertEqual(svc_a.state_id, self.state_requested)
        self.assertEqual(svc_b.state_id, self.state_requested)
        self.assertEqual(svc_a.name, "Ship Alpha WA")
        self.assertEqual(svc_b.name, "Ship Beta WA")

        msg_a = svc_a.message_ids.filtered(lambda m: m.message_type == "email")[:1]
        msg_b = svc_b.message_ids.filtered(lambda m: m.message_type == "email")[:1]
        self.assertTrue(msg_a)
        self.assertTrue(msg_b)

        # Each received its own subject, body, and recipient — zero leak from [0]
        self.assertEqual(msg_a.subject, "Request for Ship Alpha WA")
        self.assertIn("Ship Alpha WA", msg_a.body)
        self.assertNotIn("Ship Beta WA", msg_a.body)
        self.assertEqual(msg_a.partner_ids, self.partner_a)

        self.assertEqual(msg_b.subject, "Request for Ship Beta WA")
        self.assertIn("Ship Beta WA", msg_b.body)
        self.assertNotIn("Ship Alpha WA", msg_b.body)
        self.assertEqual(msg_b.partner_ids, self.partner_b)

        # Both received static template attachment AND their own copy of uploaded file
        self.assertIn("StaticForm.pdf", msg_a.attachment_ids.mapped("name"))
        self.assertIn("ExtraNote.pdf", msg_a.attachment_ids.mapped("name"))
        self.assertIn("StaticForm.pdf", msg_b.attachment_ids.mapped("name"))
        self.assertIn("ExtraNote.pdf", msg_b.attachment_ids.mapped("name"))
        extra_a = msg_a.attachment_ids.filtered(lambda a: a.name == "ExtraNote.pdf")
        extra_b = msg_b.attachment_ids.filtered(lambda a: a.name == "ExtraNote.pdf")
        self.assertNotEqual(extra_a.id, extra_b.id)
        self.assertEqual(extra_a.res_id, svc_a.id)
        self.assertEqual(extra_b.res_id, svc_b.id)

    def test_bulk_send_save_check_blocks_missing_recipient(self):
        svc_ok = self._make_service("Ship Ready WA", follower=self.partner_a)
        svc_missing = self._make_service("Ship NoContact WA", follower=None)

        wizard = self._open_bulk_wizard(svc_ok | svc_missing)
        self.assertTrue(wizard.is_bulk_mode)
        self.assertIn("1 of 2", wizard.bulk_recipient_summary)
        self.assertIn("Ship NoContact WA", wizard.bulk_recipient_summary)

        result = wizard.action_save()
        self.assertTrue(wizard._save_check_is_held(result))
        self.assertEqual(wizard.save_check_state, "error")
        self.assertTrue(
            any(f.get("kind") == "bulk_missing_recipient" for f in wizard.save_check_findings)
        )
        # Neither service transitioned and zero emails were posted
        self.assertEqual(svc_ok.state_id, self.state_open)
        self.assertEqual(svc_missing.state_id, self.state_open)
        self.assertFalse(svc_ok.message_ids.filtered(lambda m: m.message_type == "email"))
        self.assertFalse(svc_missing.message_ids.filtered(lambda m: m.message_type == "email"))

    def test_bulk_send_save_check_blocks_missing_template(self):
        svc_a = self._make_service("Ship NoTpl A", follower=self.partner_a)
        svc_b = self._make_service("Ship NoTpl B", follower=self.partner_b)
        (svc_a | svc_b).write({"mail_template_id": False})

        wizard = self._open_bulk_wizard(svc_a | svc_b, extra_vals={"mail_template_id": False, "body": False})
        self.assertTrue(wizard.is_bulk_mode)
        self.assertIn("Select an e-mail template", wizard.bulk_recipient_summary)

        result = wizard.action_save()
        self.assertTrue(wizard._save_check_is_held(result))
        self.assertTrue(
            any(f.get("kind") == "bulk_missing_template" for f in wizard.save_check_findings)
        )
