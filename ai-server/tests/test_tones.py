"""Tests for syllables, tone sandhi, pitch tracking and the tone check.

The tone tests use generated "voices": a buzz with harmonics whose pitch follows
a known curve, so we know which tone the pitch tracker should find.
"""

import numpy as np
import pytest

from pronunciation.pitch import (
    SAMPLE_RATE,
    fix_octave_jumps,
    median_smooth,
    to_semitones,
    track_pitch,
)
from pronunciation.syllables import spoken_tones, syllables_for
from pronunciation.tones import TEMPLATES, judge_tone, resample

pytest.importorskip("parselmouth")


# ---------- syllables and tone sandhi ----------


def test_syllables_of_a_word():
    first, second = syllables_for("苹果")
    assert (first.han, first.pinyin, first.tone, first.final) == (
        "苹",
        "píng",
        2,
        False,
    )
    assert (second.han, second.pinyin, second.tone, second.final) == (
        "果",
        "guǒ",
        3,
        True,
    )


def test_neutral_tone():
    assert [s.tone for s in syllables_for("杯子")] == [1, 5]


def test_characters_with_two_readings():
    assert syllables_for("银行")[1].pinyin == "háng"
    assert syllables_for("行走")[0].pinyin == "xíng"


def test_third_tone_before_third_tone_becomes_second():
    nihao = syllables_for("你好")
    assert [s.tone for s in nihao] == [3, 3]  # written
    assert [s.surface_tone for s in nihao] == [2, 3]  # spoken


def test_run_of_third_tones():
    assert spoken_tones(list("我很好"), [3, 3, 3]) == [2, 2, 3]


def test_bu_and_yi():
    assert spoken_tones(["不", "是"], [4, 4]) == [2, 4]
    assert spoken_tones(["一", "个"], [1, 4]) == [2, 4]
    assert spoken_tones(["一", "天"], [1, 1]) == [4, 1]
    assert spoken_tones(["第", "一"], [4, 1]) == [4, 1]  # end of word: unchanged


def test_word_without_chinese_characters():
    with pytest.raises(ValueError):
        syllables_for("apple")


# ---------- pitch helpers ----------


def test_octave_jump_is_corrected():
    f0 = np.array([200.0, 202.0, 100.0, 204.0, 206.0])  # 100 Hz = one octave down
    assert fix_octave_jumps(f0)[2] == pytest.approx(200.0)


def test_semitones_and_smoothing():
    assert to_semitones(np.array([440.0]), 220.0)[0] == pytest.approx(12.0)
    values = np.array([0.0, 0.0, 9.0, 0.0, np.nan, 0.0])
    smoothed = median_smooth(values)
    assert smoothed[2] == 0.0  # the spike is gone
    assert np.isnan(smoothed[4])  # unvoiced frames stay unvoiced


def test_too_short_voice():
    assert resample(np.array([0.0, 1.0, np.nan])) is None
    result = judge_tone(np.array([np.nan] * 10), 2, final=True)
    assert result.score is None and "clear voice" in result.issue


# ---------- generated voices ----------


def voice(semitone_curve: np.ndarray, base_hz=160.0, seconds=0.45) -> np.ndarray:
    """A buzzing voice whose pitch follows the curve, with 0.1 s silence around."""
    n = int(seconds * SAMPLE_RATE)
    curve = np.interp(
        np.linspace(0, 1, n), np.linspace(0, 1, len(semitone_curve)), semitone_curve
    )
    f0 = base_hz * 2 ** (curve / 12)
    phase = 2 * np.pi * np.cumsum(f0) / SAMPLE_RATE
    sound = sum(np.sin(k * phase) / k for k in range(1, 9))
    sound *= np.hanning(n) ** 0.2 * 0.3
    silence = np.zeros(int(0.1 * SAMPLE_RATE))
    return np.concatenate([silence, sound, silence])


def grade(semitone_curve, tone, final=True, base_hz=160.0, first=True):
    _, f0 = track_pitch(voice(semitone_curve, base_hz))
    reference = np.nanmedian(f0)
    return judge_tone(to_semitones(f0, reference), tone, final, first=first)


