from django.core import mail
from django.test import TestCase


class AccountTests(TestCase):
    def test_register_profile_and_reset(self):
        password = "Horse-Pony!8822"
        self.assertEqual(
            self.client.post(
                "/accounts/signup/",
                dict(username="case", email="case@example.org", password1=password, password2=password),
            ).status_code,
            302,
        )
        self.assertContains(self.client.get("/accounts/profile/"), "Personal workspace")
        self.client.post("/accounts/logout/")
        self.assertEqual(self.client.get("/accounts/profile/").status_code, 302)
        self.client.post("/accounts/password_reset/", {"email": "case@example.org"})
        self.assertEqual(len(mail.outbox), 1)
        self.assertTrue(self.client.login(username="case", password=password))
