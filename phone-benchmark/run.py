"""Measure the photo models on an Android phone (connected by USB).

    ../ai-server/.venv/Scripts/python.exe run.py <run> ...     e.g. rtdetr mediapipe
    ../ai-server/.venv/Scripts/python.exe run.py --all-photos rtdetr

Without --all-photos: 40 photos in the size HanziDay sends (1600 pixels), for
the time. With it: the 311 photos of compare_models.py, for the accuracy.
Build the app first (see README.md). Results: results/<run>.json
"""

import argparse
import json
import statistics
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SERVER = HERE.parent / "ai-server"
sys.path.insert(0, str(SERVER))

from PIL import Image
from recognition.base import Detection
from recognition.benchmark import load_photos
from recognition.vocabulary import Vocabulary

ADB = Path.home() / "AppData/Local/Android/Sdk/platform-tools/adb.exe"
APP = "com.oziliko.phonebenchmark"
FOLDER = f"/sdcard/Android/data/{APP}/files"
RESULTS = HERE / "results"
MODELS = RESULTS / "models"  # rtdetr_v2_r18vd-ONNX, see README.md
TFLITE = SERVER / "models"
FP32, FP16 = "model.onnx", "model_fp16.onnx"
LITE0, LITE2 = "efficientdet_lite0.tflite", "efficientdet_lite2.tflite"

RUNS = {
    "rtdetr": ("onnx", FP16, "cpu", 4),
    "rtdetr_2threads": ("onnx", FP16, "cpu", 2),
    "rtdetr_6threads": ("onnx", FP16, "cpu", 6),
    "rtdetr_xnnpack": ("onnx", FP16, "xnnpack", 4),
    "rtdetr_nnapi": ("onnx", FP16, "nnapi", 4),
    "rtdetr32": ("onnx", FP32, "cpu", 4),
    "rtdetr32_xnnpack": ("onnx", FP32, "xnnpack", 4),
    "rtdetr32_nnapi": ("onnx", FP32, "nnapi", 4),
    "mediapipe": ("mediapipe", LITE0, "cpu", 0),
    "mediapipe_gpu": ("mediapipe", LITE0, "gpu", 0),
    "mediapipe_lite2": ("mediapipe", LITE2, "cpu", 0),
}


def adb(*args: str, check: bool = True) -> str:
    done = subprocess.run([ADB, *args], check=False, capture_output=True, text=True)
    if check and done.returncode:
        sys.exit(f"adb {args[0]}: {done.stderr or done.stdout}")
    return done.stdout


def prepare() -> None:
    """Install the app and copy what is not on the phone yet."""
    adb("install", "-r", str(HERE / "app/build/outputs/apk/release/app-release.apk"))
    adb("shell", "am", "start", "-W", "-n", f"{APP}/.BenchmarkActivity")  # its folder
    there = adb("shell", "ls", FOLDER, check=False).split()
    for file in (MODELS / FP16, MODELS / FP32, TFLITE / LITE0, TFLITE / LITE2):
        if file.name not in there and file.exists():
            adb("push", str(file), f"{FOLDER}/")
    if "photos" not in there:
        adb("push", str(TFLITE / "coco-photos"), f"{FOLDER}/photos")
    if "large" not in there:
        large = RESULTS / "large"
        large.mkdir(parents=True, exist_ok=True)
        for photo in load_photos()[::8][:40]:
            image = Image.open(photo.path).convert("RGB")
            scale = 1600 / max(image.size)
            image = image.resize([round(side * scale) for side in image.size])
            image.save(large / photo.file, quality=88)
        adb("push", str(large), f"{FOLDER}/large")


def measure(run: str, spec: tuple, photos: str) -> dict:
    engine, model, runtime, threads = spec
    name = f"{run}-{photos}"
    adb("shell", "rm", "-f", f"{FOLDER}/{name}.json")
    adb("shell", "am", "force-stop", APP)
    command = ["am", "start", "-W", "-n", f"{APP}/.BenchmarkActivity"]
    texts = {"run": name, "engine": engine, "model": model, "runtime": runtime}
    for key, value in {**texts, "photos": photos}.items():
        command += ["--es", key, value]
    adb("shell", *command, "--ei", "threads", str(threads))
    end = time.time() + 400
    while True:
        time.sleep(1)
        text = adb("exec-out", "cat", f"{FOLDER}/{name}.json", check=False)
        if text.startswith("{"):
            break
        if time.time() > end or not adb("shell", "pidof", APP, check=False).strip():
            return {"error": "the app stopped or took too long"}
    result = json.loads(text)
    (RESULTS / f"{name}.json").write_text(json.dumps(result), "utf-8")
    return result


def scores(result: dict) -> dict:
    """The same numbers as compare_models.py."""
    vocabulary = Vocabulary.load()
    labels = list(vocabulary.words)  # in COCO's order
    truth = {photo.file: photo for photo in load_photos()}
    rows = []
    for answer in result["answers"]:
        photo = truth[answer["file"]]
        found = [
            Detection(labels[k] if isinstance(k, int) else k, s)
            for k, s in answer["found"]
        ]
        words = [g["label"] for g in vocabulary.guesses(found, 3)]
        rows.append((words[:1] == [photo.main], photo.main in words))
    share = [
        round(100 * sum(column) / len(rows), 1) for column in zip(*rows, strict=True)
    ]
    return {"first": share[0], "in 3 words": share[1], "photos": len(rows)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("runs", nargs="+", help=f"{', '.join(RUNS)} or server=<url>")
    parser.add_argument("--all-photos", action="store_true")
    args = parser.parse_args()
    RESULTS.mkdir(exist_ok=True)
    prepare()
    photos = "photos" if args.all_photos else "large"
    for run in args.runs:
        run, _, address = run.partition("=")
        spec = ("server", address, "cpu", 0) if address else RUNS[run]
        result = measure(run, spec, photos)
        if "error" in result:
            print(f"{run:18} FAILED: {result['error'][:200]}", flush=True)
            continue
        times = sorted(a["ms"] for a in result["answers"])
        middle, slow = statistics.median(times), times[int(0.9 * len(times))]
        print(
            f"{run:18} median {middle:5.0f} ms, 90% under {slow:5.0f} ms, "
            f"load {result['load_ms']:5.0f} ms, {scores(result)}",
            flush=True,
        )


if __name__ == "__main__":
    main()
