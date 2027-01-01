"""English -> Chinese for a word that the learner types.

The words of the photo model are in a list. For every other word the language
model of the tutor is asked; one plain question, so no agent is needed.
"""

import json
import logging
import re
import urllib.request
from functools import lru_cache

from pypinyin import Style, pinyin

from recognition.vocabulary import Vocabulary
from tutor.tutor import Settings

logger = logging.getLogger("hanziday-ai")

MAX_ENGLISH = 80  # characters, like the field in the app
TIMEOUT = 12  # seconds: somebody is waiting
TRIES = 2  # now and then the model says "?" to a word that it knows
WORD = re.compile(r"[\u4e00-\u9fff]{1,8}")
QUESTION = (
    "You are a dictionary for beginners of Mandarin. The user sends an English word "
    "or a short phrase, mostly the name of a thing in a photo. Answer with the most "
    "common everyday Chinese word for it, in simplified characters, at most 8 "
    "characters, without pinyin, punctuation or explanation. If it is not English "
    "or has no meaning, answer with a question mark."
)


class NoTranslation(LookupError):
    """There is no Chinese word for it, or the model did not answer."""


class Translator:
    def __init__(self, vocabulary: Vocabulary, settings: Settings | None):
        self._known = {word.en.lower(): word.han for word in vocabulary.words.values()}
        self._known |= {name.lower(): w.han for name, w in vocabulary.words.items()}
        self._settings = settings
        # Only answers are kept; after an error the next try asks again.
        self._ask = lru_cache(maxsize=500)(self._ask_model)

    def translate(self, english: str) -> dict:
        text = " ".join(english.lower().split())[:MAX_ENGLISH]
        name = re.sub(r"^(an?|the) ", "", text)
        if name in self._known:
            han, source = self._known[name], "word list"
        elif not name or self._settings is None:
            raise NoTranslation("No translation found. Type the Chinese word.")
        else:
            han, source = self._ask(name), self._settings.name
        syllables = pinyin(han, style=Style.TONE)
        return {
            "han": han,
            "pinyin": "".join(s[0] for s in syllables),
            "source": source,
        }

    def _ask_model(self, english: str) -> str:
        for _ in range(TRIES):
            answer = self._answer(english)
            if WORD.fullmatch(answer):
                return answer
        raise NoTranslation("No translation found. Type the Chinese word.")

    def _answer(self, english: str) -> str:
        settings = self._settings
        body = {
            "model": settings.name,
            "messages": [
                {"role": "system", "content": QUESTION},
                {"role": "user", "content": english},
            ],
            "temperature": 0,
            "max_tokens": 30,
            "reasoning": {"enabled": False},  # no long thinking about one word
            **settings.options.get("extra_body", {}),
        }
        request = urllib.request.Request(
            f"{settings.base_url}/chat/completions",
            json.dumps(body).encode(),
            {
                "Authorization": f"Bearer {settings.api_key}",
                "Content-Type": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
                answer = json.load(response)["choices"][0]["message"]["content"]
        except (OSError, ValueError, LookupError, TypeError) as error:
            logger.warning("Translation failed: %s: %s", type(error).__name__, error)
            raise NoTranslation("The translation did not work. Try again.") from error
        return (answer or "").strip(" 。.\n")
