"""Voice pitch (F0) over time, in semitones relative to the speaker's voice.

A tone is a pitch movement: rising, falling, dipping or level. Pitch is
measured with Praat (through the parselmouth package), the standard tool in
phonetics research. In our tests on Mandarin speech it kept the voice where
librosa's pYIN often dropped it, for example in a whole 4th tone.

Raw Hz cannot be compared between people (a typical man speaks around 120 Hz,
a woman around 220 Hz), so pitch is turned into semitones relative to the
speaker's own median pitch:  st(t) = 12 * log2(F0(t) / F0_ref).
"""

import numpy as np

SAMPLE_RATE = 16000  # Azure also wants 16 kHz mono audio
STEP = 0.01  # one pitch value every 10 ms
F0_MIN, F0_MAX = 65.0, 500.0  # covers low male and high female voices


def track_pitch(samples: np.ndarray, sample_rate: int = SAMPLE_RATE):
    """Pitch in Hz every 10 ms; NaN where there is no voice (silence, s, p, sh)."""
    import parselmouth

    sound = parselmouth.Sound(
        samples.astype(np.float64), sampling_frequency=sample_rate
    )
    pitch = sound.to_pitch_ac(time_step=STEP, pitch_floor=F0_MIN, pitch_ceiling=F0_MAX)
    f0 = pitch.selected_array["frequency"].astype(float)
    f0[f0 == 0] = np.nan  # Praat uses 0 for "no voice"
    return pitch.xs(), fix_octave_jumps(f0)


def fix_octave_jumps(f0: np.ndarray) -> np.ndarray:
    """Pitch trackers sometimes jump a whole octave (x2 or /2), often in the
    creaky low part of a 3rd tone. Values far from the median are moved back."""
    f0 = f0.copy()
    voiced = ~np.isnan(f0)
    if voiced.sum() < 3:
        return f0
    median = np.median(f0[voiced])
    distance = 12 * np.log2(f0[voiced] / median)
    fixed = f0[voiced]
    fixed[distance > 9] /= 2
    fixed[distance < -9] *= 2
    f0[voiced] = fixed
    return f0


def to_semitones(f0: np.ndarray, reference_hz: float) -> np.ndarray:
    return 12 * np.log2(f0 / reference_hz)


def median_smooth(values: np.ndarray, size: int = 5) -> np.ndarray:
    """Remove single-frame spikes, ignoring the NaN (unvoiced) frames."""
    half = size // 2
    smoothed = values.copy()
    for i in range(len(values)):
        if np.isnan(values[i]):
            continue
        window = values[max(0, i - half) : i + half + 1]
        smoothed[i] = np.nanmedian(window)
    return smoothed
