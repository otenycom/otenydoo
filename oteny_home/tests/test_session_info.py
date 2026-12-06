from odoo.tests import HttpCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestSessionInfo(HttpCase):
    """The session info sends the home screen's first and hidden apps, as lists
    of menu xmlids from the system parameters."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        new_test_user(cls.env, login="home_user", password="home_user_pw")

    def test_session_info_home_parameters(self):
        self.authenticate("home_user", "home_user_pw")
        params = self.env["ir.config_parameter"].sudo()
        # A business module may turn the scene on in its data; this test reads it as off.
        params.set_param("oteny_home.christmas_scene", False)
        params.set_param("oteny_home.first_apps", "base.menu_administration")
        params.set_param("oteny_home.hidden_apps", " base.menu_management , base.menu_tests,")
        self.assertEqual(
            self.make_jsonrpc_request("/web/session/get_session_info")["oteny_home"],
            {
                "first_apps": ["base.menu_administration"],
                "hidden_apps": ["base.menu_management", "base.menu_tests"],
                "christmas_scene": False,
            },
        )
        params.set_param("oteny_home.first_apps", False)
        params.set_param("oteny_home.hidden_apps", False)
        self.assertEqual(
            self.make_jsonrpc_request("/web/session/get_session_info")["oteny_home"],
            {"first_apps": [], "hidden_apps": [], "christmas_scene": False},
        )

    def test_session_info_christmas_scene(self):
        """The Christmas scene is off until the system parameter turns it on; a
        value that is not a boolean leaves it off. Each user sees it until they
        turn it off for their own account."""
        self.authenticate("home_user", "home_user_pw")
        params = self.env["ir.config_parameter"].sudo()

        def session_info():
            return self.make_jsonrpc_request("/web/session/get_session_info")

        params.set_param("oteny_home.christmas_scene", False)
        self.assertIs(session_info()["oteny_home"]["christmas_scene"], False)
        params.set_param("oteny_home.christmas_scene", "True")
        info = session_info()
        self.assertIs(info["oteny_home"]["christmas_scene"], True)
        self.assertIs(info["user_settings"]["show_christmas_scene"], True)
        params.set_param("oteny_home.christmas_scene", "Christmas")
        self.assertIs(session_info()["oteny_home"]["christmas_scene"], False)

        user = self.env["res.users"].search([("login", "=", "home_user")])
        self.env["res.users.settings"]._find_or_create_for_user(user).set_res_users_settings(
            {"show_christmas_scene": False}
        )
        self.assertIs(session_info()["user_settings"]["show_christmas_scene"], False)
