"""What the tutor knows about a learner.

The app sends it with every request: the words and numbers, but no name, photo
or login. So this server needs no access to the accounts, and nothing personal
goes to the company that runs the language model.
"""

from dataclasses import dataclass

from pronunciation.syllables import is_han

MAX_WORDS = 500
STAGES = ("new", "learning", "mastered")


class BadLearner(ValueError):
    """The request does not describe a learner."""


@dataclass(frozen=True)
class KnownWord:
    han: str
    pinyin: str
    english: str
    category: str
    stage: str  # new, learning, mastered
    strength: int  # chance to remember it now, percent
    due: bool  # should be reviewed now


@dataclass(frozen=True)
class Learner:
    level: str
    daily_goal: int
    practised_today: int
    words: tuple[KnownWord, ...] = ()
    hardest: tuple[str, ...] = ()  # forgotten most often or low scores
    interests: tuple[tuple[str, int], ...] = ()  # (object group, photos)
    writing_average: int | None = None
    pronunciation_average: int | None = None

    def word(self, han: str) -> KnownWord | None:
        return next((w for w in self.words if w.han == han), None)

    @property
    def due(self) -> int:
        return sum(w.due for w in self.words)

    @classmethod
    def from_json(cls, data: object) -> "Learner":
        try:
            words = tuple(_word(w) for w in data["words"][:MAX_WORDS])
            known = {w.han for w in words}
            return cls(
                level=_text(data.get("level", "beginner")),
                daily_goal=int(data.get("daily_goal", 5)),
                practised_today=int(data.get("practised_today", 0)),
                words=words,
                hardest=tuple(h for h in data.get("hardest", []) if h in known),
                interests=tuple(
                    (_text(i["category"]), int(i["count"]))
                    for i in data.get("interests", [])[:10]
                ),
                writing_average=_score(data.get("writing_average")),
                pronunciation_average=_score(data.get("pronunciation_average")),
            )
        except (
            AttributeError,
            KeyError,
            OverflowError,  # int(Infinity)
            TypeError,
            ValueError,
        ) as error:
            raise BadLearner("Send the learner's words and progress.") from error


def _word(data: dict) -> KnownWord:
    han = data["han"]
    if not han or len(han) > 8 or not all(is_han(c) for c in han):
        raise ValueError("not a Chinese word")
    if data["stage"] not in STAGES:
        raise ValueError("unknown stage")
    return KnownWord(
        han=han,
        pinyin=_text(data["pinyin"]),
        english=_text(data["english"]),
        category=_text(data.get("category", "")),
        stage=data["stage"],
        strength=int(data["strength"]),
        due=bool(data["due"]),
    )


def _text(value: str) -> str:
    return " ".join(value.split())[:60]


def _score(value: int | None) -> int | None:
    return None if value is None else int(value)
