"""Questions about the app go to the help bot, a Cog container (help-bot/) that only
this server can reach."""

import json
import logging
import urllib.request

from django.conf import settings
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

logger = logging.getLogger(__name__)
TIMEOUT = 15  # seconds


class QuestionSerializer(serializers.Serializer):
    question = serializers.CharField(max_length=300)


class HelpThrottle(UserRateThrottle):
    scope = "help"


class HelpView(APIView):
    throttle_classes = [HelpThrottle]

    def post(self, request):
        """{"question": "..."} -> {"answer": a topic or null, "others": topics}"""
        serializer = QuestionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if not settings.HELP_URL:
            return self._off()
        try:
            output = ask(serializer.validated_data["question"])
        # Not there, too slow, or an answer that is no JSON.
        except (OSError, ValueError, KeyError, TypeError) as error:
            logger.error("The help bot failed: %s", error)
            return self._off()
        return Response({"answer": output["answer"], "others": output["others"]})

    @staticmethod
    def _off() -> Response:
        return Response(
            {"error": "The help bot does not answer now. Choose a topic below."},
            status=503,
        )


def ask(question: str) -> dict:
    body = json.dumps({"input": {"question": question}}).encode()
    request = urllib.request.Request(
        f"{settings.HELP_URL}/predictions",
        body,
        {"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        output = json.load(response)["output"]
    return {"answer": output["answer"], "others": output["others"]}
