"""The pronunciation check with three ready-made speech models and Azure.

    tone score  = 100 * the phonetic model's probability of the right tone
    sound score = mean of the consonant (phonetic + IPA model) and Azure's
                  accuracy for the syllable
    score       = 0.6 * tone + 0.4 * sound, but not above the sound score when
                  the sounds belong to another syllable altogether

Who decides what:

- PHONETIC finds every syllable in the recording (forced alignment) and gives
  the tone and the consonant.
- IPA is asked for a second opinion when PHONETIC heard another consonant. The
  learner is told about a wrong consonant only if both models and Azure doubt
  it: native recordings showed that one model alone is sometimes wrong.
- Vowels cost no points, because PHONETIC often writes a slightly different
  vowel (iao for ao), also for a native voice. The one exception is u and ü.
- PITCH RULES (tones.py) are asked when a tone 3 was heard as tone 2: a tone 3
  at the end rises again, and the model takes it for a 2 even from a native
  voice. If the two disagree, the learner gets "almost", not "wrong".
- The light tone has no pitch of its own (it follows the syllable before), so
  the model is less sure about it: it is right or "almost", never wrong.
- CHARACTERS writes down what it understood. This is shown, not scored.
- AZURE overrules the models' doubts about the sounds when it has none at all
  (100 points). It knows nothing about tones. It also tells which characters are missing. Without Azure (no key, no
  internet) the models grade alone.

The result has the same JSON as grader.py, which stays as the fallback for a
computer without these models and as the baseline of the report.
"""

import logging
from dataclasses import dataclass

import numpy as np
from pypinyin import lazy_pinyin

from .coach import consonant_advice, tone_advice, tone_tier, vowel_advice
from .gop import CannotAlign, SoundScore, SyllableScore, score
from .grader import (
    GOOD,
    SEGMENT_WEIGHT,
    TICKS_PER_SECOND,
    TONE_WEIGHT,
    NoSpeech,
    azure_syllables,
    base_result,
    match,
    missing_result,
    status_for,
)
from .phonetics import Sounds, sounds_for
from .pitch import median_smooth, to_semitones, track_pitch
from .second_opinion import consonant_opinion
from .speech_models import (
    CHARACTERS,
    IPA,
    PHONETIC,
    SAMPLE_RATE,
    SPEECH_MODELS,
    Emission,
    SpeechModel,
)
from .syllables import NEUTRAL, Syllable, is_han, syllables_for
from .tones import ToneResult, judge_tone

METHOD = "speech models"
NOTHING_WRONG = 100  # Azure's accuracy when it has no doubt at all
# Below this the sounds are not a slip like p for b, but another syllable: 刀 for
# 猫 has the right tone and would still get 74 points. Measured with a native
# voice: right syllables were never below 45, other words mostly below 40.
OTHER_SYLLABLE = 40
IN_DOUBT = 50  # tone score when it can't be said for sure that a tone was wrong

logger = logging.getLogger("hanziday-ai")


@dataclass(frozen=True)
class Heard:
    """What the three models heard in one recording."""

    phonetic: Emission
    ipa: Emission
    characters: Emission


@dataclass(frozen=True)
class Listener:
    phonetic: SpeechModel
    ipa: SpeechModel
    characters: SpeechModel

    @classmethod
    def load(cls) -> "Listener | None":
        """None when the models or the packages for them are not installed."""
        absent = [info.name for info in SPEECH_MODELS if not info.downloaded]
        if absent:
            logger.warning("Speech models not downloaded: %s", ", ".join(absent))
            return None
        try:
            import torchaudio  # noqa: F401  (gop.py needs it later)

            listener = cls(*(SpeechModel(i) for i in (PHONETIC, IPA, CHARACTERS)))
            listener.listen(np.zeros(SAMPLE_RATE))  # the first run is slow
            return listener
        except (ImportError, OSError, RuntimeError) as error:
            # No package, a broken file, or not enough memory. The server must
            # start anyway: the pitch rules take over.
            logger.warning("Speech models are off: %s", error)
            return None

    def listen(self, samples: np.ndarray) -> Heard:
        return Heard(
            self.phonetic.listen(samples),
            self.ipa.listen(samples),
            self.characters.listen(samples),
        )


