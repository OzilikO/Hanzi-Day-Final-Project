"""Do the lips have the right shape for the sounds of a word?

The app watches the lips with MediaPipe's face model and sends three numbers per
camera picture, no pictures. Two shapes can be told apart well enough:

- "round": the lips are pushed forward for u, ü and o (also in ou, ong, ui ...),
- "closed": both lips touch for b, p and m.

Wide open lips for a and spread lips for i could not be told from other vowels,
so nothing is said about them. The limits were chosen with videos of two native
speakers, see evaluate_lips.py and docs/report-notes.md. The result is a hint
next to the score; it does not change the score.
"""

import json
import math
from dataclasses import dataclass

import numpy as np

from .phonetics import FINALS, INITIALS, Sounds, sounds_for

PUCKER = 0.05  # MediaPipe's "mouthPucker" (0-1): from here on the lips are round
NARROW = 0.95  # or the mouth is this narrow, compared with the resting mouth
CLOSED = 0.04  # gap between the lips, compared with the distance of the eyes
MIN_PICTURES = 2
MAX_PICTURES = 1000

ROUND_FINALS = "ㄨㄩㄛㄡ"
LIP_INITIALS = "ㄅㄆㄇ"
NOT_SEEN = "Your lips were not in the picture. Look at the phone while you speak."


class BadLips(ValueError):
    """The app sent lips that can't be read."""


@dataclass(frozen=True)
class LipTrack:
    """One value per camera picture."""

    time: np.ndarray  # seconds from the start of the recording
    pucker: np.ndarray
    width: np.ndarray  # 1 = the resting mouth
    gap: np.ndarray

    @classmethod
    def from_json(cls, text: str) -> "LipTrack":
        """{"resting_width": 0.58, "pictures": [[time, pucker, width, gap], ...]}"""
        try:
            data = json.loads(text)
            resting = float(data["resting_width"])
            rows = [[float(value) for value in row] for row in data["pictures"]]
        except (ValueError, TypeError, KeyError) as error:
            raise BadLips("The field 'lips' can't be read.") from error
        numbers = [resting, *(value for row in rows for value in row)]
        if (
            resting <= 0
            or len(rows) > MAX_PICTURES
            or any(len(row) != 4 for row in rows)
            or not all(map(math.isfinite, numbers))
        ):
            raise BadLips("The field 'lips' has wrong values.")
        time, pucker, width, gap = np.array(rows).reshape(-1, 4).T
        return cls(time, pucker, width / resting, gap)

    def between(self, start: float, end: float) -> "LipTrack":
        inside = (self.time >= start) & (self.time <= end)
        return LipTrack(
            self.time[inside], self.pucker[inside], self.width[inside], self.gap[inside]
        )


def shapes_for(sounds: Sounds) -> list[str]:
    shapes = []
    if sounds.initial and sounds.initial in LIP_INITIALS:
        shapes.append("closed")
    if any(part in sounds.final for part in ROUND_FINALS):
        shapes.append("round")
    return shapes


def has_shape(shape: str, lips: LipTrack) -> tuple[bool, float] | None:
    """Was the shape there, and when was it clearest? None: too few pictures."""
    if len(lips.time) < MIN_PICTURES:
        return None
    if shape == "closed":
        best = int(lips.gap.argmin())
        return bool(lips.gap[best] <= CLOSED), float(lips.time[best])
    ok = lips.pucker.max() >= PUCKER or lips.width.min() <= NARROW
    # 0.1 of pucker is about as clear as a mouth that is 5% narrower.
    best = int((lips.pucker + 2 * (1 - lips.width)).argmax())
    return bool(ok), float(lips.time[best])


def add_lips(result: dict, lips: LipTrack) -> None:
    """Add to every graded syllable what the lips did: a list of shapes, empty
    when the syllable needs no special shape."""
    times = [syllable["time"] for syllable in result["syllables"]]
    for i, sounds in enumerate(sounds_for(result["word"])):
        found = result["syllables"][i]["lips"] = []
        if times[i] is None:  # the syllable was not heard
            continue
        for shape in shapes_for(sounds):
            ok, at = look(shape, i, times, lips) or (None, None)
            found.append(
                {"shape": shape, "ok": ok, "at": at, "tip": _tip(shape, ok, sounds)}
            )


def look(
    shape: str, i: int, times: list[dict | None], lips: LipTrack
) -> tuple[bool, float] | None:
    """Did syllable i have the shape? The lips move a little before the sound, and
    the clocks of camera and microphone can differ a little, so this looks at a
    longer time than the sound. Not much longer: the lips of the next sound count
    too then (measured with evaluate_lips.py)."""
    time = times[i]
    before = next((t["end"] for t in reversed(times[:i]) if t), -math.inf)
    after = next((t["vowel"] for t in times[i + 1 :] if t), math.inf)
    if shape == "closed":
        start, end = max(time["start"] - 0.2, before - 0.1), time["vowel"]
    else:
        start = max(time["vowel"] - 0.1, before - 0.05)
        end = min(time["end"] + 0.15, after)
    return has_shape(shape, lips.between(start, end))


def _tip(shape: str, ok: bool | None, sounds: Sounds) -> str:
    if ok is None:
        return NOT_SEEN
    if shape == "closed":
        initial = INITIALS[sounds.initial]
        if ok:
            return f"Lips closed for {initial}: good."
        return f"Press both lips together before {initial}, then open them."
    final = FINALS[sounds.final]
    if ok:
        return f"Round lips for {final}: good."
    if "ㄩ" in sounds.final:
        return (
            f"Make your lips round for {final}: say a long “ee”, keep your tongue "
            "there, and push your lips forward as if you whistle."
        )
    return f"Push your lips forward into a small circle for {final}."
