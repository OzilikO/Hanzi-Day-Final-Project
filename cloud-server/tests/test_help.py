import io
import json
from unittest.mock import patch

from django.test import override_settings

from .base import ApiTest

TOPIC = {
    "id": "logout",
    "title": "Log out",
    "answer": "Open your profile.",
    "button": "Open my profile",
    "page": "profile",
}


def cog(body: dict):
    """The help bot's answer, instead of a call over the network."""
    return patch(
        "helpbot.views.urllib.request.urlopen",
        return_value=io.BytesIO(json.dumps(body).encode()),
    )


@override_settings(HELP_URL="http://help:5000")
class HelpTest(ApiTest):
    def ask(self, question="How do I log out?"):
        return self.signup().post("/api/help", {"question": question}, format="json")

    def test_answer(self):
        output = {"answer": TOPIC, "others": [], "score": 0.9}
        with cog({"status": "succeeded", "output": output}) as called:
            response = self.ask()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, {"answer": TOPIC, "others": []})
        request = called.call_args.args[0]
        self.assertEqual(request.full_url, "http://help:5000/predictions")
        sent = json.loads(request.data)
        self.assertEqual(sent, {"input": {"question": "How do I log out?"}})

    def test_bad_questions(self):
        for question in ("", "x" * 301):
            self.assertEqual(self.ask_again(question).status_code, 400)

    def ask_again(self, question):
        self.client_ = getattr(self, "client_", None) or self.signup()
        return self.client_.post("/api/help", {"question": question}, format="json")

    def test_needs_a_login(self):
        response = self.client.post("/api/help", {"question": "Hello?"})
        self.assertEqual(response.status_code, 401)

    def test_bot_is_not_there(self):
        for problem in (
            patch("helpbot.views.urllib.request.urlopen", side_effect=OSError("no")),
            cog({"status": "failed", "output": None}),
            cog([]),
        ):
            with problem, self.assertLogs("helpbot", "ERROR"):
                response = self.ask_again("Hello?")
            self.assertEqual(response.status_code, 503)
            self.assertIn("Choose a topic", response.data["error"])

    @override_settings(HELP_URL="")
    def test_bot_is_off(self):
        self.assertEqual(self.ask().status_code, 503)
