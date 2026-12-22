import re

from markupsafe import Markup

from odoo import api, fields, models

_TRAILING_TEAM_SUFFIXES = frozenset({"team", "department", "dept", "dept."})
_GENERIC_SHORT_LABELS = {
    "human resources": "HR",
    "information technology": "IT",
    "customer support": "Support",
    "operations": "Ops",
    "finance": "Fin",
    "planning": "Plan",
    "management": "Mgmt",
    "administration": "Admin",
    "accounting": "Acct",
    "engineering": "Eng",
    "marketing": "Mktg",
    "procurement": "Proc",
    "compliance": "Compl",
}
_TOKEN_SPLIT_RE = re.compile(r"[\s/\-]+")


class RiverflowTeam(models.Model):
    _name = "riverflow.team"
    _inherits = {"res.partner": "partner_id"}
    _description = "Team"
    _order = "name"
    _inherit = ["mail.thread", "avatar.mixin"]

    # Link to the partner record that stores the team's contact information
    partner_id = fields.Many2one(
        "res.partner",
        required=True,
        ondelete="restrict",
        string="Related Partner",
        help="Partner record storing the team's contact information",
    )
    name = fields.Char(related="partner_id.name", inherited=True, readonly=False)

    # Team-specific fields
    short_name = fields.Char(
        string="Short Name",
        size=12,
        help="Compact badge label shown in space-constrained views (e.g. HR, Ops, Sales).",
    )
    discuss_channel_id = fields.Many2one(
        "discuss.channel",
        "Discuss Channel",
        required=False,
        help="This channel alerts the team of new unreviewed external messages, and receives a copy "
        "of every chatter message that a staff member of another team sends to a member of this team.",
    )
    # The staff users whose home team this is. The team form is the one place to manage who
    # belongs to which team (res.users.home_team_id is the stored side).
    member_ids = fields.One2many("res.users", "home_team_id", string="Members")

    @api.model_create_multi
    def create(self, vals_list):
        """Ensure partner is created as a company"""
        for vals in vals_list:
            vals["is_company"] = True
        return super().create(vals_list)

    def action_related_contact(self):
        return {
            "type": "ir.actions.act_window",
            "res_model": "res.partner",
            "res_id": self.partner_id.id,
            "view_mode": "form",
            "target": "main",
        }

    def get_short_label(self):
        """Return a compact badge label for this team (explicit short_name, or derived from name)."""
        self.ensure_one()
        if self.short_name and self.short_name.strip():
            return self.short_name.strip()
        return self._derive_short_label(self.name)

    @api.model
    def _derive_short_label(self, name):
        """Derive a generic compact badge label (<= 8 chars) from a team name when short_name is unset."""
        cleaned = " ".join((name or "").split())
        if not cleaned:
            return ""
        words = cleaned.split()
        while len(words) > 1 and words[-1].lower() in _TRAILING_TEAM_SUFFIXES:
            words.pop()
        cleaned = " ".join(words)

        lowered = cleaned.lower()
        if lowered in _GENERIC_SHORT_LABELS:
            return _GENERIC_SHORT_LABELS[lowered]
        if len(words) >= 2:
            two_word = f"{words[0]} {words[1]}".lower()
            if two_word in _GENERIC_SHORT_LABELS:
                return _GENERIC_SHORT_LABELS[two_word]
            first_word = words[0].lower()
            if first_word in _GENERIC_SHORT_LABELS:
                return _GENERIC_SHORT_LABELS[first_word]

        if len(cleaned) <= 8:
            return cleaned

        tokens = [tok for tok in _TOKEN_SPLIT_RE.split(cleaned) if tok and tok[0].isalnum()]
        if len(tokens) >= 2:
            return "".join(tok[0].upper() for tok in tokens)[:8]
        return cleaned[:8]

    def _post_colleague_message_copy(self, message, recipients):
        """Post a copy of a staff member's chatter message in this team's Discuss channel.

        :param message: the mail.message on the record's chatter
        :param recipients: the res.partner recipients of the message that belong to this team

        The copy is a comment by the original sender, so it counts as unread for the channel
        members. It mentions nobody: every recipient already got the message itself, and with
        "Handle by Emails" a mention would email them a second time. A header links to the record,
        where people answer; attachments stay on the record.
        """
        self.ensure_one()
        record = self.env[message.model].browse(message.res_id)
        title = record.display_name
        if getattr(record, "res_name", False):
            # a service: show its subject (the log entry, employee or ship) next to its name
            title = f"{title} | {record.res_name}"
        header = Markup(
            '<div style="margin-bottom: 8px;">'
            "%(link)s%(subject)s<br/>%(to_label)s %(names)s</div>"
        ) % {
            "link": record._get_html_link(title=title),
            "subject": Markup("<br/><strong>%s</strong>") % message.subject if message.subject else "",
            "to_label": self.env._("To:"),
            "names": ", ".join(recipients.mapped("name")),
        }
        self.discuss_channel_id.sudo().with_context(mail_create_nosubscribe=True).message_post(
            body=header + (message.body or Markup()),
            author_id=message.author_id.id,
            message_type="comment",
            subtype_xmlid="mail.mt_comment",
        )