def grade(
    word: str, samples: np.ndarray, heard: Heard, assessment: dict | None
) -> dict:
    """`assessment` is Azure's answer, or None to grade without Azure."""
    syllables = syllables_for(word)
    han = "".join(s.han for s in syllables)
    if assessment is None:
        if not heard.phonetic.text():
            raise NoSpeech("No speech was heard. Hold the button and say the word.")
        azure = [None] * len(syllables)
    else:
        azure = match(syllables, azure_syllables(assessment))

    seconds = len(samples) / SAMPLE_RATE
    sounds = sounds_for(han)
    try:
        scores = score(heard.phonetic, sounds, seconds)
    except CannotAlign as error:
        raise NoSpeech(f"{error} Say every character.") from error

    curve = _pitch_curve(samples)
    results = []
    for i, syllable in enumerate(syllables):
        skipped = assessment is not None and (azure[i] is None or azure[i]["missing"])
        if skipped and not _was_heard(scores[i]):
            results.append(missing_result(syllable))
            continue
        accuracy = None if azure[i] is None or skipped else azure[i]["accuracy"]
        window = _window(scores[i], azure[i] if accuracy is not None else None)
        pitch = _pitch_opinion(
            syllable, curve, window, len(syllables) == 1, first=i == 0
        )
        result = _grade_syllable(
            syllable, sounds[i], scores[i], heard.ipa, seconds, pitch
        )
        _add_score(result, accuracy)
        result["time"] = _time(scores[i])
        results.append(result)

    text = "".join(c for c in heard.characters.text() if is_han(c))
    if all(r["tone_score"] is None for r in results):  # silence or another word
        hint = f"It sounded like {text}." if text else "Speak closer to the microphone."
        raise NoSpeech(f"{han} was not heard. {hint}")

    overall = round(float(np.mean([r["score"] for r in results])))
    best = assessment["NBest"][0] if assessment else {}
    return {
        "word": han,
        "method": METHOD,
        "overall_score": overall,
        "status": status_for(overall),
        "heard": best.get("Lexical") or best.get("Display") or text,
        "understood": understood(han, text),
        "azure": {
            "pronunciation": best.get("PronScore"),
            "accuracy": best.get("AccuracyScore"),
            "fluency": best.get("FluencyScore"),
            "completeness": best.get("CompletenessScore"),
        }
        if assessment
        else None,
        "syllables": results,
    }


def understood(word: str, text: str) -> dict:
    """Did the character model write the word, or one that sounds like it?"""
    if text == word:
        match_ = "word"
    elif lazy_pinyin(text) == lazy_pinyin(word):
        match_ = "sounds"  # right sounds, other characters: often another tone
    else:
        match_ = "other"
    return {"text": text, "match": match_}


def _was_heard(syllable: SyllableScore) -> bool:
    """Azure skipped this character: did the phonetic model hear it clearly?

    The consonant decides, because the model is less sure about vowels."""
    return (syllable.initial or syllable.final).probability >= 0.5


def _grade_syllable(
    syllable: Syllable,
    sounds: Sounds,
    scored: SyllableScore,
    ipa: Emission,
    seconds: float,
    pitch: ToneResult | None,
) -> dict:
    target = syllable.surface_tone
    tone = scored.heard_tone
    probability = scored.tones[target]
    result = base_result(syllable)
    result.update(
        tone_score=round(100 * probability),
        closest_tone=tone,
        tier=tone_tier(probability, tone == target),
        probabilities={str(t): round(p, 3) for t, p in scored.tones.items()},
        tone_gop=round(scored.tone_gop(target), 2),
        issue=tone_advice(target, scored.tones) if tone != target else None,
        tone_tip=tone_advice(target, scored.tones),
        consonant=_consonant(sounds, scored, ipa, seconds),
        vowel_tip=vowel_advice(sounds, scored.final.heard),
    )
    if pitch:  # to draw the learner's voice and the ideal shape
        result.update(f0_norm=pitch.f0_norm, target_norm=pitch.target_norm)

    if target == NEUTRAL:
        right = tone == NEUTRAL
        result.update(tone_score=100 if right else IN_DOUBT, issue=None)
        if right:
            result.update(tier="clear", tone_tip=None)
    elif (target, tone) == (3, 2) and pitch and pitch.closest_tone == 3:
        result.update(
            tone_score=IN_DOUBT,
            issue=None,
            tone_tip="Tone 2 or 3? It was hard to tell. Go down low first, then rise.",
        )
    return result


