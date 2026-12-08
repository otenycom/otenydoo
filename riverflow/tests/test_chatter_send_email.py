"""Send Email in the chatter (plan riverflow/plans/chatter-send-message.md).

- The thread data tells the chatter which e-mail button to show (§ 5): Send Email on a
  riverflow record and on a contact.
- Without an incoming e-mail, Send Email opens the e-mail transition of the state, a choice
  when there are more or when each sends a document, else the fallback Send Email service,
  which is made only on send (decisions 2 and 3).
- With an incoming e-mail, it opens the reply wizard, which answers the sender, keeps the
  state and marks the e-mails as reviewed (§ 5 B, decision 4).
- Without an incoming e-mail and without an e-mail transition, an e-mail that went out from
  the record gets the reply wizard with its recipients, as Reply All on a sent e-mail (§ 10).
- The writer is never a recipient (decision 6).
- A contact's Send Email service goes on its top-level contact (§ 5 D).
"""

from datetime import timedelta

from odoo.addons.mail.tools.discuss import Store
from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged("post_install", "-at_install", "riverflow", "test_chatter_send_email")
class TestChatterSendEmail(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        service_model = cls.env["ir.model"]._get("riverflow.service")
        Transition = cls.env["riverflow.transition"]
        cls.plain_action = cls.env.ref("riverflow.transition_action_email_sender")
        cls.document_action = cls.env["riverflow.transition.action"].create(
            {
                "name": "Test Send Document",
                "description": "Renders and e-mails a document",
                "odoo_view": "view_service_email_sender_form",
                "model_id": service_model.id,
                "sends_email": True,
            }
        )
        cls.workflow = cls.env["riverflow.workflow"].create({"model_id": service_model.id, "name": "Chatter Mail WF"})
        cls.state_quiet = cls.env["riverflow.state"].create(
            {"workflow_id": cls.workflow.id, "name": "Quiet", "sequence": 10}
        )
        cls.state_one = cls.env["riverflow.state"].create(
            {"workflow_id": cls.workflow.id, "name": "One mail", "sequence": 20}
        )
        cls.state_two = cls.env["riverflow.state"].create(
            {"workflow_id": cls.workflow.id, "name": "Two mails", "sequence": 30}
        )
        cls.state_doc = cls.env["riverflow.state"].create(
            {"workflow_id": cls.workflow.id, "name": "Document", "sequence": 40}
        )
        cls.state_end = cls.env["riverflow.state"].create(
            {"workflow_id": cls.workflow.id, "name": "Sent", "sequence": 50}
        )
        default_action = cls.env.ref("riverflow.transition_action_default")
        Transition.create(
            {"name": "Just move", "from_state_id": cls.state_quiet.id, "to_state_id": cls.state_end.id,
             "action_id": default_action.id}
        )
        cls.trans_one = Transition.create(
            {"name": "Mail it", "from_state_id": cls.state_one.id, "to_state_id": cls.state_end.id,
             "action_id": cls.plain_action.id}
        )
        Transition.create(
            {"name": "Mail A", "from_state_id": cls.state_two.id, "to_state_id": cls.state_end.id,
             "action_id": cls.plain_action.id, "sequence": 10}
        )
        Transition.create(
            {"name": "Mail B", "from_state_id": cls.state_two.id, "to_state_id": cls.state_end.id,
             "action_id": cls.document_action.id, "sequence": 20}
        )
        cls.trans_doc = Transition.create(
            {"name": "Send contract", "from_state_id": cls.state_doc.id, "to_state_id": cls.state_end.id,
             "action_id": cls.document_action.id}
        )
        cls.client = cls.env["res.partner"].create({"name": "Client Contact", "email": "contact@client.example"})
        cls.agent = cls.env["res.partner"].create({"name": "Agency Contact", "email": "sara@agency.example"})
        cls.writer = cls.env.user.partner_id

    def _service(self, state):
        return self.env["riverflow.service"].create(
            {"name": "Collect the declaration", "workflow_id": self.workflow.id, "state_id": state.id}
        )

    def _incoming_email(self, record, author, **values):
        """An e-mail as the mail gateway posts it: created by the system user."""
        root = self.env.ref("base.user_root")
        return (
            self.env["mail.message"]
            .with_user(root)
            .create(
                dict(
                    {
                        "model": record._name,
                        "res_id": record.id,
                        "message_type": "email",
                        "subtype_id": self.env.ref("mail.mt_comment").id,
                        "author_id": author.id,
                        "subject": "The declaration",
                        "body": "<p>Here it is.</p>",
                    },
                    **values,
                )
            )
            .with_user(self.env.user)
        )

    def _staff(self, login):
        return self.env["res.users"].create(
            {"name": login.replace(".", " ").title(), "login": login, "email": f"{login}@company.example",
             "group_ids": [(4, self.env.ref("base.group_user").id)]}
        )

    def _sent_email(self, record, author, recipients, **values):
        """An e-mail that staff sent from the record, as a transition or the reply wizard
        posts it: the recipients are its partner_ids."""
        return self.env["mail.message"].create(
            dict(
                {
                    "model": record._name,
                    "res_id": record.id,
                    "message_type": "email",
                    "subtype_id": self.env.ref("mail.mt_comment").id,
                    "author_id": author.id,
                    "partner_ids": [(6, 0, recipients.ids)],
                    "subject": "Taxi order",
                    "body": "<p>Please pick him up at 08:30.</p>",
                },
                **values,
            )
        )

    def _thread_values(self, record):
        store = Store()
        record._thread_to_store(store, [], request_list=["riverflowEmailMode"])
        threads = store.get_result().get("mail.thread", [])
        return next((t for t in threads if t["id"] == record.id and t["model"] == record._name), {})

    # ---- the button ------------------------------------------------------------------

    def test_thread_data_names_the_mode_and_the_incoming_emails(self):
        service = self._service(self.state_quiet)
        self.assertEqual(self._thread_values(service)["riverflowEmailMode"], "send_email")
        self.assertEqual(self._thread_values(service)["riverflowIncomingEmailIds"], [])
        message = self._incoming_email(service, self.client)
        self.assertEqual(self._thread_values(service)["riverflowIncomingEmailIds"], [message.id])
        self.assertEqual(self._thread_values(self.client)["riverflowEmailMode"], "send_email")

    def test_one_plain_transition_opens_it(self):
        action = self._service(self.state_one).action_riverflow_send_email()
        self.assertEqual(action["res_model"], "riverflow.service.email.sender.wizard")
        self.assertEqual(action["context"]["transition_id"], self.trans_one.id)

    def test_two_transitions_open_the_choice(self):
        action = self._service(self.state_two).action_riverflow_send_email()
        choice = self.env["riverflow.send.email.choice"].browse(action["res_id"])
        self.assertEqual(choice.transition_ids.mapped("name"), ["Mail A", "Mail B"])
        captions = [b["caption"] for b in choice.transition_buttons_json["buttons"]]
        self.assertEqual(captions, ["Mail A", "Mail B"])

    def test_one_document_transition_opens_it_without_a_plain_e_mail(self):
        service = self._service(self.state_doc)
        action = service.action_riverflow_send_email()
        self.assertEqual(action["context"]["transition_id"], self.trans_doc.id)
        self.assertFalse(service.child_ids, "No Send Email service next to the workflow")

    # ---- the fallback service --------------------------------------------------------

    def test_fallback_service_is_made_only_on_send(self):
        service = self._service(self.state_quiet)
        action = service.action_riverflow_send_email()
        self.assertEqual(action["res_model"], "riverflow.service.email.sender.wizard")
        self.assertEqual(action["context"]["transition_id"], self.env.ref("riverflow.trans_se_3").id)
        self.assertEqual(action["views"][0][1], "form")
        self.assertIn("default_responsible_team_id", action["context"], "The fallback names the team")
        self.assertFalse(service.child_ids, "Opening the screen makes no service")

        wizard = self.env[action["res_model"]].with_context(action["context"]).create({})
        self.assertFalse(wizard.recipient_partner_ids, "The fallback starts with an empty To")
        wizard.write(
            {
                "recipient_partner_ids": [(6, 0, self.client.ids)],
                "subject_updatable": "Document request",
                "body_updatable": "<p>Please send the declaration.</p>",
            }
        )
        wizard.action_save()

        child = service.child_ids
        self.assertEqual(len(child), 1)
        self.assertEqual(child.workflow_id, self.env.ref("riverflow.workflow_service_send_email"))
        self.assertEqual(child.state_id, self.env.ref("riverflow.state_service_se_awaiting_reply"))
        self.assertEqual(child.name, "Document request")
        sent = child.message_ids.filtered(lambda m: m.message_type == "email")
        self.assertEqual(sent.partner_ids, self.client)
        self.assertIn(self.client, child.message_partner_ids, "The recipient follows the new service")

    def test_fallback_service_starts_with_the_template_of_start(self):
        template = self.env["mail.template"].create(
            {
                "name": "Plain Letter",
                "model_id": self.env["ir.model"]._get("riverflow.service").id,
                "subject": "",
                "body_html": "<p>Dear </p>",
            }
        )
        self.env.ref("riverflow.trans_se_1").action_context = f"{{'default_mail_template_id': {template.id}}}"
        service = self._service(self.state_quiet)
        action = service.action_riverflow_send_email()
        wizard = self.env[action["res_model"]].with_context(action["context"]).create({})
        self.assertEqual(wizard.mail_template_id, template, "The screen opens with the template of Start")

        wizard.write(
            {
                "recipient_partner_ids": [(6, 0, self.client.ids)],
                "subject_updatable": "Typed subject",
                "body_updatable": "<p>Dear client</p>",
            }
        )
        wizard.action_save()
        self.assertEqual(service.child_ids.mail_template_id, template)
        self.assertEqual(service.child_ids.name, "Typed subject")

    # ---- the writer is never a recipient ---------------------------------------------

    def test_writer_is_no_default_recipient(self):
        service = self._service(self.state_one)
        service.message_subscribe(partner_ids=(self.writer | self.agent).ids)
        action = service.action_riverflow_send_email()
        wizard = self.env[action["res_model"]].with_context(action["context"]).create({})
        self.assertEqual(wizard.recipient_partner_ids, self.agent)

    def test_send_to_the_writer_alone_is_refused(self):
        mixin = self.env["riverflow.mail.reply.wizard"]
        with self.assertRaises(UserError):
            mixin._riverflow_check_email_recipients(self.writer)
        mixin._riverflow_check_email_recipients(self.writer | self.client)

    # ---- the reply -------------------------------------------------------------------

    def test_incoming_email_opens_the_reply_to_the_sender(self):
        service = self._service(self.state_one)
        colleague = self.env["res.users"].create(
            {"name": "Colleague Staff", "login": "colleague.staff", "email": "colleague@company.example",
             "group_ids": [(4, self.env.ref("base.group_user").id)]}
        )
        message = self._incoming_email(
            service, self.client,
            incoming_email_to="Agency Contact <sara@agency.example>, colleague@company.example",
        )
        action = service.action_riverflow_send_email()
        reply = self.env["riverflow.mail.reply.wizard"].browse(action["res_id"])
        self.assertEqual(reply.parent_message_id, message)
        self.assertEqual(reply.recipient_partner_ids, self.client | self.agent,
                         "The sender and the known To, without the colleague")
        self.assertNotIn(colleague.partner_id, reply.recipient_partner_ids)
        self.assertEqual(reply.subject, "Re: The declaration")

        reply.body = "<p>Thank you.</p>"
        reply.action_send()
        sent = service.message_ids.filtered(lambda m: m.parent_id == message)
        self.assertEqual(sent.message_type, "email")
        self.assertEqual(sent.partner_ids, self.client | self.agent)
        self.assertEqual(service.state_id, self.state_one, "A reply is not a transition")
        self.assertEqual(service.unreviewed_message_count, 0, "The reply marks the e-mail as reviewed")

    # ---- the reply to an e-mail that went out (§ 10) ---------------------------------

    def test_sent_email_without_email_transition_opens_the_reply_to_its_recipients(self):
        """Ka Sin's case (10-Nov-2026): the taxi order went out, the service is Registered,
        and she sends a new pick-up time from the chatter."""
        service = self._service(self.state_quiet)
        operations = self._staff("operations.writer")
        colleague = self._staff("colleague.copy")
        sent = self._sent_email(service, operations.partner_id, self.client | self.agent | colleague.partner_id)
        self.assertEqual(self._thread_values(service)["riverflowSentEmailIds"], [sent.id])

        action = service.action_riverflow_send_email()
        self.assertEqual(action["res_model"], "riverflow.mail.reply.wizard", "No fallback service")
        reply = self.env["riverflow.mail.reply.wizard"].browse(action["res_id"])
        self.assertEqual(reply.parent_message_id, sent)
        self.assertEqual(reply.recipient_partner_ids, self.client | self.agent,
                         "The recipients of the sent e-mail, without the writer and the colleague")
        self.assertEqual(reply.subject, "Re: Taxi order")

        reply.body = "<p>Pick-up at 09:45, not 08:30.</p>"
        reply.action_send()
        follow_up = service.message_ids.filtered(lambda m: m.parent_id == sent)
        self.assertEqual(follow_up.message_type, "email")
        self.assertEqual(follow_up.partner_ids, self.client | self.agent)
        self.assertEqual(service.state_id, self.state_quiet, "A reply is not a transition")
        self.assertFalse(service.child_ids, "The follow-up stays in the thread of the order")

        self.assertEqual(service.action_riverflow_reply(sent.id)["res_model"], "riverflow.mail.reply.wizard",
                         "The Reply All arrow on the sent e-mail opens the reply too")
        self.assertEqual(service.action_riverflow_reply(sent.id)["name"], "Reply All")

    def test_email_transition_comes_before_the_reply_to_a_sent_email(self):
        service = self._service(self.state_one)
        self._sent_email(service, self._staff("operations.writer").partner_id, self.client)
        action = service.action_riverflow_send_email()
        self.assertEqual(action["context"]["transition_id"], self.trans_one.id,
                         "The workflow records a resend (edge case 5)")

    def test_note_or_message_to_a_colleague_keeps_the_fallback_service(self):
        service = self._service(self.state_quiet)
        operations = self._staff("operations.writer")
        colleague = self._staff("colleague.copy")
        service.message_post(body="A note", message_type="comment", subtype_xmlid="mail.mt_note",
                             partner_ids=self.client.ids)
        self._sent_email(service, operations.partner_id, colleague.partner_id)
        self.assertEqual(self._thread_values(service)["riverflowSentEmailIds"], [])
        action = service.action_riverflow_send_email()
        self.assertEqual(action["context"]["transition_id"], self.env.ref("riverflow.trans_se_3").id)

    def test_reply_refuses_a_message_that_is_not_incoming(self):
        service = self._service(self.state_quiet)
        note = service.message_post(body="A note", message_type="comment", subtype_xmlid="mail.mt_note")
        with self.assertRaises(UserError):
            service.action_riverflow_reply(note.id)
        with self.assertRaises(UserError):
            service.action_riverflow_forward(note.id)

    # ---- signature and one-off forward (§ 11) ----------------------------------------

    def test_reply_prefills_signature_and_refuses_unedited_body(self):
        team_partner = self.env.ref("riverflow.team_logistics").partner_id
        team_partner.phone = "+31 181 712 314"
        self.env.user.signature = "<span>--<br/>Kajal Raghoe</span>"
        service = self._service(self.state_quiet)
        service.responsible_team_id = team_partner
        incoming = self._incoming_email(service, self.client)

        action = service.action_riverflow_reply(incoming.id)
        self.assertEqual(action["name"], "Reply All")
        reply = self.env["riverflow.mail.reply.wizard"].browse(action["res_id"])
        self.assertEqual(reply.mode, "reply")
        self.assertIn("Kajal Raghoe", reply.body)
        self.assertIn(team_partner.name, reply.body)
        self.assertIn("+31 181 712 314", reply.body)

        with self.assertRaises(UserError):
            reply.action_send()

        reply.body = f"<p>Confirmed.</p>{reply.body}"
        reply.action_send()
        posted = service.message_ids.filtered(lambda m: m.parent_id == incoming)
        self.assertEqual(len(posted), 1)
        self.assertFalse(posted.email_add_signature, "Signature is already in the body")
        self.assertFalse(posted.is_riverflow_forward)
        self.assertIn("Kajal Raghoe", posted.body)
        self.assertIn("+31 181 712 314", posted.body)

        # Fallback to writer's home team on a model without responsible_team_id (contact).
        self.env.user.home_team_id = self.env.ref("riverflow.team_logistics")
        contact_msg = self._incoming_email(self.client, self.client)
        contact_action = self.client.action_riverflow_reply(contact_msg.id)
        contact_reply = self.env["riverflow.mail.reply.wizard"].browse(contact_action["res_id"])
        self.assertIn(team_partner.name, contact_reply.body)
        self.assertIn("+31 181 712 314", contact_reply.body)

    def test_forward_prefills_full_history_signature_and_non_inline_attachments(self):
        team_partner = self.env.ref("riverflow.team_logistics").partner_id
        team_partner.phone = "+31 181 712 314"
        self.env.user.signature = "<span>--<br/>Kajal Raghoe</span>"
        service = self._service(self.state_quiet)
        service.responsible_team_id = team_partner
        operations = self._staff("ops.forwarder")
        colleague = self._staff("colleague.only")

        att_ticket = self.env["ir.attachment"].create(
            {"name": "ticket.pdf", "raw": b"%PDF-1.4 ticket", "res_model": "riverflow.service", "res_id": service.id}
        )
        m1 = self._sent_email(
            service,
            operations.partner_id,
            self.client,
            subject="Flight option",
            body="<p>Initial offer 1028 EUR</p>",
            attachment_ids=[(6, 0, att_ticket.ids)],
        )
        service.message_post(body="<p>Secret internal note</p>", message_type="comment", subtype_xmlid="mail.mt_note")
        self._sent_email(service, operations.partner_id, colleague.partner_id, body="<p>Internal colleague msg</p>")

        att_inline = self.env["ir.attachment"].create(
            {"name": "logo.png", "raw": b"png", "mimetype": "image/png", "res_model": "riverflow.service", "res_id": service.id}
        )
        att_quote = self.env["ir.attachment"].create(
            {"name": "quote.pdf", "raw": b"%PDF-1.4 quote", "res_model": "riverflow.service", "res_id": service.id}
        )
        m2 = self._incoming_email(
            service,
            self.client,
            subject="Re: Flight option",
            body=(
                f'<p>Any cheaper option?</p><img src="/web/image/{att_inline.id}?access_token=abc"/>'
                '<blockquote data-o-mail-quote-node="1" data-o-mail-quote="1"><p>Initial offer 1028 EUR</p></blockquote>'
            ),
            attachment_ids=[(6, 0, (att_inline | att_quote).ids)],
        )
        m3 = self._sent_email(
            service,
            operations.partner_id,
            self.client,
            subject="Re: Flight option",
            body="<p>866 EUR option</p>",
            parent_id=m2.id,
        )

        action = service.action_riverflow_forward(m3.id)
        self.assertEqual(action["name"], "Forward")
        fwd = self.env["riverflow.mail.reply.wizard"].browse(action["res_id"])
        self.assertEqual(fwd.mode, "forward")
        self.assertFalse(fwd.recipient_partner_ids, "Forward starts with an empty To")
        self.assertEqual(fwd.subject, "Fwd: Re: Flight option")
        self.assertIn("Kajal Raghoe", fwd.body)
        self.assertIn("+31 181 712 314", fwd.body)
        self.assertNotIn("Secret internal note", fwd.body)
        self.assertNotIn("Internal colleague msg", fwd.body)
        # Newest first, and nested quote in m2 stripped so m1 is not repeated twice.
        pos_m3 = fwd.body.index("866 EUR option")
        pos_m2 = fwd.body.index("Any cheaper option?")
        pos_m1 = fwd.body.index("Initial offer 1028 EUR")
        self.assertLess(pos_m3, pos_m2)
        self.assertLess(pos_m2, pos_m1)
        self.assertEqual(fwd.body.count("Initial offer 1028 EUR"), 1)
        # Only real file attachments, never the inline signature image.
        self.assertEqual(fwd.attachment_ids, att_quote | att_ticket)
        self.assertNotIn(att_inline, fwd.attachment_ids)

        # Forwarding an already-Fwd subject does not add a second Fwd: prefix.
        m_fwd_subj = self._sent_email(service, operations.partner_id, self.client, subject="Fwd: Flight option")
        fwd2 = self.env["riverflow.mail.reply.wizard"].browse(service.action_riverflow_forward(m_fwd_subj.id)["res_id"])
        self.assertEqual(fwd2.subject, "Fwd: Flight option")

    def test_forward_is_one_off_skips_followers_keeps_unreviewed_and_send_email_fallback(self):
        admin = self.env.ref("base.user_admin")
        ronald = self.env["res.partner"].create({"name": "Ronald Manila", "email": "ronald@agency.example"})
        service = self._service(self.state_quiet).with_user(admin)
        service.message_subscribe(partner_ids=self.client.ids)
        operations = self._staff("ops.sender")
        self.env["mail.message"].with_user(operations).sudo().create(
            {
                "model": service._name,
                "res_id": service.id,
                "message_type": "email",
                "subtype_id": self.env.ref("mail.mt_comment").id,
                "author_id": operations.partner_id.id,
                "partner_ids": [(6, 0, self.client.ids)],
                "subject": "Taxi order",
                "body": "<p>Please pick him up at 08:30.</p>",
            }
        )
        m2 = self._incoming_email(service, self.client, subject="Re: Taxi order", body="<p>Confirmed.</p>")
        self.assertEqual(service.unreviewed_message_count, 1)

        action = service.action_riverflow_forward(m2.id)
        fwd = self.env["riverflow.mail.reply.wizard"].with_user(admin).browse(action["res_id"])
        # Enforces recipient rules: empty To and writer alone are refused.
        with self.assertRaises(UserError):
            fwd.action_send()
        fwd.recipient_partner_ids = [(6, 0, admin.partner_id.ids)]
        with self.assertRaises(UserError):
            fwd.action_send()

        # Sending to Ronald with no extra text above the forwarded history succeeds.
        fwd.recipient_partner_ids = [(6, 0, ronald.ids)]
        fwd.action_send()

        forwarded = service.message_ids.filtered(lambda m: m.is_riverflow_forward)
        self.assertEqual(len(forwarded), 1)
        self.assertFalse(forwarded.email_add_signature)
        self.assertEqual(forwarded.partner_ids, ronald)
        self.assertEqual(
            forwarded.notification_ids.mapped("res_partner_id"),
            ronald,
            "Existing follower client must not be notified on a one-off Forward",
        )
        self.assertNotIn(ronald, service.message_partner_ids, "Forward recipient must not become a follower")
        self.assertEqual(service.unreviewed_message_count, 1, "Forward does not mark incoming e-mails reviewed")

        # On a service with only sent e-mails, a one-off forward never hijacks Send Email.
        service_sent_only = self._service(self.state_quiet).with_user(admin)
        order_msg = self.env["mail.message"].with_user(operations).sudo().create(
            {
                "model": service_sent_only._name,
                "res_id": service_sent_only.id,
                "message_type": "email",
                "subtype_id": self.env.ref("mail.mt_comment").id,
                "author_id": operations.partner_id.id,
                "partner_ids": [(6, 0, self.client.ids)],
                "subject": "Order 1",
                "body": "<p>Order body</p>",
            }
        )
        fwd_action = service_sent_only.action_riverflow_forward(order_msg.id)
        fwd_wizard = self.env["riverflow.mail.reply.wizard"].with_user(admin).browse(fwd_action["res_id"])
        fwd_wizard.recipient_partner_ids = [(6, 0, ronald.ids)]
        fwd_wizard.action_send()

        send_email_action = service_sent_only.action_riverflow_send_email()
        reply = self.env["riverflow.mail.reply.wizard"].with_user(admin).browse(send_email_action["res_id"])
        self.assertEqual(reply.parent_message_id, order_msg, "Send Email skips the one-off forward")
        self.assertEqual(reply.recipient_partner_ids, self.client)

    # ---- forward side-conversation replies (BC 10586847023) --------------------------

    def _raw_reply_email(self, sender, in_reply_to, subject, body, cc=None, message_id=None, references=None):
        """Build a minimal RFC2822 e-mail reply to feed into mail.thread.message_process."""
        lines = [
            f"From: {sender.email_formatted}",
            "To: catchall@company.example",
        ]
        if cc:
            lines.append(f"Cc: {cc}")
        lines.extend(
            [
                f"Subject: {subject}",
                f"Message-ID: {message_id or f'<reply-{id(body)}@external.example>'}",
                f"In-Reply-To: {in_reply_to}",
                f"References: {references or in_reply_to}",
                "Content-Type: text/plain; charset=utf-8",
                "",
                body,
            ]
        )
        return "\r\n".join(lines)

    def test_forward_reply_propagates_flag_skips_external_followers_and_replies_only_to_sender(self):
        admin = self.env.ref("base.user_admin")
        ronald = self.env["res.partner"].create({"name": "Ronald Manila", "email": "ronald@agency.example"})
        staff_follower = self._staff("ops.follower")
        team_channel = self.env["discuss.channel"].create({"name": "Ops Forward Test Channel"})
        team = self.env["riverflow.team"].create(
            {"name": "Ops Forward Team", "discuss_channel_id": team_channel.id}
        )
        service = self._service(self.state_quiet).with_user(admin)
        service.responsible_team_id = team.partner_id
        service.message_subscribe(partner_ids=(self.client | self.agent | staff_follower.partner_id).ids)

        operations = self._staff("ops.main")
        m1 = service.with_context(mail_notify_force_send=False).message_post(
            message_type="email",
            subtype_xmlid="mail.mt_comment",
            author_id=operations.partner_id.id,
            subject="Taxi order",
            body="<p>Pick-up at 08:30.</p>",
            partner_ids=self.client.ids,
        )

        # Forward m1 one-off to Ronald.
        fwd_action = service.action_riverflow_forward(m1.id)
        fwd = self.env["riverflow.mail.reply.wizard"].with_user(admin).with_context(
            mail_notify_force_send=False
        ).browse(fwd_action["res_id"])
        fwd.recipient_partner_ids = [(6, 0, ronald.ids)]
        fwd.action_send()
        forwarded = service.message_ids.filtered(lambda m: m.is_riverflow_forward)
        self.assertEqual(len(forwarded), 1)
        fwd_mail = self.env["mail.mail"].search([("mail_message_id", "=", forwarded.id)])
        self.assertEqual(fwd_mail.references, forwarded.message_id, "Forward starts its own References chain")
        self.assertNotIn(m1.message_id, fwd_mail.references or "")

        # Ronald replies by e-mail (also CC'ing agent) via the real mail gateway.
        channel_count_before = len(team_channel.message_ids)
        raw_reply = self._raw_reply_email(
            ronald,
            in_reply_to=forwarded.message_id,
            subject="Re: Fwd: Taxi order",
            body="Thanks, what is his cabin number?",
            cc=self.agent.email_formatted,
            message_id="<ronald-reply-1@agency.example>",
        )
        routed_id = (
            self.env["mail.thread"]
            .with_context(mail_notify_force_send=False)
            .message_process(None, raw_reply)
        )
        self.assertEqual(routed_id, service.id)

        r1 = service.message_ids.filtered(lambda m: m.message_id == "<ronald-reply-1@agency.example>")
        self.assertEqual(len(r1), 1)
        self.assertEqual(r1.parent_id, forwarded)
        self.assertTrue(r1.is_riverflow_forward, "Incoming reply to a forward inherits is_riverflow_forward")
        self.assertIn(r1.id, self._thread_values(service)["riverflowIncomingEmailIds"])
        self.assertEqual(service.unreviewed_message_count, 1)
        self.assertNotIn(ronald, service.message_partner_ids)
        # External followers must not be notified; internal staff follower and team channel must be.
        notified_partners = r1.notification_ids.mapped("res_partner_id")
        self.assertNotIn(self.client, notified_partners, "External follower must not receive forward reply")
        self.assertNotIn(self.agent, notified_partners)
        self.assertIn(staff_follower.partner_id, notified_partners, "Internal follower receives forward reply")
        self.assertEqual(
            len(team_channel.message_ids),
            channel_count_before + 1,
            "Responsible team channel receives forward reply",
        )

        # Top-bar Send Email skips the incoming forward reply and stays on the main thread.
        send_email_action = service.action_riverflow_send_email()
        main_reply = self.env["riverflow.mail.reply.wizard"].with_user(admin).browse(send_email_action["res_id"])
        self.assertEqual(main_reply.parent_message_id, m1, "Send Email skips incoming forward replies")
        self.assertEqual(main_reply.recipient_partner_ids, self.client)

        # Even on a state with an e-mail transition, an incoming forward reply does not hijack Send Email.
        service_with_transition = self._service(self.state_one).with_user(admin)
        m_trans = self._sent_email(service_with_transition, operations.partner_id, self.client, subject="Permit")
        fwd_t = self.env["riverflow.mail.reply.wizard"].with_user(admin).browse(
            service_with_transition.action_riverflow_forward(m_trans.id)["res_id"]
        )
        fwd_t.recipient_partner_ids = [(6, 0, ronald.ids)]
        fwd_t.action_send()
        fwd_t_msg = service_with_transition.message_ids.filtered(lambda m: m.is_riverflow_forward)
        self.env["mail.thread"].message_process(
            None,
            self._raw_reply_email(
                ronald,
                in_reply_to=fwd_t_msg.message_id,
                subject="Re: Fwd: Permit",
                body="Checking status",
                message_id="<ronald-trans-reply@agency.example>",
            ),
        )
        trans_action = service_with_transition.action_riverflow_send_email()
        self.assertEqual(
            trans_action["context"]["transition_id"],
            self.trans_one.id,
            "Send Email keeps the state's e-mail transition when only a forward reply came in",
        )

        # Inline Reply All on Ronald's reply addresses ONLY Ronald, skips followers, and marks reviewed.
        reply_action = service.action_riverflow_reply(r1.id)
        reply = self.env["riverflow.mail.reply.wizard"].with_user(admin).with_context(
            mail_notify_force_send=False
        ).browse(reply_action["res_id"])
        self.assertEqual(
            reply.recipient_partner_ids,
            ronald,
            "Reply on a forward reply fills To with only that sender, ignoring Cc/other partners",
        )
        reply.body = f"<p>Cabin 4, arriving at 08:30.</p>{reply.body}"
        reply.action_send()

        r2 = service.message_ids.filtered(lambda m: m.parent_id == r1)
        self.assertEqual(len(r2), 1)
        self.assertTrue(r2.is_riverflow_forward)
        self.assertEqual(r2.partner_ids, ronald)
        self.assertEqual(
            r2.notification_ids.mapped("res_partner_id"),
            ronald,
            "Reply on a forward reply must notify only that sender, never existing followers",
        )
        self.assertNotIn(ronald, service.message_partner_ids, "Sender must not become a follower")
        self.assertEqual(service.unreviewed_message_count, 0, "Reply still marks the incoming reply reviewed")
        r2_mail = self.env["mail.mail"].search([("mail_message_id", "=", r2.id)])
        self.assertIn(forwarded.message_id, r2_mail.references)
        self.assertIn(r1.message_id, r2_mail.references)
        self.assertIn(r2.message_id, r2_mail.references)
        self.assertNotIn(m1.message_id, r2_mail.references)

        # Ronald replies a second time to staff's reply: stays in the forward side-conversation.
        # Move review time 1 second earlier because PostgreSQL create_date stays fixed within
        # a single test transaction.
        service.last_external_message_review_time = r1.create_date - timedelta(seconds=1)
        raw_reply_2 = self._raw_reply_email(
            ronald,
            in_reply_to=r2.message_id,
            subject="Re: Fwd: Taxi order",
            body="Noted, thanks!",
            message_id="<ronald-reply-2@agency.example>",
        )
        self.env["mail.thread"].with_context(mail_notify_force_send=False).message_process(None, raw_reply_2)
        r3 = service.message_ids.filtered(lambda m: m.message_id == "<ronald-reply-2@agency.example>")
        self.assertEqual(r3.parent_id, r2)
        self.assertTrue(r3.is_riverflow_forward)
        self.assertNotIn(self.client, r3.notification_ids.mapped("res_partner_id"))
        self.assertEqual(service.unreviewed_message_count, 2)

    def test_forward_side_conversation_excluded_from_later_main_forward_and_main_posts(self):
        admin = self.env.ref("base.user_admin")
        ronald = self.env["res.partner"].create({"name": "Ronald Manila", "email": "ronald@agency.example"})
        service = self._service(self.state_quiet).with_user(admin)
        service.message_subscribe(partner_ids=self.client.ids)
        operations = self._staff("ops.thread")

        att_main = self.env["ir.attachment"].create(
            {"name": "main.pdf", "raw": b"%PDF-1.4 main", "res_model": service._name, "res_id": service.id}
        )
        m1 = service.with_context(mail_notify_force_send=False).message_post(
            message_type="email",
            subtype_xmlid="mail.mt_comment",
            author_id=operations.partner_id.id,
            subject="Flight order",
            body="<p>Main order 1028 EUR</p>",
            partner_ids=self.client.ids,
            attachment_ids=att_main.ids,
        )

        # Forward m1 to Ronald with a side-conversation attachment, Ronald replies, staff replies back.
        att_fwd_extra = self.env["ir.attachment"].create(
            {"name": "manila-note.pdf", "raw": b"%PDF-1.4 manila", "res_model": service._name, "res_id": service.id}
        )
        fwd = self.env["riverflow.mail.reply.wizard"].with_user(admin).browse(
            service.action_riverflow_forward(m1.id)["res_id"]
        )
        fwd.recipient_partner_ids = [(6, 0, ronald.ids)]
        fwd.attachment_ids = [(4, att_fwd_extra.id)]
        fwd.body = f"<p>FYI Ronald side note</p>{fwd.body}"
        fwd.action_send()
        f1 = service.message_ids.filtered(lambda m: m.is_riverflow_forward)

        att_r1 = self.env["ir.attachment"].create(
            {"name": "ronald-scan.pdf", "raw": b"%PDF-1.4 ronald", "res_model": service._name, "res_id": service.id}
        )
        r1 = service.with_user(self.env.ref("base.user_root")).message_post(
            message_type="email",
            subtype_xmlid="mail.mt_comment",
            author_id=ronald.id,
            parent_id=f1.id,
            subject="Re: Fwd: Flight order",
            body="<p>Ronald private question</p>",
            attachment_ids=att_r1.ids,
        ).with_user(admin)
        self.assertTrue(r1.is_riverflow_forward)

        reply = self.env["riverflow.mail.reply.wizard"].with_user(admin).browse(
            service.action_riverflow_reply(r1.id)["res_id"]
        )
        reply.body = f"<p>Private answer to Ronald</p>{reply.body}"
        reply.action_send()
        r2 = service.message_ids.filtered(lambda m: m.parent_id == r1)
        self.assertTrue(r2.is_riverflow_forward)

        # A subsequent main-thread post (no explicit parent_id, like a transition e-mail) and
        # a Log note must attach to the main thread, NOT to r2, and must keep clean References.
        m2 = service.with_context(mail_notify_force_send=False).message_post(
            message_type="email",
            subtype_xmlid="mail.mt_comment",
            author_id=operations.partner_id.id,
            subject="Flight order",
            body="<p>Main follow-up to client</p>",
            partner_ids=self.client.ids,
        )
        self.assertEqual(m2.parent_id, m1, "Main-thread post must not parent onto a forward reply")
        self.assertFalse(m2.is_riverflow_forward)
        m2_mail = self.env["mail.mail"].search([("mail_message_id", "=", m2.id)])
        self.assertIn(m1.message_id, m2_mail.references)
        self.assertNotIn(f1.message_id, m2_mail.references)
        self.assertNotIn(r1.message_id, m2_mail.references)
        self.assertNotIn(r2.message_id, m2_mail.references)

        note = service.message_post(body="<p>Internal note</p>", message_type="comment", subtype_xmlid="mail.mt_note")
        self.assertEqual(note.parent_id, m2)
        self.assertFalse(note.is_riverflow_forward)

        # A later Forward of the main thread (m2) leaves out the entire forward side-conversation.
        later_fwd = self.env["riverflow.mail.reply.wizard"].with_user(admin).browse(
            service.action_riverflow_forward(m2.id)["res_id"]
        )
        self.assertIn("Main order 1028 EUR", later_fwd.body)
        self.assertIn("Main follow-up to client", later_fwd.body)
        self.assertNotIn("FYI Ronald side note", later_fwd.body)
        self.assertNotIn("Ronald private question", later_fwd.body)
        self.assertNotIn("Private answer to Ronald", later_fwd.body)
        self.assertEqual(later_fwd.attachment_ids, att_main)
        self.assertNotIn(att_fwd_extra, later_fwd.attachment_ids)
        self.assertNotIn(att_r1, later_fwd.attachment_ids)

    def test_reply_on_sent_forward_and_independent_forwards_stay_isolated(self):
        admin = self.env.ref("base.user_admin")
        ronald = self.env["res.partner"].create({"name": "Ronald Manila", "email": "ronald@agency.example"})
        skipper = self.env["res.partner"].create({"name": "Skipper Alt", "email": "skipper.alt@ship.example"})
        service = self._service(self.state_quiet).with_user(admin)
        service.message_subscribe(partner_ids=self.client.ids)
        operations = self._staff("ops.fwd")

        m1 = service.with_context(mail_notify_force_send=False).message_post(
            message_type="email",
            subtype_xmlid="mail.mt_comment",
            author_id=operations.partner_id.id,
            subject="Schedule",
            body="<p>Boarding at 10:00.</p>",
            partner_ids=self.client.ids,
        )

        # Forward 1 to Ronald.
        fwd1 = self.env["riverflow.mail.reply.wizard"].with_user(admin).with_context(
            mail_notify_force_send=False
        ).browse(service.action_riverflow_forward(m1.id)["res_id"])
        fwd1.recipient_partner_ids = [(6, 0, ronald.ids)]
        fwd1.action_send()
        f1 = service.message_ids.filtered(lambda m: m.is_riverflow_forward)

        # Forward 2 to Skipper: must not link under Forward 1.
        fwd2 = self.env["riverflow.mail.reply.wizard"].with_user(admin).with_context(
            mail_notify_force_send=False
        ).browse(service.action_riverflow_forward(m1.id)["res_id"])
        fwd2.recipient_partner_ids = [(6, 0, skipper.ids)]
        fwd2.action_send()
        f2 = service.message_ids.filtered(lambda m: m.is_riverflow_forward and m != f1)
        self.assertEqual(f2.parent_id, m1)
        f2_mail = self.env["mail.mail"].search([("mail_message_id", "=", f2.id)])
        self.assertEqual(f2_mail.references, f2.message_id)
        self.assertNotIn(f1.message_id, f2_mail.references)

        # Clicking Reply All directly on staff's sent forward f1 still addresses Ronald one-off.
        reply_f1 = self.env["riverflow.mail.reply.wizard"].with_user(admin).browse(
            service.action_riverflow_reply(f1.id)["res_id"]
        )
        self.assertEqual(reply_f1.recipient_partner_ids, ronald)
        reply_f1.body = f"<p>Also adding the pier number.</p>{reply_f1.body}"
        reply_f1.action_send()
        follow = service.message_ids.filtered(lambda m: m.parent_id == f1)
        self.assertTrue(follow.is_riverflow_forward)
        self.assertEqual(follow.notification_ids.mapped("res_partner_id"), ronald)
        self.assertNotIn(ronald, service.message_partner_ids)

    def test_forward_reply_from_unknown_sender_and_colleague_mailbox(self):
        admin = self.env.ref("base.user_admin")
        ronald = self.env["res.partner"].create({"name": "Ronald Manila", "email": "ronald@agency.example"})
        colleague = self._staff("ops.mailbox")
        service = self._service(self.state_quiet).with_user(admin)
        service.message_subscribe(partner_ids=(self.client | colleague.partner_id).ids)

        m1 = service.with_context(mail_notify_force_send=False).message_post(
            message_type="email",
            subtype_xmlid="mail.mt_comment",
            author_id=colleague.partner_id.id,
            subject="Crew change",
            body="<p>Main thread</p>",
            partner_ids=self.client.ids,
        )
        fwd = self.env["riverflow.mail.reply.wizard"].with_user(admin).browse(
            service.action_riverflow_forward(m1.id)["res_id"]
        )
        fwd.recipient_partner_ids = [(6, 0, ronald.ids)]
        fwd.action_send()
        f1 = service.message_ids.filtered(lambda m: m.is_riverflow_forward)

        # Reply from an unknown address (no res.partner match): still tagged forward, never
        # notifies external follower, and Reply All leaves To empty instead of leaking Cc.
        raw_unknown = "\r\n".join(
            [
                "From: Mystery Skipper <mystery.skipper@external.example>",
                "To: catchall@company.example",
                f"Cc: {self.agent.email_formatted}",
                "Subject: Re: Fwd: Crew change",
                "Message-ID: <unknown-fwd-reply@external.example>",
                f"In-Reply-To: {f1.message_id}",
                f"References: {f1.message_id}",
                "Content-Type: text/plain; charset=utf-8",
                "",
                "Received on my private address.",
            ]
        )
        self.env["mail.thread"].with_context(mail_notify_force_send=False).message_process(None, raw_unknown)
        r_unknown = service.message_ids.filtered(lambda m: m.message_id == "<unknown-fwd-reply@external.example>")
        self.assertTrue(r_unknown.is_riverflow_forward)
        self.assertFalse(r_unknown.author_id)
        self.assertNotIn(self.client, r_unknown.notification_ids.mapped("res_partner_id"))
        self.assertIn(colleague.partner_id, r_unknown.notification_ids.mapped("res_partner_id"))
        reply_unknown = self.env["riverflow.mail.reply.wizard"].with_user(admin).browse(
            service.action_riverflow_reply(r_unknown.id)["res_id"]
        )
        self.assertFalse(reply_unknown.recipient_partner_ids)

        # Ronald replies, then a colleague replies to Ronald from their own mailbox: Ronald is
        # explicitly notified (parent author) while existing external follower client is not.
        self.env["mail.thread"].with_context(mail_notify_force_send=False).message_process(
            None,
            self._raw_reply_email(
                ronald,
                in_reply_to=f1.message_id,
                subject="Re: Fwd: Crew change",
                body="Checking details.",
                message_id="<ronald-colleague-test@agency.example>",
            ),
        )
        r_ronald = service.message_ids.filtered(lambda m: m.message_id == "<ronald-colleague-test@agency.example>")
        self.env["mail.thread"].with_context(mail_notify_force_send=False).message_process(
            None,
            self._raw_reply_email(
                colleague.partner_id,
                in_reply_to=r_ronald.message_id,
                subject="Re: Fwd: Crew change",
                body="All confirmed, Ronald.",
                message_id="<colleague-mailbox-reply@company.example>",
            ),
        )
        r_colleague = service.message_ids.filtered(
            lambda m: m.message_id == "<colleague-mailbox-reply@company.example>"
        )
        self.assertTrue(r_colleague.is_riverflow_forward)
        notified = r_colleague.notification_ids.mapped("res_partner_id")
        self.assertIn(ronald, notified, "Parent external author receives colleague mailbox reply")
        self.assertNotIn(self.client, notified, "Existing external follower must not receive it")

    # ---- contacts --------------------------------------------------------------------

    def test_contact_service_goes_on_the_top_level_contact(self):
        company = self.env["res.partner"].create({"name": "Client Company BV", "is_company": True})
        person = self.env["res.partner"].create({"name": "Client Person", "parent_id": company.id, "email": "person@client.example"})
        action = person.action_riverflow_send_email()
        self.assertEqual(action["context"]["default_res_model"], "res.partner")
        self.assertEqual(action["context"]["default_res_id"], company.id)

        wizard = self.env[action["res_model"]].with_context(action["context"]).create({})
        wizard.write(
            {
                "recipient_partner_ids": [(6, 0, person.ids)],
                "subject_updatable": "Yearly confirmation",
                "body_updatable": "<p>Please sign and return.</p>",
            }
        )
        wizard.action_save()
        self.assertEqual(company.service_ids.mapped("name"), ["Yearly confirmation"])
        self.assertFalse(person.service_ids)


@tagged("post_install", "-at_install", "riverflow", "test_chatter_send_email")
class TestFollowUpSubject(TransactionCase):
    """A follow-up keeps its subject when the user switches the template (decision 20); a
    first e-mail takes the subject of the template, as before."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        service_model = cls.env["ir.model"]._get("riverflow.service")
        cls.workflow = cls.env["riverflow.workflow"].create({"model_id": service_model.id, "name": "Follow-up WF"})
        cls.state_open = cls.env["riverflow.state"].create(
            {"workflow_id": cls.workflow.id, "name": "Ordered", "sequence": 10}
        )
        cls.template_order = cls.env["mail.template"].create(
            {"name": "Order", "model_id": service_model.id, "subject": "Order for the ship",
             "body_html": "<p>Order body</p>"}
        )
        cls.template_blank = cls.env["mail.template"].create(
            {"name": "Blank", "model_id": service_model.id, "subject": "", "body_html": "<p>Dear</p>"}
        )
        cls.transition = cls.env["riverflow.transition"].create(
            {"name": "Re-order", "from_state_id": cls.state_open.id, "to_state_id": cls.state_open.id,
             "action_id": cls.env.ref("riverflow.transition_action_email_sender").id,
             "mail_template_id": cls.template_order.id}
        )

    def _form(self, service):
        from odoo.tests import Form

        action = service.with_context(transition_id=self.transition.id).action_button_click()
        return Form(self.env[action["res_model"]].with_context(action["context"]))

    def _service(self):
        return self.env["riverflow.service"].create(
            {"name": "Taxi order", "workflow_id": self.workflow.id, "state_id": self.state_open.id}
        )

    def test_follow_up_keeps_the_subject_on_a_template_switch(self):
        service = self._service()
        service.message_post(body="First order", subject="Order for the ship", message_type="comment",
                             subtype_xmlid="mail.mt_comment")
        form = self._form(service)
        self.assertEqual(form.subject_updatable, "Order for the ship")
        form.mail_template_id = self.template_blank
        self.assertEqual(form.subject_updatable, "Order for the ship")
        self.assertIn("Dear", form.body_updatable)

    def test_first_email_takes_the_subject_of_the_new_template(self):
        service = self._service()
        form = self._form(service)
        self.assertEqual(form.subject_updatable, "Order for the ship")
        other = self.template_order.copy({"name": "Other", "subject": "Another subject"})
        form.mail_template_id = other
        self.assertEqual(form.subject_updatable, "Another subject")

    # ---- a change of the team renders again, and keeps the user's own text -----------

    def _team_form(self):
        template = self.template_order.copy(
            {"name": "Team", "body_html": '<p>Dear</p><p>Team <t t-out="object.responsible_team_id.name"/></p>'}
        )
        self.transition.mail_template_id = template
        form = self._form(self._service())
        form.responsible_team_id = self.env.ref("riverflow.team_logistics").partner_id
        return form

    def test_team_change_renders_an_untouched_text_again(self):
        form = self._team_form()
        self.assertIn(self.env.ref("riverflow.team_logistics").partner_id.name, form.body_updatable)
        form.responsible_team_id = self.env.ref("riverflow.team_hr").partner_id
        self.assertIn(self.env.ref("riverflow.team_hr").partner_id.name, form.body_updatable)
        self.assertEqual(form.subject_updatable, "Order for the ship")

    def test_team_change_keeps_the_typed_subject_and_text(self):
        form = self._team_form()
        form.subject_updatable = "My own subject"
        form.body_updatable = "<p>My own text</p>"
        form.responsible_team_id = self.env.ref("riverflow.team_hr").partner_id
        self.assertEqual(form.subject_updatable, "My own subject")
        self.assertIn("My own text", form.body_updatable)
        form.mail_template_id = self.template_blank
        self.assertIn("Dear", form.body_updatable, "A template switch still replaces the text")
