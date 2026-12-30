"""The tutor service: the agent when a language model is set up, else rules.

Any model with an OpenAI-compatible address works. In ai-server/.env:

    TUTOR_MODEL=qwen/qwen4-35b-a3b
    TUTOR_API_KEY=...
    TUTOR_BASE_URL=https://openrouter.ai/api/v1     (this is the default)

For Hermes Agent use its API server: http://localhost:8642/v1 with its
API_SERVER_KEY. See the warning in README.md first.

OpenRouter passes the same open model to many hosts, and some run a compressed,
weaker copy. "model@host" uses one host only: qwen/qwen4-35b-a3b@alibaba.
"""

import logging
import os
from dataclasses import dataclass, field
from pathlib import Path

from tutor.course import Course
from tutor.learner import Learner
from tutor.plan import checked, simple_plan

logger = logging.getLogger("hanziday-ai")

ENV_FILE = Path(__file__).resolve().parent.parent / ".env"
OPENROUTER = "https://openrouter.ai/api/v1"
MAX_MESSAGES, MAX_MESSAGE_LENGTH = 12, 500
STUCK = 20  # seconds; then the request is sent once more


class TutorError(RuntimeError):
    """The language model gave no usable answer."""


class BadChat(ValueError):
    """The conversation has the wrong form."""


@dataclass(frozen=True)
class Settings:
    model: str
    api_key: str = field(repr=False)
    base_url: str = OPENROUTER
    seconds: int = 60  # for one request, all tool calls included

    @property
    def name(self) -> str:
        """The model without its host."""
        return self.model.partition("@")[0]

    @property
    def options(self) -> dict:
        host = self.model.partition("@")[2]
        return {"extra_body": {"provider": {"only": [host]}}} if host else {}

    @classmethod
    def from_env(cls, env_file: Path = ENV_FILE, model: str = "") -> "Settings | None":
        """The settings in .env; `model` is used instead of TUTOR_MODEL."""
        from dotenv import load_dotenv

        load_dotenv(env_file)
        model = model or os.environ.get("TUTOR_MODEL", "").strip()
        key = os.environ.get("TUTOR_API_KEY", "").strip()
        url = os.environ.get("TUTOR_BASE_URL", "").strip() or OPENROUTER
        return cls(model, key, url) if model and key else None


def conversation_text(messages: object) -> str:
    """[{"role": "user", "content": "..."}] -> "Learner: ..." lines."""
    names = {"user": "Learner", "assistant": "Tutor"}
    try:
        lines = [
            f"{names[m['role']]}: {' '.join(m['content'].split())[:MAX_MESSAGE_LENGTH]}"
            for m in messages[-MAX_MESSAGES:]
        ]
        if messages[-1]["role"] != "user" or not messages[-1]["content"].strip():
            raise ValueError("the last message must be a question")
    except (AttributeError, IndexError, KeyError, TypeError, ValueError) as error:
        raise BadChat("Send the conversation, with your question last.") from error
    return "\n".join(lines)


class Tutor:
    def __init__(self, course: Course, settings: Settings | None):
        self.course = course
        self.settings = settings

    def plan(self, learner: Learner) -> dict:
        """The next lesson. Always works: without the agent, rules make it."""
        source, plan = "rules", None
        if self.settings:
            try:
                plan = checked(self.crew_for(learner).plan(), learner, self.course)
                source = self.settings.name
            except Exception as error:  # noqa: BLE001
                # The model is outside of our control: whatever goes wrong there,
                # the learner still gets a lesson.
                logger.warning("Tutor plan failed: %s: %s", type(error).__name__, error)
        if plan is None:
            plan = checked(simple_plan(learner, self.course), learner, self.course)
        return {"source": source, **plan.to_json(learner, self.course)}

    def chat(self, learner: Learner, messages: object) -> dict:
        conversation = conversation_text(messages)
        try:
            reply = self.crew_for(learner).chat(conversation)
        except Exception as error:
            logger.warning("Tutor chat failed: %s: %s", type(error).__name__, error)
            raise TutorError("The tutor could not answer. Try again.") from error
        if not reply:
            raise TutorError("The tutor could not answer. Try again.")
        return {"source": self.settings.name, "reply": reply}

    def crew_for(self, learner: Learner):
        # No usage reports to CrewAI. Set before the first import.
        for name in ("CREWAI_DISABLE_TELEMETRY", "OTEL_SDK_DISABLED"):
            os.environ.setdefault(name, "true")
        os.environ.setdefault("CREWAI_TRACING_ENABLED", "false")
        from crewai import LLM

        from tutor.crew import TutorCrew

        llm = LLM(
            model=self.settings.name,
            base_url=self.settings.base_url,
            api_key=self.settings.api_key,
            custom_openai=True,
            timeout=min(STUCK, self.settings.seconds),
            max_retries=1,
            **self.settings.options,
        )
        return TutorCrew(learner, self.course, llm, self.settings.seconds)