@pytest.mark.parametrize(
    ("tone", "template", "final"),
    [
        (1, TEMPLATES[1], True),
        (2, TEMPLATES[2], True),
        (3, TEMPLATES["3_final"], True),
        (3, TEMPLATES["3_middle"], False),
        (4, TEMPLATES[4], True),
    ],
)
def test_correct_tones_are_recognised(tone, template, final):
    result = grade(template, tone, final)
    assert result.closest_tone == tone
    assert result.issue is None
    assert result.score >= 70
    assert len(result.f0_norm) == len(result.target_norm) == 20


@pytest.mark.parametrize("base_hz", [110.0, 230.0])  # lower and higher voices
def test_works_for_low_and_high_voices(base_hz):
    result = grade(TEMPLATES[4], 4, base_hz=base_hz)
    assert result.closest_tone == 4 and result.issue is None


def test_flat_third_tone():
    result = grade(np.zeros(20), 3)
    assert result.issue == "tone 3 too flat. Let your voice dip and rise."
    assert result.score < 50


def test_third_tone_said_like_second_tone():
    result = grade(TEMPLATES[2], 3)
    assert result.closest_tone == 2
    assert "closer to tone 2" in result.issue


def test_fourth_tone_that_barely_falls():
    result = grade(np.linspace(1.5, -1.5, 20), 4)
    assert result.issue == "tone 4 needs a quicker, steeper drop."


def test_first_tone_drifting_down():
    result = grade(np.linspace(1.5, -1.5, 20), 1)
    assert result.issue == "tone 1 drifted down. Hold it steady and high."


def test_second_tone_that_does_not_rise_enough():
    result = grade(np.linspace(-1, 1, 20), 2)
    assert result.issue == "tone 2 didn't rise enough."


def _with_tail(body, tail_change):
    """A curve that follows `body`, then bends by `tail_change` semitones in
    its last 15%, as the voice does when it gets ready for the next syllable."""
    t = np.linspace(0, 1, 100)
    tail = np.clip((t - 0.85) / 0.15, 0, 1) * tail_change
    return np.interp(t, np.linspace(0, 1, len(body)), body) + tail


@pytest.mark.parametrize(
    ("tone", "body", "tail_change"),
    [
        (1, TEMPLATES[1], -4.0),  # bēi bending down before the light zi (杯子)
        (2, TEMPLATES[2], -3.0),  # rising, then dropping towards a 4th tone
        (4, TEMPLATES[4], 3.0),  # falling, then turning up towards a 1st tone
    ],
)
def test_end_moving_to_the_next_syllable_is_forgiven(tone, body, tail_change):
    curve = _with_tail(body, tail_change)
    inside = grade(curve, tone, final=False)
    assert inside.closest_tone == tone
    assert inside.issue is None
    assert inside.score >= 70


def test_end_of_the_last_syllable_still_counts():
    """The last syllable has no next tone to prepare for."""
    curve = _with_tail(TEMPLATES[1], -4.0)
    assert grade(curve, 1, final=False).issue is None
    assert "drifted down" in grade(curve, 1, final=True).issue


def _with_head(body, head_change):
    """A curve that starts `head_change` semitones away from `body` and joins
    it after 15%, as when the previous syllable's tone ends higher or lower."""
    t = np.linspace(0, 1, 100)
    head = np.clip(1 - t / 0.15, 0, 1) * head_change
    return np.interp(t, np.linspace(0, 1, len(body)), body) + head


@pytest.mark.parametrize(
    ("tone", "body", "head_change"),
    [
        (1, TEMPLATES[1], 3.0),  # after a high tone: starts above, settles
        (1, TEMPLATES[1], -3.0),  # after a low tone: starts below, settles
        (2, TEMPLATES[2], 3.0),
        (4, TEMPLATES[4], -3.0),
        (3, TEMPLATES["3_middle"], 3.0),  # after a high tone the drop is bigger
    ],
)
def test_start_coming_from_the_previous_syllable_is_forgiven(tone, body, head_change):
    result = grade(_with_head(body, head_change), tone, final=tone != 3, first=False)
    assert result.closest_tone == tone
    assert result.issue is None
    assert result.score >= 85


def test_start_of_the_first_syllable_still_counts():
    curve = _with_head(TEMPLATES[1], 3.0)
    assert grade(curve, 1, first=False).issue is None
    assert grade(curve, 1, first=True).issue is not None
