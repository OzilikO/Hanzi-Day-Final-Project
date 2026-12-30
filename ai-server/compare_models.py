"""Compare the object recognition models: MediaPipe and Hugging Face.

    python compare_models.py                   all downloaded models, on the CPU
    python compare_models.py --device cuda     Hugging Face on the graphics card
    python compare_models.py --threshold 0.1   accept less certain objects

Each model sees the same photos (recognition/benchmark.py). What counts is what
the learner gets from the app:

    first        the first word is the main object of the photo
    in 3 words   the main object is one of the (at most) three words shown
    in photo     the first word is something that is really in the photo
    nothing      no word at all

The times are for one photo at a time, after a warm-up. MediaPipe always runs on
the CPU here.
"""

import argparse
import json
import math
import statistics
import sys
import time
from pathlib import Path

from recognition.benchmark import Photo, download, load_photos
from recognition.images import load_image
from recognition.load import available, load_recognizer
from recognition.models import DEFAULT_MODEL, HUGGING_FACE, MODELS
from recognition.vocabulary import Vocabulary

WORDS_SHOWN = 3


def margin(share: float, count: int) -> float:
    """Half the width of the 95% confidence interval of a percentage."""
    return 1.96 * (share * (1 - share) / count) ** 0.5


def measure(recognizer, photos: list[Photo], vocabulary: Vocabulary) -> list[dict]:
    recognizer.detect(load_image(photos[0].path.read_bytes()))  # warm-up
    rows = []
    for photo in photos:
        image = load_image(photo.path.read_bytes())
        start = time.perf_counter()
        detections = recognizer.detect(image)
        seconds = time.perf_counter() - start
        words = [g["label"] for g in vocabulary.guesses(detections, WORDS_SHOWN)]
        rows.append(
            {
                "file": photo.file,
                "main": photo.main,
                "words": words,
                "first": words[:1] == [photo.main],
                "in 3 words": photo.main in words,
                "in photo": bool(words) and words[0] in photo.labels,
                "nothing": not words,
                "ms": round(1000 * seconds, 1),
            }
        )
    return rows


def summary(name: str, rows: list[dict], device: str) -> dict:
    share = {
        key: sum(row[key] for row in rows) / len(rows)
        for key in ("first", "in 3 words", "in photo", "nothing")
    }
    info = MODELS[name]
    return {
        "model": name,
        "framework": info.framework,
        "device": device,
        "MB": round(info.megabytes),
        **{key: round(100 * value, 1) for key, value in share.items()},
        "margin": round(100 * margin(share["first"], len(rows)), 1),
        "ms": round(statistics.median(row["ms"] for row in rows)),
    }


def print_table(results: list[dict]) -> None:
    print(
        f"\n| {'Model':18} | {'Framework':12} | Size | First word right "
        "| In the 3 words | First is in photo | Nothing | Time per photo |"
    )
    print("|---|---|---|---|---|---|---|---|")
    for r in results:
        print(
            f"| {r['model']:18} | {r['framework']:12} | {r['MB']} MB "
            f"| {r['first']:.0f}% ±{r['margin']:.0f} | {r['in 3 words']:.0f}% "
            f"| {r['in photo']:.0f}% | {r['nothing']:.0f}% "
            f"| {r['ms']} ms ({r['device']}) |"
        )


def print_pairs(answers: dict[str, list[dict]]) -> None:
    """Photo by photo against the app's model. All models saw the same photos,
    so this shows a difference better than two percentages with margins. The
    p-value is McNemar's exact test: how likely such a split is by luck."""
    if DEFAULT_MODEL not in answers:
        return
    print(f"\nMain object in the 3 words, photo by photo against {DEFAULT_MODEL}:")
    base = answers[DEFAULT_MODEL]
    for name, rows in answers.items():
        if name == DEFAULT_MODEL:
            continue
        pairs = [
            (a["in 3 words"], b["in 3 words"]) for a, b in zip(rows, base, strict=True)
        ]
        better, worse = pairs.count((True, False)), pairs.count((False, True))
        print(
            f"- {name}: right on {better} photos it missed, missed {worse} it had "
            f"(p = {mcnemar(better, worse):.2g})"
        )


def mcnemar(better: int, worse: int) -> float:
    n = better + worse
    tail = sum(math.comb(n, k) for k in range(min(better, worse) + 1)) / 2**n
    return min(1.0, 2 * tail)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--device", default="cpu", choices=["cpu", "cuda"])
    parser.add_argument("--threshold", type=float, default=0.3)
    parser.add_argument("--models", nargs="+", choices=list(MODELS))
    parser.add_argument("--save", type=Path, help="every answer, as JSON")
    args = parser.parse_args()

    photos = load_photos()
    download(photos)
    vocabulary = Vocabulary.load()
    results, answers, loaded = [], {}, []
    for info in available():
        if args.models and info.name not in args.models:
            continue
        options = {"score_threshold": args.threshold}
        device = "cpu"
        if info.framework == HUGGING_FACE:
            options["device"] = device = args.device
        recognizer = load_recognizer(info, **options)
        loaded.append(recognizer)  # MediaPipe can hang when a model is destroyed
        answers[info.name] = measure(recognizer, photos, vocabulary)
        results.append(summary(info.name, answers[info.name], device))
        print(f"{info.name}: done", flush=True)
    print(f"\n{len(photos)} photos, score threshold {args.threshold}")
    print_table(results)
    print_pairs(answers)
    if args.save:
        args.save.write_text(
            json.dumps({"results": results, "answers": answers}, indent=1),
            encoding="utf-8",
        )


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # "±" in the Windows console
    main()
