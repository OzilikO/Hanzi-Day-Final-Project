"""A lesson plan: a few steps, each of which opens a screen of the app."""

from dataclasses import asdict, dataclass

from pronunciation.syllables import is_han
from tutor.course import Course
from tutor.learner import Learner

MAX_STEPS = 4
MAX_TEXT = 240
KINDS = {
    "review": "review the words that are due (no word needed)",
    "lesson": "read the lesson of a word from the notebook again",
    "speak": "practise saying a word from the notebook",
    "write": "practise writing a word from the notebook",
    "find": "find and photograph a new object that is not in the notebook",
}
FIRST_WORDS = ("杯子", "书", "椅子")  # things that are in every room


class BadPlan(ValueError):
    """The plan has no step that the app can open."""


@dataclass(frozen=True)
class Step:
    kind: str
    reason: str
    word: str = ""


@dataclass(frozen=True)
class Plan:
    topic: str
    message: str
    steps: tuple[Step, ...]

    def to_json(self, learner: Learner, course: Course) -> dict:
        def words(step: Step) -> dict:
            word = learner.word(step.word) or course.words.get(step.word)
            return {
                "pinyin": word.pinyin if word else "",
                "english": word.english if word else "",
            }

        return {
            "topic": self.topic,
            "message": self.message,
            "steps": [{**asdict(step), **words(step)} for step in self.steps],
        }


def checked(plan: Plan, learner: Learner, course: Course) -> Plan:
    """Keep only the steps that are possible.

    A language model can invent words or mix up what the learner already has.
    The app must never teach a word that is in neither list."""
    steps, seen = [], set()
    for step in plan.steps:
        # Some models write 猫 (māo, cat) where only 猫 is asked.
        word = "".join(filter(is_han, step.word)) if step.kind != "review" else ""
        possible = {
            "review": learner.due > 0,
            "find": word in course.words and learner.word(word) is None,
        }.get(step.kind, step.kind in KINDS and learner.word(word) is not None)
        if possible and (step.kind, word) not in seen:
            seen.add((step.kind, word))
            steps.append(Step(step.kind, _short(step.reason), word))
    if not steps:
        raise BadPlan("The plan has no possible step.")
    return Plan(_short(plan.topic, 40), _short(plan.message), tuple(steps[:MAX_STEPS]))


def _short(text: str, limit: int = MAX_TEXT) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def simple_plan(learner: Learner, course: Course) -> Plan:
    """A plan from fixed rules, for when no language model can be reached."""
    if not learner.words:
        return Plan(
            "First words",
            "Welcome! Photograph a few things around you to start.",
            tuple(
                Step("find", f"Look for a {course.words[han].english}.", han)
                for han in FIRST_WORDS
            ),
        )
    steps = []
    if learner.due:
        count = "1 word is" if learner.due == 1 else f"{learner.due} words are"
        steps.append(Step("review", f"{count} ready to review."))
    if learner.hardest:
        writing, speaking = learner.writing_average, learner.pronunciation_average
        # Practise what is weaker, or what was never tried.
        speak = speaking is None or (writing is not None and speaking <= writing)
        steps.append(
            Step(
                "speak" if speak else "write",
                "You found this word difficult.",
                learner.hardest[0],
            )
        )
    topic = "Something new"
    for category, _ in learner.interests:
        new = [w for w in course.in_category(category) if not learner.word(w.han)]
        if new:
            topic = category.capitalize()
            steps.append(
                Step("find", f"It goes with your {category} words.", new[0].han)
            )
            break
    if not steps:
        weakest = min(learner.words, key=lambda w: w.strength)
        steps.append(Step("write", "Keep this word fresh.", weakest.han))
    return Plan(topic, "Here is a short lesson for today.", tuple(steps))
