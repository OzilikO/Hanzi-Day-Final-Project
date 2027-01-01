"""Combine Azure's syllable scores with our tone check into one result.

The first version of the check. Now the fallback for computers without the
speech models, and the baseline that ensemble.py is compared with.

For every character of the word:

    segment score = Azure's accuracy for that syllable (consonant + vowel)
    tone score    = how well the pitch curve matches the spoken tone (tones.py)
    score         = 0.4 * segment + 0.6 * tone, but never above the segment
                    score when the sounds themselves failed, and a fail when
                    both tone checks agree another tone was said

Azure also says *where* each syllable is in the recording, so the pitch is cut
at those times before the tone check. The JSON matches the app's contract:
word, overall_score and one entry per syllable (status good / warn / fail).
"""

import numpy as np

from .pitch import median_smooth, to_semitones, track_pitch
from .syllables import NEUTRAL, Syllable, is_han, syllables_for
from .tones import judge_tone

SEGMENT_WEIGHT, TONE_WEIGHT = 0.4, 0.6
GOOD, WARN = 85, 55  # score >= 85 good, 55-84 warn, below 55 fail
METHOD = "pitch rules"
TICKS_PER_SECOND = 10_000_000  # Azure times are in 100-nanosecond ticks


class NoSpeech(ValueError):
    """Azure heard no speech in the recording."""


def status_for(score: float) -> str:
    if score >= GOOD:
        return "good"
    return "warn" if score >= WARN else "fail"


def azure_syllables(assessment: dict) -> list[dict]:
    """One entry per character Azure heard: character, time and accuracy.

    Extra words the user said (ErrorType "Insertion") are left out; words they
    skipped ("Omission") are kept with no time, so they can be reported."""
    if assessment.get("RecognitionStatus") != "Success" or not assessment.get("NBest"):
        raise NoSpeech("No speech was heard. Hold the button and say the word.")
    found = []
    for word in assessment["NBest"][0].get("Words", []):
        error = word.get("ErrorType", "None")
        if error == "Insertion":
            continue
        chars = [c for c in word.get("Word", "") if is_han(c)]
        for han, part in zip(chars, _per_character(word, len(chars)), strict=True):
            found.append(
                {
                    "han": han,
                    "offset": part.get("Offset"),
                    "duration": part.get("Duration"),
                    "accuracy": float(part.get("AccuracyScore", 0.0)),
                    "missing": error == "Omission" or part.get("Offset") is None,
                }
            )
    return found


def _per_character(word: dict, count: int) -> list[dict]:
    """Azure's timing for each character of one word.

    For Mandarin every "phoneme" is one syllable with its tone ("hao 3"), so
    the phonemes are used. The "Syllables" list can join characters: for 你好
    it had one entry "你好", because of the 3 + 3 tone change."""
    for key in ("Phonemes", "Syllables"):
        parts = word.get(key) or []
        if len(parts) == count:
            return parts
    # Unknown layout: share the word's time equally between its characters.
    if word.get("Offset") is None or not count:
        return [{} for _ in range(count)]
    step = word["Duration"] / count
    accuracy = word.get("AccuracyScore", 0.0)
    return [
        {
            "Offset": word["Offset"] + i * step,
            "Duration": step,
            "AccuracyScore": accuracy,
        }
        for i in range(count)
    ]


def match(syllables: list[Syllable], found: list[dict]) -> list[dict | None]:
    """Pair each character of the word with Azure's syllable for it."""
    matched, start = [], 0
    for syllable in syllables:
        hit = None
        for i in range(start, len(found)):
            if found[i]["han"] == syllable.han:
                hit, start = found[i], i + 1
                break
        matched.append(hit)
    return matched


def sandhi_hint(syllable: Syllable) -> str | None:
    if syllable.tone == syllable.surface_tone:
        return None
    if syllable.han == "不":
        reason = "不 changes before a 4th tone"
    elif syllable.han == "一":
        reason = "一 changes before another tone"
    else:
        reason = "a 3rd tone before another 3rd tone becomes a 2nd tone"
    return f"Said as tone {syllable.surface_tone} here: {reason}."


