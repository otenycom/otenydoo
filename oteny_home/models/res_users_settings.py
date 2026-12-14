from odoo import fields, models


class ResUsersSettings(models.Model):
    _inherit = "res.users.settings"

    # The web client reads this field from the session info (user_settings) and
    # writes it with user.setUserSettings when the user clicks the switch of
    # the Christmas scene on the home screen.
    show_christmas_scene = fields.Boolean(
        string="Christmas Scene",
        default=True,
        help="Show the Christmas scene on the home screen from the first Sunday of Advent "
        "to Epiphany, when the system parameter oteny_home.christmas_scene is on.",
    )
    home_apps_order = fields.Text(
        string="Home Screen App Order",
        help='JSON object {"favorites": [...], "others": [...]} of menu XML IDs '
        "in the user's preferred order on the home screen.",
    )
