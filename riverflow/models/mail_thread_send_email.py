import datetime

from odoo import _, fields, models
from odoo.exceptions import UserError

# The modes of the chatter's e-mail button (plan riverflow/plans/chatter-send-message.md).
# False: Odoo's own Send message stays (an invoice, decision 10).
EMAIL_MODE_SEND_EMAIL = "send_email"  # Send Email replaces Send message (§ 5)
EMAIL_MODE_NOTE_ONLY = "note_only"  # no e-mail button, only Log note (a document record, decision 9)


class MailMessage(models.Model):
    _inherit = "mail.message"

    is_riverflow_forward = fields.Boolean(
        string="Forwarded One-Off",
        default=False,
        help="Set on a one-off Forward sent from the chatter and propagated to every "
        "reply in that forward side-conversation, so it stays separate from the main "
        "thread, out of Send Email, and out of a later Forward of the main thread.",
    )
    riverflow_importance = fields.Integer(
        string="Riverflow Importance",
        default=0,
        help="Higher values sort first in Top 3 Internal Notes; 0 sorts by time.",
    )

    def _to_store_defaults(self, target):
        return super()._to_store_defaults(target) + ["riverflow_importance"]


class MailThread(models.AbstractModel):
    """Send Email in the chatter: one structure for every e-mail that staff send.

    A record without an incoming e-mail sends its first e-mail through an e-mail transition
    of its current state, else through a Send Email service on the record (§ 5 A). A record
    with an incoming e-mail answers it with the reply wizard (§ 5 B). A record whose e-mail
    went out and whose state has no e-mail transition replies to that e-mail, as Reply All
    on a sent e-mail does (§ 10). Each conversation thus is a record with its own subject
    (decision 13).
    """

    _inherit = "mail.thread"

    def _get_message_create_valid_field_names(self):
        return super()._get_message_create_valid_field_names() | {"is_riverflow_forward", "riverflow_importance"}

    def _message_compute_parent_id(self, parent_id):
        """Keep flat-thread fallback posts (transitions, log notes, new forwards) off a
        forward side-conversation, while preserving explicit parent_id links."""
        computed_id = super()._message_compute_parent_id(parent_id)
        if parent_id or not computed_id or not self._mail_flat_thread:
            return computed_id
        MailMessage_sudo = self.env["mail.message"].sudo()
        if not MailMessage_sudo.browse(computed_id).is_riverflow_forward:
            return computed_id
        non_forward = MailMessage_sudo.search(
            [
                ("res_id", "=", self.id),
                ("model", "=", self._name),
                ("message_type", "!=", "user_notification"),
                ("is_riverflow_forward", "=", False),
            ],
            order="date desc, id desc",
            limit=200,
        ).sorted(
            lambda msg: (
                msg.message_type in ("comment", "email"),
                msg.date or msg.create_date or datetime.datetime.min,
                msg.id,
            ),
            reverse=True,
        )
        return non_forward[:1].id

    def _message_create(self, values_list):
        """Propagate is_riverflow_forward onto replies whose parent_id belongs to a forward
        side-conversation (BC 10586847023)."""
        parent_ids = {
            vals["parent_id"]
            for vals in values_list
            if vals.get("parent_id")
            and "is_riverflow_forward" not in vals
            and vals.get("message_type") in ("email", "comment", "email_outgoing")
        }
        if parent_ids:
            forward_parent_ids = set(
                self.env["mail.message"].sudo().browse(parent_ids).filtered("is_riverflow_forward").ids
            )
            if forward_parent_ids:
                Subtype = self.env["mail.message.subtype"].sudo()
                updated_values_list = []
                for vals in values_list:
                    if (
                        vals.get("parent_id") in forward_parent_ids
                        and "is_riverflow_forward" not in vals
                        and vals.get("message_type") in ("email", "comment", "email_outgoing")
                        and not vals.get("is_internal")
                        and not (vals.get("subtype_id") and Subtype.browse(vals["subtype_id"]).internal)
                    ):
                        vals = dict(vals, is_riverflow_forward=True)
                    updated_values_list.append(vals)
                values_list = updated_values_list
        return super()._message_create(values_list)

    def _notify_get_recipients(self, message, msg_vals=False, **kwargs):
        """Incoming replies in a forward side-conversation must not leak to existing
        external followers: keep internal staff followers and any explicit recipients."""
        recipients_data = super()._notify_get_recipients(message, msg_vals=msg_vals, **kwargs)
        if not recipients_data or kwargs.get("notify_skip_followers"):
            return recipients_data
        is_forward = bool(
            (msg_vals or {}).get("is_riverflow_forward") or (message and message.sudo().is_riverflow_forward)
        )
        if not is_forward:
            return recipients_data
        explicit_pids = set(
            msg_vals["partner_ids"]
            if msg_vals and "partner_ids" in msg_vals
            else (message.sudo().partner_ids.ids if message else ())
        )
        return [
            r
            for r in recipients_data
            if not (r.get("share") and r.get("is_follower") and r.get("id") not in explicit_pids)
        ]

    def _notify_by_email_get_base_mail_values(self, message, recipients_data, additional_values=None):
        """Keep the References header of a forward side-conversation separate from the main
        thread (and vice versa), so mail clients thread each conversation cleanly and an
        incoming reply without In-Reply-To still lands on the right side."""
        base_mail_values = super()._notify_by_email_get_base_mail_values(
            message, recipients_data, additional_values=additional_values
        )
        if additional_values and "references" in additional_values:
            return base_mail_values
        message_sudo = message.sudo()
        if not (message_sudo.model and message_sudo.res_id):
            return base_mail_values
        if message_sudo.is_riverflow_forward:
            chain = []
            ancestor = message_sudo.parent_id
            seen = {message_sudo.id}
            while ancestor and ancestor.is_riverflow_forward and ancestor.id not in seen and len(chain) < 3:
                seen.add(ancestor.id)
                if ancestor.message_id:
                    chain.append(ancestor)
                ancestor = ancestor.parent_id
            chain.reverse()
            ref_messages = chain + ([message_sudo] if message_sudo.message_id else [])
            base_mail_values["references"] = " ".join(m.message_id for m in ref_messages)
        else:
            ref_ids = [r.strip() for r in (base_mail_values.get("references") or "").split() if r.strip()]
            if len(ref_ids) > 1:
                MailMessage_sudo = self.env["mail.message"].sudo()
                if MailMessage_sudo.search_count(
                    [("message_id", "in", ref_ids), ("is_riverflow_forward", "=", True)], limit=1
                ):
                    ancestors = MailMessage_sudo.search(
                        [
                            ("model", "=", message_sudo.model),
                            ("res_id", "=", message_sudo.res_id),
                            ("id", "!=", message_sudo.id),
                            ("subtype_id", "!=", False),
                            ("message_id", "!=", False),
                            ("is_riverflow_forward", "=", False),
                        ],
                        limit=32,
                        order="id DESC",
                    )
                    outgoing_types = ("comment", "auto_comment", "email", "email_outgoing")
                    history_ancestors = ancestors.sorted(
                        lambda m: (
                            not m.is_internal and not m.subtype_id.internal,
                            m.message_type in outgoing_types,
                            m.message_type not in ("user_notification", "out_of_office"),
                        ),
                        reverse=True,
                    )
                    ancestors = history_ancestors[:3].sorted("id")
                    ref_messages = list(ancestors) + ([message_sudo] if message_sudo.message_id else [])
                    base_mail_values["references"] = " ".join(m.message_id for m in ref_messages)
        return base_mail_values

    def _riverflow_chatter_email_mode(self):
        """Which e-mail button the chatter of this record shows; see the EMAIL_MODE_* values."""
        return False

    def _thread_to_store(self, store, fields, *, request_list=None):
        super()._thread_to_store(store, fields, request_list=request_list)
        if request_list and "riverflowEmailMode" in request_list:
            for thread in self:
                mode = thread._riverflow_chatter_email_mode()
                values = {"riverflowEmailMode": mode, "riverflowIncomingEmailIds": [], "riverflowSentEmailIds": []}
                if mode == EMAIL_MODE_SEND_EMAIL and thread.id:
                    incoming = thread._riverflow_incoming_emails()
                    values["riverflowIncomingEmailIds"] = incoming.ids
                    values["riverflowSentEmailIds"] = thread._riverflow_sent_emails(incoming=incoming).ids
                store.add(thread, values, as_thread=True)

    # ------------------------------------------------------------
    # Send Email
    # ------------------------------------------------------------

    def action_riverflow_send_email(self):
        """The chatter's Send Email button."""
        self.ensure_one()
        if self._riverflow_chatter_email_mode() != EMAIL_MODE_SEND_EMAIL:
            raise UserError(_("This record sends no e-mail from its chatter."))

        incoming = self._riverflow_incoming_emails().filtered(lambda m: not m.is_riverflow_forward)
        if incoming:
            return self._riverflow_reply_action(incoming[-1])

        transitions = self._riverflow_email_transitions()
        if len(transitions) == 1:
            return self._riverflow_open_email_transition(transitions)
        if transitions:
            return self._riverflow_email_choice_action(transitions)

        sent = self._riverflow_sent_emails().filtered(lambda m: not m.is_riverflow_forward)
        if sent:
            return self._riverflow_reply_action(sent[-1])
        return self._riverflow_email_service_action()

    def action_riverflow_reply(self, message_id):
        """The Reply All action on an incoming e-mail, or on an e-mail that went out, in the
        chatter."""
        self.ensure_one()
        repliable = self._riverflow_incoming_emails() | self._riverflow_sent_emails()
        message = repliable.filtered(lambda m: m.id == message_id)
        if not message:
            raise UserError(_("This message is not an e-mail of this record."))
        return self._riverflow_reply_action(message)

    def action_riverflow_forward(self, message_id):
        """The Forward action on an incoming e-mail, or on an e-mail that went out, in the
        chatter."""
        self.ensure_one()
        forwardable = self._riverflow_incoming_emails() | self._riverflow_sent_emails()
        message = forwardable.filtered(lambda m: m.id == message_id)
        if not message:
            raise UserError(_("This message is not an e-mail of this record."))
        return self._riverflow_forward_action(message)

    def _riverflow_incoming_emails(self):
        """The e-mails from outside senders on this record, oldest first.

        The mail gateway posts an incoming e-mail as the system user, the same rule as
        riverflow.mail.thread.review.mixin. A reply that a colleague writes from their own
        mailbox comes in the same way; it is not an outside sender's e-mail, so it is left out.
        """
        self.ensure_one()
        system_user = self.env.ref("base.user_root")
        return (
            self.message_ids.filtered(
                lambda m: m.message_type == "email"
                and m.create_uid == system_user
                and not m.author_id.user_ids.filtered(lambda user: not user.share)
            )
            .sorted(lambda m: (m.date, m.id))
        )

    def _riverflow_sent_emails(self, incoming=None):
        """The e-mails that went out from this record to an outside contact, oldest first.

        A message of the Discussions subtype whose recipients hold a contact that is not
        staff: an e-mail of a transition or of the reply wizard, an old Send message, or a
        reply that a colleague wrote from their own mailbox. A Log note and a message only to
        colleagues are left out, so the reply to it would have an empty "To".
        """
        self.ensure_one()
        discussions = self.env.ref("mail.mt_comment")
        Recipients = self.env["riverflow.mail.send.mixin"]
        if incoming is None:
            incoming = self._riverflow_incoming_emails()
        return (
            (self.message_ids - incoming)
            .filtered(
                lambda m: m.message_type in ("email", "comment")
                and m.subtype_id == discussions
                and Recipients._riverflow_outside_contacts(m.partner_ids)
            )
            .sorted(lambda m: (m.date, m.id))
        )

    def _riverflow_has_email_conversation(self):
        """Whether an e-mail went out from this record or came in on it: a message of the
        Discussions subtype, written as an e-mail or with Send message."""
        self.ensure_one()
        discussions = self.env.ref("mail.mt_comment")
        return bool(
            self.message_ids.filtered(
                lambda m: m.message_type in ("email", "comment")
                and m.subtype_id == discussions
                and not m.is_riverflow_forward
            )
        )

    def _riverflow_email_transitions(self):
        """The transitions offered from the current state whose action sends an e-mail.

        They are the buttons that the form shows, so the chatter offers what the header
        offers: the same bot rules and the same per-record hiding apply."""
        self.ensure_one()
        Transition = self.env["riverflow.transition"]
        if "transition_buttons_json" not in self._fields:
            return Transition
        buttons = (self.transition_buttons_json or {}).get("buttons", [])
        transition_ids = [
            button["context"]["transition_id"]
            for button in buttons
            if (button.get("context") or {}).get("transition_id")
        ]
        return Transition.browse(transition_ids).filtered(lambda t: t.action_id.sends_email)

    def _riverflow_open_email_transition(self, transition):
        return self.with_context(transition_id=transition.id).action_button_click()

    def _riverflow_email_choice_action(self, transitions):
        """A screen with the e-mail transitions of the current state."""
        choice = self.env["riverflow.send.email.choice"].create(
            {
                "res_model": self._name,
                "res_id": self.id,
                "transition_ids": [(6, 0, transitions.ids)],
            }
        )
        return {
            "type": "ir.actions.act_window",
            "name": _("Send Email"),
            "res_model": "riverflow.send.email.choice",
            "res_id": choice.id,
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "new",
        }

    def _riverflow_email_service_defaults(self):
        """Where the Send Email service of this record goes: the record is its subject.
        A service puts it under itself as a child service; a contact on its top-level
        contact."""
        self.ensure_one()
        return {
            "default_res_model": self._name,
            "default_res_id": self.id,
            "default_responsible_team_id": self._riverflow_email_responsible_team().id,
        }

    def _riverflow_email_responsible_team(self):
        """The team that sends the e-mail and reviews the reply: the writer's home team."""
        return self.env.user.home_team_id

    def _riverflow_email_service_action(self):
        """The fallback (decision 2): the Send Email transition of a new Send Email service.

        The service is made only when the user sends (the create mode of the transition
        wizard), so a cancel leaves no service behind. Its name becomes the e-mail
        subject, and its "To" starts empty. The screen skips the workflow's Start
        transition, so the action context of Start applies here too: the service starts as
        Add Service starts it, for example with the default template of the app."""
        start = self.env.ref("riverflow.trans_se_1")
        transition = self.env.ref("riverflow.trans_se_3")
        Starter = self.env["riverflow.start.service"]
        context = dict(
            Starter._prepare_action_context(start),
            **self._riverflow_email_service_defaults(),
            transition_id=transition.id,
        )
        starter = Starter.with_context(**context).create({})
        return starter.with_context(**context)._prepare_transition_action()

    def _riverflow_reply_action(self, message):
        reply = self.env["riverflow.mail.reply.wizard"].create(
            {"res_model": self._name, "res_id": self.id, "parent_message_id": message.id, "mode": "reply"}
        )
        return {
            "type": "ir.actions.act_window",
            "name": _("Reply All"),
            "res_model": "riverflow.mail.reply.wizard",
            "res_id": reply.id,
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "new",
        }

    def _riverflow_forward_action(self, message):
        forward = self.env["riverflow.mail.reply.wizard"].create(
            {"res_model": self._name, "res_id": self.id, "parent_message_id": message.id, "mode": "forward"}
        )
        return {
            "type": "ir.actions.act_window",
            "name": _("Forward"),
            "res_model": "riverflow.mail.reply.wizard",
            "res_id": forward.id,
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "new",
        }
