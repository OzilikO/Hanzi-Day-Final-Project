"""Read an uploaded recording and turn it into the 16 kHz mono audio we analyse.

Praat (parselmouth) reads WAV, FLAC, AIFF and MP3, so the phone may send any of
those. Azure's short-audio API wants 16 kHz, 16-bit, mono PCM WAV, which
`to_wav` makes from the same samples the pitch tracker uses.
"""

import io
import os
import tempfile
import wave

import numpy as np

from .pitch import SAMPLE_RATE

MIN_SECONDS = 0.2
MAX_SECONDS = 15.0  # one word or a short phrase; Azure's limit is 60 s


class BadAudio(ValueError):
    """The upload is not a recording we can use."""


def load_audio(data: bytes) -> np.ndarray:
    """Samples in -1..1 at 16 kHz, mono."""
    import parselmouth

    if not data:
        raise BadAudio("The audio file is empty.")
    # Praat reads from a file path, so the upload is written to a temporary file.
    handle, path = tempfile.mkstemp(suffix=".audio")
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(data)
        try:
            sound = parselmouth.Sound(path)
        except parselmouth.PraatError as error:
            raise BadAudio(
                "Could not read the audio. Send WAV, FLAC or MP3."
            ) from error
    finally:
        os.remove(path)

    sound = sound.convert_to_mono()
    if sound.sampling_frequency != SAMPLE_RATE:
        sound = sound.resample(SAMPLE_RATE)
    if sound.duration < MIN_SECONDS:
        raise BadAudio("The recording is too short.")
    if sound.duration > MAX_SECONDS:
        raise BadAudio(f"The recording is longer than {MAX_SECONDS:.0f} seconds.")
    return np.clip(sound.values[0], -1.0, 1.0)


def to_wav(samples: np.ndarray, sample_rate: int = SAMPLE_RATE) -> bytes:
    """16-bit mono PCM WAV bytes."""
    pcm = (np.clip(samples, -1.0, 1.0) * 32767).astype("<i2")
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(sample_rate)
        file.writeframes(pcm.tobytes())
    return buffer.getvalue()
