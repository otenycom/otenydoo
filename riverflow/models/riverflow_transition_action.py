from odoo import models, fields, api
from markupsafe import escape


class RiverflowTransitionAction(models.Model):
    _name = "riverflow.transition.action"
    _description = "Workflow transition action"
    _order = "model,name"

    name = fields.Char("Action name", required=True)
    icon_name_html = fields.Html(
        "Name",
        compute="_compute_icon_name_html",
        help="Combination of Icon and name",
        store=True,
    )
    description = fields.Text("Description", required=True)
    active = fields.Boolean("Active", default=True)
    icon = fields.Char(
        "Icon",
        help="Font awesome icon e.g. fa-tasks. If blank, the relation action's icon will be used.",
    )

    model_id = fields.Many2one("ir.model", "Applies to")
    model = fields.Char("Related Model", related="model_id.model", index=True, store=True, readonly=True)

    odoo_view = fields.Text("Odoo View", help="Odoo wizard form-view")

    # The chatter's Send Email button lists the transitions whose action sends an e-mail
    # (plan riverflow/plans/chatter-send-message.md, § 5 A).
    sends_email = fields.Boolean(
        string="Sends E-mail",
        help="Set when the wizard of this action sends an e-mail. The chatter's Send Email "
        "button offers the transitions with such an action from the current state.",
    )

    # Upgrade to Odoo 19 constraint style
    _name_uniq = models.Constraint(
        "unique (name)",
        "Workflow name already exists!",
    )

    @api.depends("icon", "name")
    def _compute_icon_name_html(self):
        from odoo.addons.oteny_shortcut.icons import resolve_icon

        for record in self:
            material_icon = resolve_icon(record.icon)
            if material_icon:
                record.icon_name_html = (
                    f'<span><span class="oi" data-icon="{escape(material_icon)}"></span>&nbsp;{escape(record.name)}</span>'
                )
            else:
                record.icon_name_html = escape(record.name)