def _consonant(
    sounds: Sounds, scored: SyllableScore, ipa: Emission, seconds: float
) -> dict | None:
    """The consonant's probability (0-1) by both models, and the possible tip."""
    if sounds.initial is None:
        return None
    first: SoundScore = scored.initial
    if first.heard == sounds.initial:
        return {"probability": first.probability, "tip": None}
    second = consonant_opinion(ipa, scored, sounds.initial, seconds)
    opinions = [first.probability] + ([] if second is None else [second])
    agree = second is not None and max(opinions) < 0.5
    return {
        "probability": float(np.mean(opinions)),
        "tip": consonant_advice(sounds.initial, first.heard) if agree else None,
    }


def _add_score(result: dict, accuracy: float | None) -> None:
    """Combine tone and sounds, and choose what to tell the learner."""
    consonant = result.pop("consonant")
    vowel_tip, tone_tip = result.pop("vowel_tip"), result.pop("tone_tip")
    tip = vowel_tip or (consonant["tip"] if consonant else None)
    if vowel_tip:
        models = 0.0
    else:
        models = 100 * consonant["probability"] if consonant else None
    if accuracy is not None and accuracy >= NOTHING_WRONG:
        models = tip = None  # Azure is sure, so the models' doubts don't count

    parts = [part for part in (accuracy, models) if part is not None]
    # e.g. 二 (no consonant) without Azure: nothing is known about the sounds
    segment = float(np.mean(parts)) if parts else 100.0
    points = round(SEGMENT_WEIGHT * segment + TONE_WEIGHT * result["tone_score"])
    if tip:  # another sound is another word, so it is never "good"
        points = min(points, GOOD - 1)
    elif segment < OTHER_SYLLABLE:
        points = min(points, round(segment))
        tone_tip = f"This did not sound like {result['pinyin']}. Listen and try again."
        result["issue"] = None  # the tone of another syllable says nothing
    result.update(segment_score=round(segment), sound_tip=tip, score=points)
    result["status"] = status_for(points)
    result["feedback"] = _feedback(result, tip, tone_tip)


def _feedback(result: dict, sound_tip: str | None, tone_tip: str | None) -> str:
    if result["issue"] and sound_tip:
        return f"{result['issue']} Also: {sound_tip}"
    tip = result["issue"] or sound_tip or tone_tip
    if tip:
        return tip
    if result["score"] >= GOOD:
        return "good"
    return (
        f"Right tone, but the sounds of {result['pinyin']} need more care. "
        "Listen to the model and try again."
    )


def _pitch_curve(samples: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    times, f0 = track_pitch(samples)
    voiced = f0[~np.isnan(f0)]
    reference = float(np.median(voiced)) if len(voiced) else np.nan
    return times, median_smooth(to_semitones(f0, reference))


def _time(scored: SyllableScore) -> dict:
    """When the syllable was said, in seconds, to find its lips."""
    final = scored.final
    start = scored.initial.start if scored.initial else final.start
    return {"start": start, "vowel": final.start, "end": final.end}


def _window(scored: SyllableScore, azure: dict | None) -> tuple[float, float]:
    """The time of a syllable for the pitch graph, in seconds.

    Azure knows its full length; the models only mark where a sound is clearest."""
    if azure:
        start = azure["offset"] / TICKS_PER_SECOND
        return start, start + azure["duration"] / TICKS_PER_SECOND
    start = scored.initial.start if scored.initial else scored.final.start
    return start, scored.final.end + 0.15


def _pitch_opinion(
    syllable: Syllable,
    curve: tuple[np.ndarray, np.ndarray],
    window: tuple[float, float],
    alone: bool,
    first: bool,
) -> ToneResult | None:
    """What the pitch rules think, with the curves for the graph."""
    if syllable.surface_tone == NEUTRAL:
        return None
    times, semitones = curve
    piece = semitones[(times >= window[0]) & (times < window[1])]
    return judge_tone(piece, syllable.surface_tone, syllable.final, alone, first=first)
