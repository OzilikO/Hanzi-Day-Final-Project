"""The syllables of a Chinese word and the tone each one should be spoken with.

The dictionary tone is not always the spoken tone. Mandarin changes some tones
next to others ("tone sandhi"), and the tone check must grade the spoken one:

- 3 + 3 -> 2 + 3: in a run of 3rd tones, all but the last become 2nd tones
  (你好 nǐ hǎo is spoken ní hǎo).
- 不 bù becomes bú before a 4th tone (不是 bú shì).
- 一 yī becomes yí before a 4th tone and yì before tones 1-3 (一个 yí gè),
  but stays yī at the end of a word (第一 dì yī).

pypinyin already applies the 不 and 一 rules for common words; the code below
applies them for all words, and adds the 3 + 3 rule.
"""

from dataclasses import dataclass

from pypinyin import Style, pinyin

NEUTRAL = 5


@dataclass(frozen=True)
class Syllable:
    han: str  # the character, e.g. "果"
    pinyin: str  # with tone mark, e.g. "guǒ"
    tone: int  # tone as written in pinyin: 1-4, 5 = neutral
    surface_tone: int  # tone actually spoken after the sandhi rules
    final: bool  # last syllable of the word (matters for the 3rd tone)


def is_han(char: str) -> bool:
    return "\u4e00" <= char <= "\u9fff"


def syllables_for(word: str) -> list[Syllable]:
    chars = [c for c in word if is_han(c)]
    if not chars:
        raise ValueError("The word must contain Chinese characters.")
    text = "".join(chars)
    marks = [p[0] for p in pinyin(text, style=Style.TONE)]
    numbered = pinyin(text, style=Style.TONE3, neutral_tone_with_five=True)
    tones = [int(p[0][-1]) if p[0][-1].isdigit() else NEUTRAL for p in numbered]
    surface = spoken_tones(chars, tones)
    last = len(chars) - 1
    return [
        Syllable(han, mark, tone, spoken, i == last)
        for i, (han, mark, tone, spoken) in enumerate(
            zip(chars, marks, tones, surface, strict=True)
        )
    ]


def spoken_tones(chars: list[str], tones: list[int]) -> list[int]:
    """Apply the tone sandhi rules to the written tones."""
    surface = list(tones)
    for i, char in enumerate(chars):
        following = tones[i + 1] if i + 1 < len(tones) else None
        if following is None or following == NEUTRAL:
            continue
        if char == "不" and tones[i] == 4 and following == 4:
            surface[i] = 2
        elif char == "一" and tones[i] == 1:
            surface[i] = 2 if following == 4 else 4

    # 3 + 3 -> 2 + 3, for every run of 3rd tones.
    i = 0
    while i < len(surface):
        if surface[i] != 3:
            i += 1
            continue
        end = i
        while end + 1 < len(surface) and surface[end + 1] == 3:
            end += 1
        for k in range(i, end):
            surface[k] = 2
        i = end + 1
    return surface
