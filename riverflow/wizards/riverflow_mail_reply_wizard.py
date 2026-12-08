import re

import lxml.etree
import lxml.html
from markupsafe import Markup, escape

from odoo import _, api, fields, models, tools
from odoo.exceptions import UserError

_QUOTE_CONTAINER_CLASSES = frozenset(
    {"gmail_quote", "gmail_extra", "yahoo_quoted", "o_mail_reply_container"}
)


def _strip_nested_quotes(html_body):
    """Strip Odoo/mail-client reply quote containers from an e-mail body when an older
    message already appears below it in the forwarded history.

    Keeps the author's own signature intact (signatures carry data-o-mail-quote="1"
    without data-o-mail-quote-node="1").
    """
    if not html_body or tools.is_html_empty(html_body):
        return Markup("")
    try:
        root = lxml.html.fragment_fromstring(str(html_body), create_parent="div")
    except (lxml.etree.ParserError, lxml.etree.XMLSyntaxError):
        return Markup(html_body)

    to_remove = []
    for el in root.iter():
        if el is root:
            continue
        el_id = el.get("id") or ""
        classes = set((el.get("class") or "").split())
        if el.get("data-o-mail-quote-node") == "1" or classes & _QUOTE_CONTAINER_CLASSES:
            to_remove.append(el)
        elif el_id == "divRplyFwdMsg":
            prev = el.getprevious()
            if prev is not None and prev.tag == "hr":
                to_remove.append(prev)
            to_remove.append(el)
            nxt = el.getnext()
            if nxt is not None:
                to_remove.append(nxt)

    for el in to_remove:
        parent = el.getparent()
        if parent is not None:
            parent.remove(el)

    inner = (root.text or "") + "".join(
        lxml.html.tostring(child, encoding="unicode") for child in root
    )
    return Markup(inner)


