# HanziDay AI server

The AI server of **HanziDay**, an app that teaches Chinese from your daily life.
This first part does **object recognition**: the phone sends a photo, and the
server answers with the Chinese words for the objects in it.

It is a Flask server that runs on my own computer. The phone reaches it over the
local network (`http://192.168.x.x:5000`), like Backend server 1 of Mini Project 4.

## API

| Method | Path | What it does |
|---|---|---|
| `GET` | `/` | Service name, default model, loaded models, number of words |
| `GET` | `/api/models` | The loaded recognition models |
| `POST` | `/api/recognize` | Photo in the multipart field `image` → up to 3 Chinese words |

Choose a model with `?model=efficientdet_lite2`; without it the default model is used.

```bash
curl -F "image=@tests/data/cup.jpg" http://localhost:5000/api/recognize
```

```json
{
  "model": "efficientdet_lite0",
  "milliseconds": 39.4,
  "image": {"width": 640, "height": 427},
  "guesses": [
    {"label": "cup", "han": "杯子", "py": "bēizi", "en": "cup", "score": 0.83,
     "box": {"x": 224, "y": 107, "width": 242, "height": 187}},
    {"label": "dining table", "han": "餐桌", "py": "cānzhuō", "en": "dining table", "score": 0.782,
     "box": {"x": 0, "y": 0, "width": 640, "height": 427}}
  ]
}
```

The first guess is the main answer, the others are the app's "Other guesses".
An empty `guesses` list means nothing known was found, and the app lets the user
type the word. Errors come back as `{"error": "..."}` with status 400 or 404.

## How it works

1. `recognition/images.py` reads the photo, turns it upright (phones store a
   rotation tag) and makes it at most 1280 px wide.
2. A model finds the objects. Every model is a subclass of `Recognizer`
   (`recognition/base.py`), so models can be swapped and compared.
3. `recognition/mediapipe_detector.py` uses the MediaPipe Object Detector, the
   same 4 steps as Week 8: BaseOptions → ObjectDetectorOptions →
   create_from_options → detect.
4. `recognition/vocabulary.py` turns the English labels into Chinese words using
   `recognition/coco_words.json` (80 objects), keeps the best detection of each
   word and returns the best three.

## Models

The MediaPipe models are trained on the COCO dataset and know the same 80
everyday objects, so they can be compared fairly.

| Model | File size | Cup found with | Time per photo |
|---|---|---|---|
| `efficientdet_lite0` (default) | 14 MB | 0.83 | 41 ms |
| `efficientdet_lite2` | 23 MB | 0.92 | 121 ms |
| `ssd_mobilenet_v2` | 11 MB | 0.74 | 29 ms |

First test on `tests/data/cup.jpg`, average of 10 runs on my laptop's CPU. All
three found the cup; the larger model is more confident but about 3 times slower.

### Comparison for the final report

Training our own model is outside the scope of the course, so the report
compares these ready-made models on the same labelled photos: accuracy, speed
and file size. Another model only needs a new `Recognizer` subclass.

## Run locally

```powershell
cd ai-server
D:\Anaconda\python.exe -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe download_models.py
powershell -ExecutionPolicy Bypass -File .\run.ps1
```

If `download_models.py` fails on Windows with an SSL error, download the file
with `curl.exe --ssl-no-revoke -L -o models\<name>.tflite <url>` (the link is in
`recognition/models.py`).

On Linux (CI, Docker), MediaPipe also needs the OpenGL ES library:
`sudo apt-get install libgles2 libegl1`.

`run.ps1` prints the address for the phone. Windows Firewall must allow port
5000 on the private network.

## Tests and code checks

```powershell
.venv\Scripts\python.exe -m pytest -v
.venv\Scripts\ruff.exe check .
.venv\Scripts\ruff.exe format --check .
```

- `tests/test_app.py`: the API, with a fake model (no MediaPipe needed).
- `tests/test_images_and_words.py`: photo loading and the word list.
- `tests/test_mediapipe_models.py`: the real models; every model label has a
  Chinese word, and every model finds the cup. Skipped if no model is downloaded.

GitHub Actions (`.github/workflows/ci_ai_server.yaml` in the repository root) runs ruff, pre-commit and
all tests, including the real models, on every push and pull request to `main`.

## Layout

```text
app.py                      Flask API
download_models.py          downloads the models into models/
run.ps1                     starts the server on Windows
recognition/
  base.py                   Recognizer interface, Detection, Box
  mediapipe_detector.py     MediaPipe Object Detector
  models.py                 list of models and their download links
  images.py                 photo loading
  vocabulary.py             label -> Chinese word, best guesses
  coco_words.json           80 objects: characters, pinyin, English
tests/                      pytest tests and a test photo
```
