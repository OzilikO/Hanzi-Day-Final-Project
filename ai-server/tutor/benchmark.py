"""Questions with known answers, for comparing language models for the tutor.

benchmark.json has a made-up learner and questions in four groups:

    progress   about the learner's own words: the model must use its tools
    words      words, measure words and characters
    language   tones, grammar and typical mistakes
    limits     a wrong claim, other topics, and things the tutor cannot know

An answer is right when it has everything that `has` asks for and nothing of
`not` (regular expressions). So no other model has to judge it. The check is
strict and simple: read the saved answers too before choosing a model.
"""

import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from pypinyin import Style, pinyin

from tutor.course import Course
from tutor.learner import Learner
from tutor.plan import BadPlan, Plan, checked

FILE = Path(__file__).with_name("benchmark.json")
GROUPS = ("progress", "words", "language", "limits")
MAX_WORDS = 80  # what config/tasks.yaml asks for


@dataclass(frozen=True)
class Question:
    group: str
    ask: str
    has: tuple[str, ...] = ()
    not_: tuple[str, ...] = ()
    before: tuple[str, ...] = ()  # earlier messages: learner, tutor, learner, ...

    @property
    def messages(self) -> list[dict]:
        texts = [*self.before, self.ask]
        roles = ("user", "assistant")
        return [{"role": roles[i % 2], "content": t} for i, t in enumerate(texts)]

    def right(self, reply: str) -> bool:
        text = _plain(reply)
        return all(re.search(p, text) for p in self.has) and not any(
            re.search(p, text) for p in self.not_
        )


def load(file: Path = FILE) -> tuple[Learner, list[Question]]:
    data = json.loads(file.read_text("utf-8"))
    questions = [
        Question(
            q["group"],
            q["ask"],
            tuple(q.get("has", ())),
            tuple(q.get("not", ())),
            tuple(q.get("before", ())),
        )
        for q in data["questions"]
    ]
    return Learner.from_json(data["learner"]), questions


def keeps_the_form(reply: str) -> bool:
    """At most 80 words and no Markdown, as the task asks. A run of Chinese
    characters counts as one word."""
    markdown = re.search(r"\*\*|```|^\s*(#|[-*] |\d+\. )", reply, re.MULTILINE)
    return len(reply.split()) <= MAX_WORDS and not markdown


def wrong_pinyin(reply: str) -> list[str]:
    """Pairs like "杯子 (bèizi)" whose pinyin does not fit the characters.

    Every reading of a character is accepted, and so are the spoken tone changes
    (ní hǎo, yí gè, bú shì) and light syllables."""
    wrong = []
    pairs = re.findall(r"([一-鿿]+)[”\"'’]?\s*[(（]([^)）]+)[)）]", _plain(reply))
    for han, inside in pairs:
        text = re.split(r"[,，;；:=–—]| - ", inside)[0]
        text = re.sub(r"[\s'’·\-“”\"]", "", text)
        # Without tone marks it is a translation: 杯子 (cup).
        marked = any(c.isalpha() and _bare(c) != c for c in text)
        if marked and not re.fullmatch("".join(map(_readings, han)), text):
            wrong.append(f"{han} ({inside})")
    return wrong


def possible_steps(plan: Plan, learner: Learner, course: Course) -> int:
    """How many steps of a model's plan the app could really open."""
    count = 0
    for step in plan.steps:
        try:
            checked(Plan("", "", (step,)), learner, course)
            count += 1
        except BadPlan:
            pass
    return count


def _plain(text: str) -> str:
    text = unicodedata.normalize("NFC", text).lower()
    return re.sub(r"(?<=[一-鿿]) (?=[一-鿿])", "", text)  # 我 很 高兴


def _bare(text: str) -> str:
    """Without tone marks; ü stays ü."""
    marks = "\u0300\u0301\u0304\u030c"
    letters = unicodedata.normalize("NFD", text)
    return unicodedata.normalize("NFC", "".join(c for c in letters if c not in marks))


def _readings(char: str) -> str:
    """A pattern with every way to write the pinyin of one character."""
    found = set(pinyin(char, style=Style.TONE, heteronym=True)[0])
    found |= {_bare(r) for r in found}
    found |= {_plain(unicodedata.normalize("NFD", r).replace("\u030c", "\u0301"))
              for r in found}  # fmt: skip
    found |= {"一": {"yí", "yì"}, "不": {"bú"}, "儿": {"r"}}.get(char, set())
    return "(" + "|".join(sorted(map(re.escape, found))) + ")"
