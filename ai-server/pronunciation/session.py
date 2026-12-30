"""The cards of the recording session (/session page).

A native speaker (e.g. a Chinese teacher) reads 50 cards. Each card says
exactly what to say: the word said correctly, or with one tone wrong on
purpose. The label ("said") comes from the card, so nobody has to type tone
numbers, and the recordings become a test set for evaluate_recordings.py.

The cards are in session_tasks.json, so words can be added without code.
"""

import io
import json
import zipfile
from dataclasses import asdict, dataclass
from pathlib import Path

from pypinyin import Style, lazy_pinyin
from pypinyin.contrib.tone_convert import to_tone

from .attempts import Attempt
from .syllables import NEUTRAL, syllables_for

TASKS_FILE = Path(__file__).with_name("session_tasks.json")

TONE_NAMES = {
    1: "tone 1 (high and level)",
    2: "tone 2 (rising)",
    3: "tone 3 (low, dipping)",
    4: "tone 4 (falling)",
    NEUTRAL: "a light neutral tone",
}


@dataclass(frozen=True)
class Task:
    id: str
    section: str
    word: str
    english: str
    pinyin: list[str]  # the correct pinyin, as in a dictionary
    surface: list[int]  # the correct spoken tones (after tone changes)
    said: list[int]  # the tones the card asks for
    say: list[str]  # pinyin of what to say, with those tones
    changed: list[int]  # positions of the syllables said wrong on purpose
    note: str  # one line explaining the card
    speed: str  # "normal" or "fast"
    boundary: str | None  # "gap" / "no gap" before the 2nd syllable

    @property
    def mistake(self) -> bool:
        return bool(self.changed)

    def to_json(self) -> dict:
        return {**asdict(self), "mistake": self.mistake}


def pinyin_with_tones(word: str, tones: list[int]) -> list[str]:
    """老师, [3, 4] -> ['lǎo', 'shì']."""
    bases = lazy_pinyin(word, style=Style.NORMAL)
    return [to_tone(b if t == NEUTRAL else f"{b}{t}") for b, t in zip(bases, tones)]


def sapi_phonemes(word: str, tones: list[int]) -> str:
    """老师, [3, 4] -> 'lao 3 shi 4', how Azure's voice is told the tones."""
    bases = lazy_pinyin(word, style=Style.NORMAL)
    return " ".join(f"{b} {t}" for b, t in zip(bases, tones, strict=True))


def make_task(entry: dict) -> Task:
    syllables = syllables_for(entry["word"])
    surface = [s.surface_tone for s in syllables]
    said = entry.get("said", surface)
    if len(said) != len(syllables) or any(t not in TONE_NAMES for t in said):
        raise ValueError(f"Card {entry['id']}: 'said' must give one tone per syllable")
    changed = [i for i, (a, b) in enumerate(zip(said, surface)) if a != b]
    note = entry.get("note") or _explain(syllables, said, changed)
    return Task(
        id=entry["id"],
        section=entry["section"],
        word="".join(s.han for s in syllables),
        english=entry.get("english", ""),
        pinyin=[s.pinyin for s in syllables],
        surface=surface,
        said=list(said),
        say=pinyin_with_tones(entry["word"], said),
        changed=changed,
        note=note,
        speed=entry.get("speed", "normal"),
        boundary=entry.get("boundary"),
    )


def _explain(syllables, said, changed) -> str:
    if changed:
        return " ".join(
            f"Say {syllables[i].han} with {TONE_NAMES[said[i]]} "
            f"instead of {TONE_NAMES[syllables[i].surface_tone]}."
            for i in changed
        )
    changes = [s for s in syllables if s.tone != s.surface_tone]
    if changes:  # tone sandhi: tell the reader the spoken tone
        return " ".join(
            f"{s.han} is spoken with {TONE_NAMES[s.surface_tone]} here."
            for s in changes
        )
    return ""


def load_tasks(path: Path = TASKS_FILE) -> list[Task]:
    entries = json.loads(path.read_text(encoding="utf-8"))["tasks"]
    tasks = [make_task(entry) for entry in entries]
    ids = [t.id for t in tasks]
    if len(set(ids)) != len(ids):
        raise ValueError("Every card needs its own id")
    return tasks


def recordings_zip(
    attempts: list[Attempt], tasks: list[Task], speaker: str
) -> bytes | None:
    """The speaker's cards as sound files that a teacher can read by name:
    "23 老师 lǎo shì (mistake on purpose).wav". None if there are none."""
    recorded = {
        a.meta.get("task"): a for a in attempts if a.meta.get("speaker") == speaker
    }
    buffer = io.BytesIO()
    count = 0
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for number, task in enumerate(tasks, start=1):
            attempt = recorded.get(task.id)
            if attempt is None:
                continue
            extra = " (mistake on purpose)" if task.mistake else ""
            extra += " (fast)" if task.speed == "fast" else ""
            said = " ".join(task.say)
            archive.writestr(f"{number:02} {task.word} {said}{extra}.wav", attempt.wav)
            count += 1
    return buffer.getvalue() if count else None
