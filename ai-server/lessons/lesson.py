"""The lesson of one word: measure word, example sentence and characters."""

import json
from dataclasses import dataclass
from pathlib import Path

from pypinyin import Style, lazy_pinyin

from pronunciation.syllables import is_han, syllables_for

FOLDER = Path(__file__).resolve().parent
EXAMPLES_FILE = FOLDER / "examples.txt"
CHARACTERS_FILE = FOLDER / "characters.json"


@dataclass(frozen=True)
class Example:
    category: str  # group of the object, e.g. "kitchen"
    measure: str  # measure word: 一个杯子
    sentence: str
    english: str


def load_examples(path: Path = EXAMPLES_FILE) -> dict[str, Example]:
    examples = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            word, *rest = line.split("|")
            examples[word] = Example(*rest)
    return examples


def sentence_pinyin(sentence: str) -> str:
    """我喜欢看书。 -> wǒ xǐ huan kàn shū (one syllable per character)."""
    han = "".join(c for c in sentence if is_han(c))
    syllables = lazy_pinyin(han, style=Style.TONE)
    # Written pinyin keeps yī; pypinyin changes it in some words only (yí gè).
    syllables = ["yī" if c == "一" else s for c, s in zip(han, syllables, strict=True)]
    return " ".join(syllables).replace("nǎ ér", "nǎr")


class LessonBook:
    def __init__(self, examples: dict[str, Example], characters: dict[str, dict]):
        self.examples = examples
        self.characters = characters

    @classmethod
    def load(cls) -> "LessonBook":
        characters = json.loads(CHARACTERS_FILE.read_text(encoding="utf-8"))
        return cls(load_examples(), characters)

    def category(self, word: str) -> str:
        example = self.examples.get(word)
        return example.category if example else ""

    def lesson(self, word: str) -> dict:
        """What the app teaches about the word. A word the learner typed may
        have no example (None) and characters without strokes (empty lists)."""
        syllables = syllables_for(word)
        text = "".join(s.han for s in syllables)
        example = self.examples.get(text)
        return {
            "word": text,
            "category": self.category(text),
            "syllables": [
                {
                    "han": s.han,
                    "pinyin": s.pinyin,
                    "tone": s.tone,
                    "surface_tone": s.surface_tone,
                }
                for s in syllables
            ],
            "measure": example
            and {
                "han": f"一{example.measure}{text}",
                "pinyin": sentence_pinyin(f"一{example.measure}{text}"),
                "word": example.measure,
            },
            "example": example
            and {
                "han": example.sentence,
                "pinyin": sentence_pinyin(example.sentence),
                "english": example.english,
            },
            "characters": [self._character(s) for s in syllables],
        }

    def _character(self, syllable) -> dict:
        data = self.characters.get(syllable.han, {})
        return {
            "han": syllable.han,
            "pinyin": syllable.pinyin,
            "meaning": data.get("meaning", ""),
            "radical": data.get("radical", ""),
            "parts": data.get("parts", ""),
            "origin": data.get("origin", ""),
            "strokes": data.get("strokes", []),
            "medians": data.get("medians", []),
            "groups": data.get("groups", []),
        }
