"""How well do the lip rules work on videos of native speakers?

    python evaluate_lips.py tao.webm ying.webm=0.12

The phonetic speech model finds every sound and its time, MediaPipe's face model
the lips. Then the rules of pronunciation/lips.py are asked two questions:

- accepted: a syllable with u, ü or o (or with b, p, m). Do the lips pass?
- mistakes: a syllable WITHOUT such a sound. Would the lips pass anyway? They
  stand for a learner who does not move the lips. In fluent speech the lips are
  often still round from the last sound or already for the next one, so "alone"
  counts only syllables without such a neighbour, like the single words of the app.

"=0.12" after a file: its sound is 0.12 s late. Needs the speech models, the video
reader (pip install av) and models/face_landmarker.task. The videos used for the
report, their licenses and the results are in docs/report-notes.md.
"""

import argparse
import os
import sys
from pathlib import Path

import numpy as np

from pronunciation.lips import LipTrack, look, shapes_for
from pronunciation.phonetics import INITIALS, Sounds
from pronunciation.speech_models import PHONETIC, SAMPLE_RATE, SpeechModel

FACE_MODEL = Path(__file__).parent / "models" / "face_landmarker.task"
EYES, CORNERS, GAP = (33, 263), (61, 291), (13, 14)  # points of the face model
WINDOW, MARGIN = 16, 2  # seconds that the speech model hears at once


def read_sound(path: Path) -> np.ndarray:
    import av

    resampler = av.AudioResampler("flt", "mono", SAMPLE_RATE)
    with av.open(str(path)) as video:
        return np.concatenate(
            [
                part.to_ndarray()[0]
                for frame in video.decode(audio=0)
                for part in resampler.resample(frame)
            ]
        )


def find_sounds(samples: np.ndarray, model: SpeechModel) -> list[tuple[str, float]]:
    """Every sound that was heard (Bopomofo with tone) and its time."""
    names = {column: symbol for symbol, column in model.symbols.items()}
    seconds = len(samples) / SAMPLE_RATE
    found = []
    for start in np.arange(0, seconds, WINDOW - 2 * MARGIN):
        piece = samples[int(start * SAMPLE_RATE) :][: WINDOW * SAMPLE_RATE]
        if len(piece) < SAMPLE_RATE:
            continue
        heard = model.listen(piece)
        best = heard.log_probs.argmax(axis=1)
        per_row = len(piece) / SAMPLE_RATE / len(best)
        changes = np.flatnonzero(np.diff(best)) + 1
        for row, end in zip([0, *changes], [*changes, len(best)], strict=True):
            at = (row + end) / 2 * per_row
            inside = (at >= MARGIN or start == 0) and at < WINDOW - MARGIN
            if best[row] != heard.blank and inside:
                found.append((names[best[row]], float(start + at)))
    return found


def join_syllables(found: list[tuple[str, float]]) -> tuple[list[Sounds], list[dict]]:
    sounds, times = [], []
    initial = None
    for symbol, at in found:
        if symbol in INITIALS or symbol == "j":
            initial = (symbol, at)
            continue
        first, start = initial or (None, at)
        sounds.append(Sounds(first, symbol.rstrip("12345")))
        times.append({"start": start, "vowel": at, "end": at})
        initial = None
    return sounds, times


def watch_lips(path: Path, late: float) -> LipTrack:
    import av
    import mediapipe as mp
    from mediapipe.tasks.python import BaseOptions, vision

    options = vision.FaceLandmarkerOptions(
        base_options=BaseOptions(model_asset_buffer=FACE_MODEL.read_bytes()),
        running_mode=vision.RunningMode.VIDEO,
        output_face_blendshapes=True,
    )
    model = vision.FaceLandmarker.create_from_options(options)
    rows, last = [], -1
    with av.open(str(path)) as video:
        for frame in video.decode(video=0):
            time = int(frame.time * 1000)
            if time <= last:
                continue
            last = time
            height = min(720, frame.height)
            width = frame.width * height // frame.height // 2 * 2
            picture = np.ascontiguousarray(
                frame.to_ndarray(format="rgb24", width=width, height=height)
            )
            image = mp.Image(image_format=mp.ImageFormat.SRGB, data=picture)
            face = model.detect_for_video(image, time)
            if not face.face_landmarks:
                continue
            points = face.face_landmarks[0]

            def distance(pair, points=points, size=(width, height, width)):
                a, b = (np.array([points[i].x, points[i].y, points[i].z]) for i in pair)
                return np.linalg.norm((a - b) * size)

            eyes = distance(EYES)
            pucker = next(
                shape.score
                for shape in face.face_blendshapes[0]
                if shape.category_name == "mouthPucker"
            )
            rows.append(
                (time / 1000 + late, pucker, distance(CORNERS) / eyes)
                + (distance(GAP) / eyes,)
            )
    time, pucker, width, gap = np.array(rows).T
    return LipTrack(time, pucker, width / np.median(width), gap)


def share(answers: list[bool]) -> str:
    return f"{sum(answers)}/{len(answers)} ({np.mean(answers):.0%})"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("videos", nargs="+", help="file, or file=seconds too late")
    args = parser.parse_args()
    speech = SpeechModel(PHONETIC)
    for entry in args.videos:
        name, _, late = entry.partition("=")
        sounds, times = join_syllables(find_sounds(read_sound(Path(name)), speech))
        lips = watch_lips(Path(name), float(late or 0))
        print(f"{Path(name).name}: {len(sounds)} syllables, {len(lips.time)} pictures")
        for shape in ("round", "closed"):
            needed = [shape in shapes_for(sound) for sound in sounds]
            accepted, found, alone = [], [], []
            for i in range(len(sounds)):
                seen = look(shape, i, times, lips)
                if seen is None:
                    continue
                if needed[i]:
                    accepted.append(seen[0])
                    continue
                found.append(not seen[0])
                if not any(needed[max(i - 1, 0) : i + 2]):
                    alone.append(not seen[0])
            print(
                f"  {shape}: accepted {share(accepted)},"
                f" mistakes found {share(found)}, alone {share(alone)}"
            )
    sys.stdout.flush()
    os._exit(0)  # MediaPipe sometimes hangs while it closes


if __name__ == "__main__":
    main()
