"""The sounds of a syllable, in the symbols of the phonetic speech model.

The model Chuatury/wav2vec2-mms-1b-cmn-phonetic writes Mandarin in Bopomofo:
one symbol for the initial and one for the final with its tone, so 杯子 (bēi zi)
is "ㄅ ㄟ1 ㄗ ㄭ-5". Three details differ from normal Bopomofo (see its model
card):

- "j" is the initial of syllables like yā and yuè (a final with ㄧ or ㄩ and no
  other initial),
- "ㄭ+" is the vowel of zhi, chi, shi, ri,
- "ㄭ-" is the vowel of zi, ci, si.
"""

from dataclasses import dataclass

from pypinyin import Style, pinyin

TONES = (1, 2, 3, 4, 5)  # 5 = neutral

# Bopomofo -> pinyin, to tell the learner what was heard.
INITIALS = dict(
    zip(
        "ㄅㄆㄇㄈㄉㄊㄋㄌㄍㄎㄏㄐㄑㄒㄓㄔㄕㄖㄗㄘㄙ",
        ("b", "p", "m", "f", "d", "t", "n", "l", "g", "k", "h")
        + ("j", "q", "x", "zh", "ch", "sh", "r", "z", "c", "s"),
        strict=True,
    )
)
FINALS = {
    "ㄚ": "a",
    "ㄛ": "o",
    "ㄜ": "e",
    "ㄝ": "ê",
    "ㄞ": "ai",
    "ㄟ": "ei",
    "ㄠ": "ao",
    "ㄡ": "ou",
    "ㄢ": "an",
    "ㄣ": "en",
    "ㄤ": "ang",
    "ㄥ": "eng",
    "ㄦ": "er",
    "ㄧ": "i",
    "ㄧㄛ": "io",
    "ㄧㄚ": "ia",
    "ㄧㄝ": "ie",
    "ㄧㄠ": "iao",
    "ㄧㄡ": "iu",
    "ㄧㄢ": "ian",
    "ㄧㄣ": "in",
    "ㄧㄤ": "iang",
    "ㄧㄥ": "ing",
    "ㄨ": "u",
    "ㄨㄚ": "ua",
    "ㄨㄛ": "uo",
    "ㄨㄞ": "uai",
    "ㄨㄟ": "ui",
    "ㄨㄢ": "uan",
    "ㄨㄣ": "un",
    "ㄨㄤ": "uang",
    "ㄨㄥ": "ong",
    "ㄩ": "ü",
    "ㄩㄝ": "üe",
    "ㄩㄢ": "üan",
    "ㄩㄣ": "ün",
    "ㄩㄥ": "iong",
    "ㄭ+": "i",
    "ㄭ-": "i",
}
_RETROFLEX, _DENTAL = "ㄓㄔㄕㄖ", "ㄗㄘㄙ"
_TONE_MARKS = "ˊˇˋ˙"


@dataclass(frozen=True)
class Sounds:
    initial: str | None  # "ㄅ", "j" or None (e.g. 五 wǔ, 二 èr)
    final: str  # "ㄟ", without the tone


def split(bopomofo: str) -> Sounds:
    """'ㄅㄟ' -> ㄅ + ㄟ, 'ㄓˋ' -> ㄓ + ㄭ+, 'ㄩㄝˋ' -> j + ㄩㄝ."""
    text = bopomofo.strip(_TONE_MARKS)
    if text[0] in INITIALS:
        initial, final = text[0], text[1:]
        if not final:
            final = "ㄭ+" if initial in _RETROFLEX else "ㄭ-"
        return Sounds(initial, final)
    return Sounds("j" if text[0] in "ㄧㄩ" else None, text)


def sounds_for(word: str) -> list[Sounds]:
    """One entry per character of a word that has only Chinese characters."""
    return [split(p[0]) for p in pinyin(word, style=Style.BOPOMOFO)]
