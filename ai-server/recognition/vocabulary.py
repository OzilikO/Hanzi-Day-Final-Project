"""Turns the English label of a model into a Chinese word to learn."""

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from recognition.base import Detection

VOCABULARY_FILE = Path(__file__).resolve().parent / "coco_words.json"


@dataclass(frozen=True)
class Word:
    han: str  # simplified Chinese characters
    py: str  # pinyin with tone marks
    en: str  # English meaning shown to the learner


class Vocabulary:
    def __init__(self, words: dict[str, Word]):
        self.words = words

    @classmethod
    def load(cls, path: Path = VOCABULARY_FILE) -> "Vocabulary":
        raw = json.loads(path.read_text(encoding="utf-8"))
        return cls({label: Word(**entry) for label, entry in raw.items()})

    def lookup(self, label: str) -> Word | None:
        return self.words.get(label)

    def guesses(self, detections: list[Detection], limit: int = 3) -> list[dict]:
        """The best different words for the detections, best first.

        A photo can contain the same kind of object twice (two cups), so only
        the best detection of each label is kept. Labels without a Chinese word
        are skipped.
        """
        best: dict[str, Detection] = {}
        for detection in detections:
            if self.lookup(detection.label) is None:
                continue
            kept = best.get(detection.label)
            if kept is None or detection.score > kept.score:
                best[detection.label] = detection

        ranked = sorted(best.values(), key=lambda d: d.score, reverse=True)
        return [
            {
                "label": d.label,
                **asdict(self.lookup(d.label)),
                "score": round(d.score, 3),
                "box": asdict(d.box) if d.box else None,
            }
            for d in ranked[:limit]
        ]
