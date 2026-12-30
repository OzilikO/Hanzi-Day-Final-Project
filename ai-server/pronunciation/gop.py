"""Goodness of Pronunciation (GOP) from the output of the phonetic model.

1. Forced alignment (torchaudio): the word is known, so the only question is
   *when* each sound was said. The five tones of a final are added up first, so
   a wrong tone does not move the borders.
2. Tones: inside the final's time span, how is the probability divided between
   the five tones of this final? That gives a probability for every tone, and
   the tone GOP: log P(target tone) - max log P(other tones).
3. Sounds: inside the span, how probable is the expected sound compared with
   the best other one?
"""

from dataclasses import dataclass

import numpy as np

from .phonetics import TONES, Sounds
from .speech_models import Emission

FLOOR = 1e-10


class CannotAlign(ValueError):
    """The recording is too short for the word."""


@dataclass(frozen=True)
class SoundScore:
    probability: float  # 0-1, of the expected sound against the best other one
    heard: str | None  # the best sound in this place (Bopomofo, without tone)
    start: float  # seconds
    end: float


@dataclass(frozen=True)
class SyllableScore:
    tones: dict[int, float]  # tone 1-5 -> 0..1, together 1
    initial: SoundScore | None  # None: the syllable has no initial
    final: SoundScore

    @property
    def heard_tone(self) -> int:
        return max(self.tones, key=self.tones.get)

    def tone_gop(self, target: int) -> float:
        others = max(p for tone, p in self.tones.items() if tone != target)
        return float(np.log(max(self.tones[target], FLOOR) / max(others, FLOOR)))


def without_tones(emission: Emission) -> tuple[np.ndarray, list[str]]:
    """Probabilities per sound; the tones of a final are added up."""
    columns: dict[str, list[int]] = {}
    for symbol, column in emission.symbols.items():
        if column != emission.blank:
            columns.setdefault(symbol.rstrip("12345"), []).append(column)
    probabilities = np.exp(emission.log_probs)
    names = list(columns)
    table = np.stack(
        [probabilities[:, emission.blank]]
        + [probabilities[:, columns[name]].sum(axis=1) for name in names],
        axis=1,
    )
    return table, ["", *names]


def align(table: np.ndarray, targets: list[int]) -> list[tuple[int, int]]:
    """The time span (first row, end row) of every target sound."""
    import torch
    from torchaudio.functional import forced_align, merge_tokens

    log_probs = torch.from_numpy(np.log(np.maximum(table, FLOOR)))[None].float()
    try:
        path, scores = forced_align(log_probs, torch.tensor([targets]), blank=0)
    except RuntimeError as error:
        raise CannotAlign("The recording is too short for this word.") from error
    return [(s.start, s.end) for s in merge_tokens(path[0], scores[0], blank=0)]


def score(
    emission: Emission, word: list[Sounds], seconds: float
) -> list[SyllableScore]:
    table, names = without_tones(emission)
    targets = [
        names.index(sound)
        for syllable in word
        for sound in (syllable.initial, syllable.final)
        if sound
    ]
    spans = iter(align(table, targets))
    per_row = seconds / len(table)
    results = []
    for syllable in word:
        first = next(spans)
        last = next(spans) if syllable.initial else first
        results.append(
            SyllableScore(
                tones=_tones(emission, syllable.final, last),
                initial=_sound(table, names, syllable.initial, first, per_row)
                if syllable.initial
                else None,
                final=_sound(table, names, syllable.final, last, per_row),
            )
        )
    return results


def _tones(emission: Emission, final: str, span: tuple[int, int]) -> dict[int, float]:
    columns = [emission.symbols[f"{final}{tone}"] for tone in TONES]
    mass = np.exp(emission.log_probs[span[0] : span[1], columns]).sum(axis=0) + FLOOR
    return dict(zip(TONES, (mass / mass.sum()).tolist(), strict=True))


def _sound(
    table: np.ndarray,
    names: list[str],
    sound: str,
    span: tuple[int, int],
    per_row: float,
) -> SoundScore:
    mass = table[span[0] : span[1]].sum(axis=0)
    mass[0] = 0  # the blank is no sound
    target = mass[names.index(sound)]
    best = int(mass.argmax())
    others = np.delete(mass, names.index(sound)).max()
    return SoundScore(
        probability=float(target / (target + others + FLOOR)),
        heard=names[best] if mass[best] > FLOOR else None,
        start=span[0] * per_row,
        end=span[1] * per_row,
    )
