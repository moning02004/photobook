from django.conf import settings
from django.contrib.auth.models import User
from rest_framework.test import APITestCase


class AuthTests(APITestCase):
    def test_first_signup_becomes_admin_then_closes(self):
        self.assertTrue(self.client.get("/api/check").json()["signup_open"])
        r = self.client.post("/api/auth/signup", {"username": "mom", "password": "sulgorae-2026!", "name": "엄마"},
                             format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertTrue(User.objects.get(username="mom").is_superuser)
        self.assertIn(settings.REFRESH_COOKIE_NAME, r.cookies)
        self.assertEqual(r.cookies[settings.REFRESH_COOKIE_NAME]["path"], "/api/auth/")
        self.assertFalse(self.client.get("/api/check").json()["signup_open"])
        r = self.client.post("/api/auth/signup", {"username": "x", "password": "sulgorae-2026!", "name": "x"})
        self.assertEqual(r.status_code, 403)

    def test_login_refresh_rotates_and_logout(self):
        User.objects.create_user("dad", password="sulgorae-2026!")
        r = self.client.post("/api/auth/obtain-token", {"username": "dad", "password": "nope"}, format="json")
        self.assertEqual(r.status_code, 401)
        r = self.client.post("/api/auth/obtain-token", {"username": "dad", "password": "sulgorae-2026!"}, format="json")
        first = r.cookies[settings.REFRESH_COOKIE_NAME].value
        r = self.client.post("/api/auth/refresh-token")
        self.assertEqual(r.status_code, 200)
        self.assertNotEqual(r.cookies[settings.REFRESH_COOKIE_NAME].value, first)
        # 회전된 예전 쿠키는 다시 못 쓴다
        self.client.cookies[settings.REFRESH_COOKIE_NAME] = first
        self.assertEqual(self.client.post("/api/auth/refresh-token").status_code, 401)

        access = self.client.post("/api/auth/obtain-token", {"username": "dad", "password": "sulgorae-2026!"},
                                  format="json").json()["access_token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
        self.assertEqual(self.client.get("/api/users/me").json()["username"], "dad")
        self.assertEqual(self.client.delete("/api/auth/token").status_code, 204)
        self.client.credentials()
        self.assertEqual(self.client.post("/api/auth/refresh-token").status_code, 401)
