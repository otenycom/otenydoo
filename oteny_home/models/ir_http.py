from odoo import models
from odoo.tools import str2bool

# System parameters with menu xmlids, comma-separated: the apps that the home
# screen shows first, in this order, and the apps that it does not show.
FIRST_APPS_PARAM = "oteny_home.first_apps"
HIDDEN_APPS_PARAM = "oteny_home.hidden_apps"
# A system parameter that turns on the Christmas scene of the home screen. It is
# off by default: oteny_home is generic, and a business decides whether its home
# screen shows Christian symbols.
CHRISTMAS_SCENE_PARAM = "oteny_home.christmas_scene"


class IrHttp(models.AbstractModel):
    _inherit = "ir.http"

    def session_info(self):
        """Send the order and the hidden apps of the home screen to the web client.

        The home screen shows the apps of ``oteny_home.first_apps`` first, in
        that order, then the other apps by name, and leaves out the apps of
        ``oteny_home.hidden_apps``. The order is the same for every user.
        ``oteny_home.christmas_scene`` turns on the Christmas scene; each user
        can turn it off again (``res.users.settings.show_christmas_scene``).
        """
        info = super().session_info()
        params = self.env["ir.config_parameter"].sudo()
        info["oteny_home"] = {
            "first_apps": _xmlids(params.get_param(FIRST_APPS_PARAM)),
            "hidden_apps": _xmlids(params.get_param(HIDDEN_APPS_PARAM)),
            "christmas_scene": str2bool(params.get_param(CHRISTMAS_SCENE_PARAM) or "False", default=False),
        }
        return info


def _xmlids(value):
    return [xmlid.strip() for xmlid in (value or "").split(",") if xmlid.strip()]
