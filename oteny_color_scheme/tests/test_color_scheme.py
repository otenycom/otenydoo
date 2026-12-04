from odoo.tests import HttpCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestColorScheme(HttpCase):
    """The server renders the web client in the user's Theme, or for System in
    the scheme of the color_scheme cookie, and stores the scheme it rendered in
    that cookie."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = new_test_user(cls.env, login="theme_user", password="theme_user_pw")

    def _open_web_client(self, theme, cookie=None):
        self.user.color_scheme = theme
        for existing in list(self.opener.cookies):
            if existing.name == "color_scheme":
                self.opener.cookies.clear(existing.domain, existing.path, existing.name)
        if cookie is not None:
            self.opener.cookies.set("color_scheme", cookie)
        response = self.url_open("/odoo")
        self.assertEqual(response.status_code, 200)
        return response

    def assertRenderedIn(self, response, scheme):
        self.assertEqual(response.cookies.get("color_scheme"), scheme)
        self.assertEqual("web.assets_web_dark" in response.text, scheme == "dark")

    def test_theme_and_cookie_rendering(self):
        self.authenticate("theme_user", "theme_user_pw")
        for label, theme, cookie, expected in (
            ("dark_theme", "dark", None, "dark"),
            ("light_wins_over_dark_cookie", "light", "dark", "light"),
            ("system_follows_cookie", "system", "dark", "dark"),
            ("system_without_cookie_is_light", "system", None, "light"),
        ):
            with self.subTest(case=label):
                self.assertRenderedIn(self._open_web_client(theme, cookie=cookie), expected)

    def test_user_can_set_own_theme(self):
        # The Preferences dialog writes the field as the user.
        self.user.with_user(self.user).write({"color_scheme": "dark"})
        self.assertEqual(self.user.res_users_settings_id.color_scheme, "dark")
