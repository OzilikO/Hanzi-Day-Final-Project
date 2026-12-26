"""Grade the pitch curve of one syllable against the tone it should have.

Two parts:

1. Template comparison: the curve is compared with the ideal shape of each tone
   (distance in semitones). Closer shapes get a higher probability, which gives
   the "70% tone 3, 20% tone 2" style result and the closest tone. The score
   is the probability of the target tone, or how close the curve is to the
   ideal shape when the target is also the closest tone (so a clean tone 1 is
   not pulled down just because a gently stretched tone 3 also looks flat).
2. Rules: a few measurements of the curve (how much it rises, falls or dips)
   explain *what* went wrong, e.g. "tone 3 too flat".

Coarticulation: a syllable's edges are shaped by its neighbours. Near the end
the voice already moves towards the next tone (bēi bends down before the light
zi of 杯子), and the start still carries the end of the previous tone. So:

- the last 15% of every syllable except the word's last one, and the first
  15% of every syllable except the first one, count only a fifth as much in
  the template comparison;
- the rules ignore those parts too, except the start of a 3rd tone, because
  the 3rd tone's drop happens right at its start.

The thresholds are first guesses from the usual description of Mandarin tones
(Chao tone numbers 55, 35, 214, 51). They are constants so they can be tuned
with real recordings.
"""

from dataclasses import dataclass

import numpy as np

POINTS = 20  # every curve is resampled to 20 points
MIN_VOICED_FRAMES = 5  # 50 ms of voice; less is not enough to judge a tone
SIGMA = 0.75  # semitones; the closest tone shapes are only ~1.4 st apart
CLOSENESS = 1.0  # semitones; shape error at which closeness falls to 61%
DISPLAY_RANGE = 8.0  # semitones mapped to -1..1 for the app's pitch graph
HEAD = 0.15  # start of a syllable that still comes from the previous tone
TAIL = 0.15  # end of a syllable that already moves to the next tone
EDGE_WEIGHT = 0.2  # how much those parts count (1 = as much as the rest)

_t = np.linspace(0.0, 1.0, POINTS)
_head = _t < HEAD  # first 3 of 20 points
_tail = _t > 1.0 - TAIL  # last 3 of 20 points


# A 3rd tone drops early and then stays low (measured on Azure's Mandarin
# voice: guǒ fell 250 -> 167 Hz, most of it in the first half).
_low_early = -5.0 * (1 - np.exp(-5 * _t)) / (1 - np.exp(-5))

# Ideal shapes in semitones. Only the shape matters: the mean is removed and
# each template may be stretched to the size of the user's movement.
TEMPLATES = {
    1: np.zeros(POINTS),  # 55: high and level
    2: -3.0 + 6.0 * _t**1.3,  # 35: rising
    # 214 at the end of a word: low, then a small rise (often missing in speech)
    "3_final": _low_early + 1.5 * np.clip((_t - 0.6) / 0.4, 0, 1) ** 2,
    "3_middle": _low_early,  # 21 inside a word: low only
    "3_alone": np.interp(_t, [0.0, 0.45, 1.0], [0.0, -3.0, 2.5]),  # 214 alone
    4: 3.5 - 8.0 * _t**1.8,  # 51: high, and the fall speeds up to the end
}
STRETCH = (0.85, 1.4)  # how much a template may be scaled to the user's curve


@dataclass(frozen=True)
class ToneResult:
    target_tone: int
    closest_tone: int | None
    probabilities: dict[int, float]  # tone 1-4 -> 0..1
    score: int | None  # 0-100, see the module docstring
    issue: str | None  # what went wrong, None if the shape fits
    f0_norm: list[float]  # the user's curve for the graph, -1..1
    target_norm: list[float]  # the ideal curve for the graph, -1..1


def resample(semitones: np.ndarray) -> np.ndarray | None:
    """The voiced part of a syllable as POINTS values, or None if too short."""
    voiced = semitones[~np.isnan(semitones)]
    if len(voiced) < MIN_VOICED_FRAMES:
        return None
    positions = np.linspace(0.0, 1.0, len(voiced))
    return np.interp(_t, positions, voiced)


def templates_for(tone: int, final: bool, alone: bool = False) -> list[np.ndarray]:
    """The allowed shapes of a tone at this place in the word."""
    if tone != 3:
        return [TEMPLATES[tone]]
    if alone:  # a one-syllable word: full dip and rise, or ending low
        return [TEMPLATES["3_alone"], TEMPLATES["3_final"], TEMPLATES["3_middle"]]
    if final:  # end of a word: the small rise is often left out
        return [TEMPLATES["3_final"], TEMPLATES["3_middle"]]
    return [TEMPLATES["3_middle"]]


def point_weights(first: bool, final: bool) -> np.ndarray:
    """How much each point counts: the start of a syllable that follows
    another one and the end of a syllable that is followed by one count less."""
    weights = np.ones(POINTS)
    if not first:
        weights[_head] = EDGE_WEIGHT
    if not final:
        weights[_tail] = EDGE_WEIGHT
    return weights / weights.sum()


def fit(
    curve: np.ndarray, template: np.ndarray, weights: np.ndarray
) -> tuple[float, np.ndarray]:
    """Weighted RMS distance (semitones) after moving the template to the
    curve's height and stretching it to the size of the curve's movement.
    Returns the distance and the fitted template."""
    center = float(weights @ curve)
    shape = curve - center
    template = template - float(weights @ template)
    energy = float(weights @ template**2)
    scale = 1.0
    if energy > 0:
        scale = float(np.clip((weights * shape) @ template / energy, *STRETCH))
    fitted = scale * template
    distance = float(np.sqrt(weights @ (shape - fitted) ** 2))
    return distance, fitted + center