def grade(word: str, samples: np.ndarray, assessment: dict) -> dict:
    syllables = syllables_for(word)
    matched = match(syllables, azure_syllables(assessment))

    times, f0 = track_pitch(samples)
    voiced = f0[~np.isnan(f0)]
    reference_hz = float(np.median(voiced)) if len(voiced) else np.nan
    semitones = median_smooth(to_semitones(f0, reference_hz))
    alone = len(syllables) == 1

    results = []
    for syllable, azure in zip(syllables, matched, strict=True):
        if azure is None or azure["missing"]:
            results.append(missing_result(syllable))
            continue
        start = azure["offset"] / TICKS_PER_SECOND
        end = start + azure["duration"] / TICKS_PER_SECOND
        piece = semitones[(times >= start) & (times < end)]
        result = _grade_syllable(
            syllable, azure["accuracy"], piece, alone, first=not results
        )
        # Azure gives no time for the vowel: about a third is the consonant.
        vowel = start + 0.3 * (end - start)
        result["time"] = {"start": start, "vowel": vowel, "end": end}
        results.append(result)

    overall = round(float(np.mean([r["score"] for r in results])))
    best = assessment["NBest"][0]
    return {
        "word": "".join(s.han for s in syllables),
        "method": METHOD,
        "overall_score": overall,
        "status": status_for(overall),
        "heard": best.get("Lexical") or best.get("Display", ""),
        "azure": {
            "pronunciation": best.get("PronScore"),
            "accuracy": best.get("AccuracyScore"),
            "fluency": best.get("FluencyScore"),
            "completeness": best.get("CompletenessScore"),
        },
        "syllables": results,
    }


def _grade_syllable(
    syllable: Syllable,
    segment: float,
    piece: np.ndarray,
    alone: bool,
    first: bool,
) -> dict:
    result = base_result(syllable)
    result["segment_score"] = round(segment)

    if syllable.surface_tone == NEUTRAL:
        # A neutral tone has no shape of its own: it is short and light, and
        # its pitch depends on the syllable before. Only the sounds are graded.
        score = segment
        result.update(tone_score=None, closest_tone=None, probabilities={}, issue=None)
    else:
        tone = judge_tone(
            piece, syllable.surface_tone, syllable.final, alone, first=first
        )
        tone_score = tone.score if tone.score is not None else 0
        score = SEGMENT_WEIGHT * segment + TONE_WEIGHT * tone_score
        if segment < WARN:  # wrong sounds: a good tone cannot save the syllable
            score = min(score, segment)
        wrong_tone = tone.closest_tone not in (None, syllable.surface_tone)
        if wrong_tone and tone.issue:  # both checks agree: another tone was said,
            score = min(score, WARN - 1)  # which changes the word's meaning
        result.update(
            tone_score=tone.score,
            closest_tone=tone.closest_tone,
            probabilities={str(t): p for t, p in tone.probabilities.items()},
            issue=tone.issue,
            f0_norm=tone.f0_norm,
            target_norm=tone.target_norm,
        )

    score = round(score)
    result["score"] = score
    result["status"] = status_for(score)
    result["feedback"] = _feedback(syllable, segment, score, result)
    return result


def _feedback(syllable: Syllable, segment: float, score: int, result: dict) -> str:
    if segment < WARN:
        return (
            f"the sounds of {syllable.pinyin} were not clear. "
            "Listen to the model and try again."
        )
    if result["issue"]:
        return result["issue"]
    closest = result["closest_tone"]
    if closest is not None and closest != syllable.surface_tone:
        return (
            f"sounded closer to tone {closest}. "
            f"Make the tone {syllable.surface_tone} shape clearer."
        )
    if score >= GOOD:
        return "good"
    if segment < GOOD:
        return f"right tone, but the sounds of {syllable.pinyin} need more care."
    return "right tone, but not very clear. Exaggerate the shape a little."


def base_result(syllable: Syllable) -> dict:
    return {
        "han": syllable.han,
        "pinyin": syllable.pinyin,
        "target_tone": syllable.tone,
        "surface_tone": syllable.surface_tone,
        "sandhi": sandhi_hint(syllable),
        "time": None,
        "f0_norm": [],
        "target_norm": [],
    }


def missing_result(syllable: Syllable) -> dict:
    return {
        **base_result(syllable),
        "segment_score": 0,
        "tone_score": None,
        "closest_tone": None,
        "probabilities": {},
        "issue": None,
        "score": 0,
        "status": "fail",
        "feedback": f"{syllable.han} ({syllable.pinyin}) was missing. "
        "Say every character.",
    }
