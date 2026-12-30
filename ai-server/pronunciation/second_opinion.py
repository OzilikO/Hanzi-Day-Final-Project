"""The IPA model's opinion when the phonetic model heard another consonant.

It is asked one question only: in this place, is it more like the consonant of
the word or like the one the phonetic model heard? The IPA model knows all
languages, so several of its symbols can stand for one Mandarin consonant.
"""

import numpy as np

from .gop import FLOOR, SyllableScore
from .speech_models import Emission

# Bopomofo -> symbols of the IPA model ("." is a curled tongue, "h" a puff)
IPA_SYMBOLS = {
    "ㄅ": ("p", "b"),
    "ㄆ": ("ph",),
    "ㄇ": ("m",),
    "ㄈ": ("f",),
    "ㄉ": ("t", "d"),
    "ㄊ": ("th",),
    "ㄋ": ("n", "nʲ", "ɲ"),
    "ㄌ": ("l",),
    "ㄍ": ("k", "ɡ"),
    "ㄎ": ("kh",),
    "ㄏ": ("x", "h", "ħ"),
    "ㄐ": ("tɕ", "dʒ"),
    "ㄑ": ("tɕh", "tʃ"),
    "ㄒ": ("ɕ",),
    "ㄓ": ("ts.", "dʒ"),
    "ㄔ": ("ts.h", "tʃ"),
    "ㄕ": ("s.", "ʃ"),
    "ㄖ": ("ʐ", "ɹ"),
    "ㄗ": ("ts",),
    "ㄘ": ("tsh",),
    "ㄙ": ("s",),
}
MARGIN = 0.06  # seconds: the two models do not place a sound at the same moment


def consonant_opinion(
    ipa: Emission, syllable: SyllableScore, target: str, seconds: float
) -> float | None:
    """How probable is `target` against the consonant that was heard (0-1)?

    None: the IPA model heard neither of the two."""
    heard = syllable.initial.heard
    if heard not in IPA_SYMBOLS or target not in IPA_SYMBOLS:
        return None
    rows = len(ipa.log_probs) / seconds
    first = max(0, int((syllable.initial.start - MARGIN) * rows))
    last = int((syllable.final.start + MARGIN) * rows) + 1
    window = np.exp(ipa.log_probs[first:last])

    def mass(sound: str, other: str) -> float:
        only = set(IPA_SYMBOLS[sound]) - set(IPA_SYMBOLS[other])
        return float(window[:, [ipa.symbols[s] for s in only]].sum())

    right, wrong = mass(target, heard), mass(heard, target)
    if right + wrong < 0.05:
        return None
    return right / (right + wrong + FLOOR)