def best_fit(curve: np.ndarray, tone: int, final: bool, alone: bool, first: bool):
    weights = point_weights(first, final)
    return min(
        (fit(curve, t, weights) for t in templates_for(tone, final, alone)),
        key=lambda r: r[0],
    )


def tone_distances(
    curve: np.ndarray, final: bool, alone: bool = False, first: bool = True
) -> dict[int, float]:
    return {
        tone: best_fit(curve, tone, final, alone, first)[0] for tone in (1, 2, 3, 4)
    }


def tone_probabilities(distances: dict[int, float]) -> dict[int, float]:
    weights = {t: np.exp(-(d**2) / (2 * SIGMA**2)) for t, d in distances.items()}
    total = sum(weights.values())
    return {t: round(float(w / total), 3) for t, w in weights.items()}


def find_issue(
    curve: np.ndarray, tone: int, final: bool, alone: bool = False, first: bool = True
) -> str | None:
    """Explain what is wrong with the shape, or None if it fits the tone."""
    keep = np.ones(POINTS, dtype=bool)
    if not final:  # the tail already moves to the next syllable's tone
        keep &= ~_tail
    # The start of a 3rd tone is kept: its drop happens right there.
    if not first and tone != 3:  # the start still comes from the previous tone
        keep &= ~_head
    curve = curve[keep]
    n = len(curve)
    start, end = curve[:3].mean(), curve[-3:].mean()
    low, low_at = curve.min(), curve.argmin() / (n - 1)
    change = end - start  # + rises, - falls
    span = curve.max() - low  # how much the pitch moves at all
    dip = start - low  # how far it goes down from the start
    rise_after_dip = end - low
    middle = curve[n // 2 - 1 : n // 2 + 1].mean()
    early_fall, late_fall = start - middle, middle - end  # 3rd: early, 4th: late

    if tone == 1:
        if span < 2.5 and abs(change) < 2:
            return None
        if change <= -2:
            return "tone 1 drifted down. Hold it steady and high."
        if change >= 2:
            return "tone 1 rose. Keep it level and high."
        return "tone 1 wobbled. Keep it level and high."

    if tone == 2:
        if dip >= 2 and 0.2 < low_at < 0.8 and rise_after_dip >= 2:
            return "tone 2 dipped like tone 3. Start rising sooner."
        if change >= 3:
            return None
        if change >= 1:
            return "tone 2 didn't rise enough."
        if change <= -2:
            return "tone 2 fell instead of rising. Let your voice go up."
        return "tone 2 too flat. Let your voice rise."

    if tone == 3:
        # A rise at the end is welcome but not required: speakers often end a
        # 3rd tone low and creaky. Inside a word only the low part is spoken.
        if span < 2:
            if final:
                return "tone 3 too flat. Let your voice dip and rise."
            return "tone 3 too flat. Let your voice go low."
        # Said alone, a 3rd tone may dip only a little before a big rise.
        if dip < (0.5 if alone else 1) and change >= 2:
            return "tone 3 sounded closer to tone 2. Dip lower before rising."
        if alone and dip >= 0.5 and rise_after_dip >= 2:
            return None
        if dip < 2:
            return "tone 3 needs a lower dip. Let your voice dip and rise."
        if late_fall > 2 and late_fall > early_fall:
            return "tone 3 fell like tone 4. Drop early, then stay low."
        return None

    if tone == 4:
        if change > -2:
            return "tone 4 didn't fall. Start high and drop."
        if change > -4:
            return "tone 4 needs a quicker, steeper drop."
        if early_fall > 2 * max(late_fall, 0.5) and late_fall < 1:
            return "tone 4 levelled off low like tone 3. Keep falling to the end."
        return None

    raise ValueError(f"Unknown tone {tone}")


def judge_tone(
    semitones: np.ndarray,
    tone: int,
    final: bool,
    alone: bool = False,
    first: bool = True,
) -> ToneResult:
    """Grade one syllable. `semitones` is its pitch relative to the speaker;
    `final` = last syllable of the word, `alone` = the word has one syllable."""
    curve = resample(semitones)
    if curve is None:
        return ToneResult(
            tone,
            None,
            {},
            None,
            "couldn't hear a clear voice. Say it a bit louder.",
            [],
            [],
        )
    curve = np.convolve(np.pad(curve, 1, mode="edge"), np.ones(3) / 3, mode="valid")
    distances = tone_distances(curve, final, alone, first)
    probabilities = tone_probabilities(distances)
    closest = min(distances, key=distances.get)
    score = probabilities[tone]
    if closest == tone:
        closeness = np.exp(-(distances[tone] ** 2) / (2 * CLOSENESS**2))
        score = max(score, float(closeness))
    target = best_fit(curve, tone, final, alone, first)[1]
    return ToneResult(
        target_tone=tone,
        closest_tone=closest,
        probabilities=probabilities,
        score=round(100 * score),
        issue=find_issue(curve, tone, final, alone, first),
        f0_norm=_for_display(curve),
        target_norm=_for_display(target),
    )


def _for_display(curve: np.ndarray) -> list[float]:
    scaled = np.clip(curve / DISPLAY_RANGE, -1.0, 1.0)
    return [round(float(v), 2) for v in scaled]