class RiverflowMailReplyWizard(models.TransientModel):
    """Reply All or one-off Forward on an e-mail in the chatter (plan
    riverflow/plans/chatter-send-message.md, § 5 B, § 10, § 11).

    Neither mode is a transition: the state and the deadline of the record stay as they are.
    - Reply All answers the sender and the recipients of the e-mail, posts the reply in the
      same thread, subscribes the recipients, and marks incoming e-mails up to the replied
      one as reviewed. When replying to a message in a forward side-conversation
      (`is_riverflow_forward`), To holds only that sender (or the forward's outside
      recipients when replying to staff's own forward), delivery stays one-off without
      notifying or adding followers, and incoming e-mails up to that message are still
      marked as reviewed.
    - Forward starts with an empty To, includes the full public e-mail history and its real
      file attachments, posts one-off without notifying existing followers or adding new
      followers, and leaves unreviewed counts unchanged.
    Both modes pre-fill the writer's signature and responsible team details in the body and
    pass email_add_signature=False so Odoo never adds a duplicate signature.
    """

    _name = "riverflow.mail.reply.wizard"
    _inherit = ["riverflow.mail.send.mixin"]
    _description = "Reply All or Forward an e-mail"

    mode = fields.Selection(
        [("reply", "Reply All"), ("forward", "Forward")],
        default="reply",
        required=True,
        readonly=True,
    )
    res_model = fields.Char(required=True, readonly=True)
    res_id = fields.Many2oneReference(model_field="res_model", required=True, readonly=True)
    parent_message_id = fields.Many2one("mail.message", string="E-mail", required=True, readonly=True)
    parent_message_body = fields.Html(related="parent_message_id.body", string="E-mail Body")
    recipient_partner_ids = fields.Many2many(
        "res.partner",
        "riverflow_mail_reply_wizard_partner_rel",
        "wizard_id",
        "partner_id",
        string="To",
        compute="_compute_recipient_partner_ids",
        store=True,
        readonly=False,
    )
    subject = fields.Char(compute="_compute_subject", store=True, readonly=False)
    body = fields.Html(
        string="Message",
        compute="_compute_body",
        store=True,
        readonly=False,
    )
    body_default = fields.Html(
        compute="_compute_body",
        store=True,
        readonly=True,
    )
    attachment_ids = fields.Many2many(
        "ir.attachment",
        "riverflow_mail_reply_wizard_attachment_rel",
        "wizard_id",
        "attachment_id",
        string="Attachments",
        compute="_compute_attachment_ids",
        store=True,
        readonly=False,
    )

    def _riverflow_target_record(self):
        self.ensure_one()
        if not self.res_model or not self.res_id:
            return None
        return self.env[self.res_model].browse(self.res_id)

    @api.depends("parent_message_id", "mode")
    def _compute_recipient_partner_ids(self):
        Partner = self.env["res.partner"]
        for wizard in self:
            if wizard.mode == "forward":
                wizard.recipient_partner_ids = Partner
            else:
                wizard.recipient_partner_ids = wizard._riverflow_reply_recipients(wizard.parent_message_id)

    @api.depends("parent_message_id", "mode")
    def _compute_subject(self):
        for wizard in self:
            message = wizard.parent_message_id
            subject = message.subject or message.record_name or ""
            if wizard.mode == "forward":
                if subject and not subject.lower().startswith("fwd:"):
                    subject = _("Fwd: %s", subject)
            elif subject and not subject.lower().startswith("re:"):
                subject = _("Re: %s", subject)
            wizard.subject = subject

    @api.depends("parent_message_id", "mode", "res_model", "res_id")
    def _compute_body(self):
        for wizard in self:
            record = wizard._riverflow_target_record()
            signature_html = wizard._riverflow_signature_html(record)
            if wizard.mode == "forward":
                history_html = wizard._riverflow_forward_body_html(record, wizard.parent_message_id)
                parts = [Markup("<p><br/></p>")]
                if signature_html:
                    parts.append(signature_html)
                if history_html:
                    parts.append(history_html)
                default_body = Markup("").join(parts)
            elif signature_html:
                default_body = Markup("<p><br/></p>") + signature_html
            else:
                default_body = Markup("")
            wizard.body = default_body
            wizard.body_default = default_body

    @api.depends("parent_message_id", "mode", "res_model", "res_id")
    def _compute_attachment_ids(self):
        Attachment = self.env["ir.attachment"]
        for wizard in self:
            if wizard.mode != "forward":
                wizard.attachment_ids = Attachment
                continue
            record = wizard._riverflow_target_record()
            history = wizard._riverflow_forward_history(record, wizard.parent_message_id)
            wizard.attachment_ids = wizard._riverflow_forward_attachments(history)

    def _riverflow_signature_team_partner(self, record):
        """The team contact whose name and phone stand under the writer's signature: the
        record's responsible team when it has one, else the writer's home team."""
        if record and "responsible_team_id" in record._fields and record.responsible_team_id:
            return record.responsible_team_id
        return self.env.user.home_team_id.partner_id

    def _riverflow_signature_html(self, record):
        """The writer's signature plus the team name and phone, matching the layout of
        workflow e-mail templates."""
        parts = []
        user_sig = self.env.user.signature
        if user_sig and not tools.is_html_empty(user_sig):
            parts.append(Markup('<div class="o_signature">%s</div>') % Markup(user_sig))
        team = self._riverflow_signature_team_partner(record)
        if team:
            team_lines = [escape(team.name)]
            if team.phone:
                team_lines.append(escape(team.phone))
            parts.append(
                Markup('<div style="font-size: 11px; color: grey;">%s</div>')
                % Markup("<br/>").join(team_lines)
            )
        if not parts:
            return Markup("")
        return Markup("<div>%s</div>") % Markup("").join(parts)

    def _riverflow_forward_history(self, record, message):
        """All public e-mails on the record up to `message`, newest first.

        Includes incoming and sent outside e-mails; skips Log notes, tracking messages,
        colleague-only messages, and earlier one-off forwards (unless `message` itself is
        the forward being forwarded).
        """
        if not record or not message:
            return self.env["mail.message"]
        incoming = record._riverflow_incoming_emails()
        sent = record._riverflow_sent_emails(incoming=incoming)
        cutoff = (message.date, message.id)
        history = (incoming | sent).filtered(
            lambda m: (m.date, m.id) <= cutoff and (not m.is_riverflow_forward or m == message)
        )
        return history.sorted(lambda m: (m.date, m.id), reverse=True)

    def _riverflow_forward_attachments(self, history):
        """Non-inline file attachments from the forwarded history, newest message first."""
        Attachment = self.env["ir.attachment"]
        seen = set()
        result = Attachment
        for msg in history:
            body = str(msg.body or "")
            for att in msg.attachment_ids:
                if att.id in seen:
                    continue
                if re.search(rf"/web/image/{att.id}(?:[^\d]|$)", body):
                    continue
                seen.add(att.id)
                result |= att
        return result

    def _riverflow_forward_body_html(self, record, message):
        history = self._riverflow_forward_history(record, message)
        if not history:
            return Markup("")
        blocks = []
        last_index = len(history) - 1
        for idx, msg in enumerate(history):
            blocks.append(self._riverflow_format_forwarded_message(msg, strip_quotes=idx < last_index))
        return Markup("").join(blocks)

    def _riverflow_format_forwarded_message(self, msg, strip_quotes=False):
        if msg.author_id:
            from_label = (
                f"{msg.author_id.name} <{msg.author_id.email}>"
                if msg.author_id.email
                else msg.author_id.name
            )
        else:
            from_label = msg.email_from or ""
        date_label = (
            fields.Datetime.context_timestamp(self, msg.date).strftime("%d-%b-%Y %H:%M")
            if msg.date
            else ""
        )
        if msg.partner_ids:
            to_label = ", ".join(p.email_formatted or p.name for p in msg.partner_ids)
        else:
            to_label = msg.incoming_email_to or ""
        subject_label = msg.subject or msg.record_name or ""

        header_lines = [Markup("<strong>---------- Forwarded message ----------</strong>")]
        if from_label:
            header_lines.append(Markup("From: %s") % escape(from_label))
        if date_label:
            header_lines.append(Markup("Date: %s") % escape(date_label))
        if to_label:
            header_lines.append(Markup("To: %s") % escape(to_label))
        if subject_label:
            header_lines.append(Markup("Subject: %s") % escape(subject_label))

        body_html = _strip_nested_quotes(msg.body) if strip_quotes else Markup(msg.body or "")
        return (
            Markup(
                '<div style="margin-top: 12px; padding-top: 8px; border-top: 1px solid rgba(128, 128, 128, 0.35);">'
                '<div style="color: #6c757d; font-size: 12px; margin-bottom: 8px;">%s</div>'
                "<div>%s</div></div>"
            )
            % (Markup("<br/>").join(header_lines), body_html)
        )

    def _riverflow_reply_recipients(self, message):
        """The sender and the recipients of the e-mail, as Odoo's Reply All proposes them: the
        author, the recipients (`partner_ids`; on an e-mail that went out these are the people
        it went to, the template's Cc included) and the known contacts in the To and Cc of an
        incoming e-mail. Staff, team contacts and the writer are left out: a colleague gets a
        Log note with an @mention (decision 5), and the writer is never a recipient
        (decision 6).

        Inside a forward side-conversation (`is_riverflow_forward`), reply only to that
        sender (never other To/Cc contacts or followers); when replying to staff's own
        forwarded message, address its outside recipients."""
        Partner = self.env["res.partner"]
        if not message:
            return Partner
        if message.is_riverflow_forward:
            is_staff_author = bool(message.author_id.user_ids.filtered(lambda user: not user.share))
            source = message.partner_ids if is_staff_author else message.author_id
            candidates = self._riverflow_outside_contacts(source)
            return self._riverflow_without_writer(candidates)
        emails = tools.email_split((message.incoming_email_to or "") + "," + (message.incoming_email_cc or ""))
        normalized = {tools.email_normalize(email) for email in emails} - {False}
        known = Partner
        if normalized:
            for partner in Partner.search([("email_normalized", "in", list(normalized))], order="id"):
                if partner.email_normalized not in known.mapped("email_normalized"):
                    known |= partner
        candidates = self._riverflow_outside_contacts(message.author_id | message.partner_ids | known)
        return self._riverflow_without_writer(candidates)

    def action_send(self):
        self.ensure_one()
        record = self.env[self.res_model].browse(self.res_id)
        record.check_access("write")
        self._riverflow_check_email_recipients(self.recipient_partner_ids)
        if self.mode == "reply":
            current_text = tools.html2plaintext(self.body or "").strip()
            default_text = tools.html2plaintext(self.body_default or "").strip()
            if not current_text or current_text == default_text:
                raise UserError(_("Write the reply first."))
        elif not self.body or tools.is_html_empty(self.body):
            raise UserError(_("Write the message first."))

        uploads = self.attachment_ids.filtered(lambda a: a.res_model == self._name)
        uploads.write({"res_model": record._name, "res_id": record.id})

        is_one_off = self.mode == "forward" or self.parent_message_id.is_riverflow_forward
        if is_one_off:
            post_kwargs = {
                "message_type": "email",
                "subtype_xmlid": "mail.mt_comment",
                "subject": self.subject,
                "body": self.body,
                "partner_ids": self.recipient_partner_ids.ids,
                "attachment_ids": self.attachment_ids.ids,
                "email_add_signature": False,
                "notify_skip_followers": True,
                "is_riverflow_forward": True,
            }
            if self.mode == "reply":
                post_kwargs["parent_id"] = self.parent_message_id.id
            record.with_context(
                mail_post_autofollow=False,
                mail_create_nosubscribe=True,
                mail_post_autofollow_author_skip=True,
                email_notification_allow_footer=False,
            ).message_post(**post_kwargs)
        else:
            record.with_context(
                mail_post_autofollow=True,
                mail_create_nosubscribe=False,
                email_notification_allow_footer=False,
            ).message_post(
                message_type="email",
                subtype_xmlid="mail.mt_comment",
                subject=self.subject,
                body=self.body,
                partner_ids=self.recipient_partner_ids.ids,
                parent_id=self.parent_message_id.id,
                attachment_ids=self.attachment_ids.ids,
                email_add_signature=False,
            )
        if self.mode == "reply":
            self._riverflow_mark_reviewed_up_to(record, self.parent_message_id)
        return {"type": "ir.actions.act_window_close"}

    def _riverflow_mark_reviewed_up_to(self, record, message):
        """The reply shows that the writer read the incoming e-mails up to the replied one."""
        if "last_external_message_review_time" not in record._fields:
            return
        reviewed_until = record.last_external_message_review_time
        if not reviewed_until or reviewed_until < message.create_date:
            record.last_external_message_review_time = message.create_date
            record._bus_send_unreviewed_message_count()
