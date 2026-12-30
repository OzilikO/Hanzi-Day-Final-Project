from django.contrib.auth import get_user_model
from rest_framework.authtoken.models import Token

from learning.models import SavedWord

from .base import CUP, PASSWORD, ApiTest, photo

User = get_user_model()


class SignupTest(ApiTest):
    def test_signup_creates_user_profile_and_token(self):
        response = self.client.post(
            "/api/auth/signup",
            {
                "username": "ozan",
                "password": PASSWORD,
                "display_name": "Ozan",
                "level": "some_words",
                "avatar": "tiger",
            },
        )
        self.assertEqual(response.status_code, 201)
        user = User.objects.get(username="ozan")
        self.assertEqual(response.data["token"], Token.objects.get(user=user).key)
        self.assertEqual(response.data["profile"]["display_name"], "Ozan")
        self.assertEqual(response.data["profile"]["level"], "some_words")
        self.assertNotIn("password", str(response.data))
        self.assertNotIn(PASSWORD, user.password)  # stored only as a hash

    def test_bad_signups_are_refused_with_a_readable_error(self):
        self.signup("ozan")
        for username, password, text in [
            ("OZAN", PASSWORD, "already taken"),
            ("a b", PASSWORD, "Use only letters"),
            ("li", PASSWORD, "at least 3"),
            ("teacher", "12345678", "too common"),
            ("teacher", "short", "too short"),
            ("teacher88", "teacher88", "too similar"),
            ("teacher", "", "blank"),
        ]:
            with self.subTest(username=username, password=password):
                response = self.client.post(
                    "/api/auth/signup", {"username": username, "password": password}
                )
                self.assertEqual(response.status_code, 400)
                self.assertIn(text, response.data["error"])
        self.assertEqual(User.objects.count(), 1)


class LoginTest(ApiTest):
    def login(self, username="ozan", password=PASSWORD):
        return self.client.post(
            "/api/auth/login", {"username": username, "password": password}
        )

    def test_login_gives_a_working_token(self):
        self.signup("ozan")
        response = self.login("Ozan")  # phones like to write a capital letter
        self.assertEqual(response.status_code, 200)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {response.data['token']}")
        self.assertEqual(self.client.get("/api/me").data["username"], "ozan")

    def test_wrong_password_and_unknown_user_look_the_same(self):
        self.signup("ozan")
        wrong, unknown = self.login(password="wrong"), self.login("nobody")
        self.assertEqual((wrong.status_code, unknown.status_code), (401, 401))
        self.assertEqual(wrong.data, unknown.data)

    def test_password_guessing_is_slowed_down(self):
        codes = [self.login().status_code for _ in range(21)]
        self.assertEqual(codes[-1], 429)

    def test_logout_ends_the_token(self):
        client = self.signup("ozan")
        self.assertEqual(client.post("/api/auth/logout").status_code, 204)
        self.assertEqual(client.get("/api/me").status_code, 401)

    def test_everything_else_needs_a_login(self):
        for path in ("me", "words", "words/1", "words/1/photo", "reviews", "progress"):
            with self.subTest(path=path):
                response = self.client.get(f"/api/{path}")
                self.assertEqual(response.status_code, 401)
                self.assertIn("error", response.data)


class ProfileTest(ApiTest):
    def test_change_the_profile(self):
        client = self.signup("ozan")
        response = client.patch(
            "/api/me", {"display_name": "小明", "avatar": "dragon", "daily_goal": 8}
        )
        self.assertEqual(response.status_code, 200)
        profile = client.get("/api/me").data
        self.assertEqual(
            (profile["display_name"], profile["avatar"], profile["daily_goal"]),
            ("小明", "dragon", 8),
        )
        self.assertEqual(client.patch("/api/me", {"daily_goal": 0}).status_code, 400)
        client.patch("/api/me", {"username": "other"})
        self.assertEqual(client.get("/api/me").data["username"], "ozan")

    def test_delete_account_needs_the_password_and_removes_the_data(self):
        client = self.signup("ozan")
        client.post("/api/words", {**CUP, "photo": photo()})
        saved = SavedWord.objects.get().photo
        response = client.delete("/api/me", {"password": "wrong"})
        self.assertEqual(response.status_code, 403)
        self.assertTrue(saved.storage.exists(saved.name))
        response = client.delete("/api/me", {"password": PASSWORD})
        self.assertEqual(response.status_code, 204)
        self.assertEqual(User.objects.count() + SavedWord.objects.count(), 0)
        self.assertFalse(saved.storage.exists(saved.name))


class ServiceInfoTest(ApiTest):
    def test_info_is_public(self):
        response = self.client.get("/")
        self.assertEqual(response.json()["service"], "hanziday-cloud")
        self.assertRegex(response.json()["version"], r"^\d+\.\d+\.\d+$")
