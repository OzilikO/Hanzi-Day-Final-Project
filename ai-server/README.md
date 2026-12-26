# HanziDay AI server

The AI server of **HanziDay**, an app that teaches Chinese from your daily life.
It does two things:

1. **Object recognition**: the phone sends a photo, and the server answers
   with the Chinese words for the objects in it.
2. **Pronunciation check**: the phone sends a recording of a word, and the
   server answers with a score and feedback for every character, including
   what is wrong with the tone ("tone 3 too flat. Let your voice dip and rise.").

It is a Flask server that runs on my own computer. The phone reaches it over the
local network (`http://192.168.x.x:5000`), like Backend server 1 of Mini Project 4.

## API

| Method | Path | What it does |
|---|---|---|
| `GET` | `/` | Service name, default model, loaded models, number of words |
| `GET` | `/api/models` | The loaded recognition models |
| `POST` | `/api/recognize` | Photo in the multipart field `image` → up to 3 Chinese words |
| `POST` | `/api/pronunciation` | Recording in the multipart field `audio` + the word in `word` → score and feedback |
| `GET` | `/api/speak?word=苹果` | A native voice saying the word (WAV), for the "listen" button; `&tones=21` says it with those tones (a deliberate mistake) |
| `GET` | `/api/word?word=老师` | Pinyin and the tones to say (after tone sandhi) |
| `GET` | `/demo` | A web page to try the pronunciation check from the browser |
| `GET` | `/session` | Recording session: 50 cards a native speaker reads to build a test set |
| `GET` | `/api/session?speaker=Teacher` | The session cards, which ones this speaker already recorded, and every saved speaker |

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

## Pronunciation check

```bash
curl -F "word=苹果" -F "audio=@tests/data/speech/pingguo_guo_tone1.wav" http://localhost:5000/api/pronunciation
```

```json
{
  "word": "苹果",
  "overall_score": 54,
  "status": "fail",
  "heard": "苹果",
  "azure": {"pronunciation": 98.8, "accuracy": 98.0, "fluency": 100.0, "completeness": 100.0},
  "syllables": [
    {"han": "苹", "pinyin": "píng", "target_tone": 2, "surface_tone": 2, "...": "..."},
    {"han": "果", "pinyin": "guǒ", "target_tone": 3, "surface_tone": 3, "sandhi": null,
     "segment_score": 94, "tone_score": 20, "score": 50, "status": "fail",
     "feedback": "tone 3 too flat. Let your voice dip and rise.",
     "closest_tone": 1, "probabilities": {"1": 0.68, "2": 0.12, "3": 0.2, "4": 0.01},
     "issue": "tone 3 too flat. Let your voice dip and rise.",
     "f0_norm": [0.01, 0.01, "... 20 points"], "target_norm": [0.3, 0.1, "... 20 points"]}
  ],
  "milliseconds": {"azure": 522.8, "tones": 6.8}
}
```

- `target_tone` is the tone in the dictionary, `surface_tone` the tone that is
  really spoken (tone sandhi: 你好 nǐ hǎo is said ní hǎo), and the one graded.
- `status`: `good` (85+), `warn` (55-84) or `fail` (below 55).
- `f0_norm` is the user's pitch and `target_norm` the ideal shape, 20 points
  from -1 (low) to 1 (high), for the pitch graph in the app.
- Errors: 400 (no word, no audio, unreadable audio), 422 (no speech heard),
  502 (Azure not reachable), 503 (no Azure key in `.env`).

### How it works

Azure AI Speech has pronunciation assessment for Mandarin, but it **does not
check tones**: it gave 98.8 to 苹果 said with a level guǒ. So the server uses
two signals:

1. **Azure** (`pronunciation/azure.py`, REST API) scores the sounds of every
   syllable and says where each syllable is in the recording.
2. **Our tone check** measures the voice pitch with Praat (`pitch.py`), cuts it
   at Azure's syllable times, turns it into semitones relative to the
   speaker's own voice (so men and women are graded the same), and compares
   each curve with the ideal shape of each tone (`tones.py`). The closest shape
   gives `closest_tone` and the probabilities; a few measurements (how far it
   rises, falls or dips) explain what went wrong.
   The edges of a syllable are shaped by its neighbours: near the end the
   voice already moves towards the next tone (bēi bends down before the light
   zi of 杯子), and the start still carries the previous tone. So the last 15%
   of every syllable but the word's last, and the first 15% of every syllable
   but the first, count only a fifth as much.
3. `grader.py` combines them: `score = 0.4 × Azure syllable score + 0.6 × tone
   score`, capped by the Azure score when the sounds themselves were wrong.

Any Chinese word or short phrase (up to 8 characters) can be checked; there
is no fixed word list. `syllables.py` finds the pinyin (pypinyin) and the spoken tones: 3 + 3 → 2 + 3,
不 before a 4th tone, 一 before other tones. Neutral tones (子 in 杯子) are
graded on the sounds only.

Recordings made with Azure's Mandarin voice, some with a tone changed on
purpose (`tests/data/speech/`):

| Recording | Azure alone | With the tone check | Feedback |
|---|---|---|---|
| 苹果, correct | 100 | 85 good | píng good, guǒ "right tone, but not very clear" |
| 苹果, guǒ said with tone 1 | 98.8 | 54 fail | "tone 3 too flat. Let your voice dip and rise." |
| 好, said with tone 4 | 94.0 | 37 fail | "tone 3 fell like tone 4. Drop early, then stay low." |

Azure takes about 0.5-0.9 s per word, the tone check about 10 ms.

The tone thresholds are first values from the usual description of the tones
and from these recordings. The next step is to tune them with real learners'
recordings.

### Azure key

The key is kept in `ai-server/.env`, which git ignores. Copy `.env.example` to
`.env` and fill in `SPEECH_KEY` (Azure portal → the Speech resource → Keys and
Endpoint). The Free F0 tier gives 5 audio hours a month. Without a key the
server still starts; only the pronunciation routes answer 503. The tests never
call Azure: they use saved Azure answers.

### Saving attempts to build a test set

Add `save=1` to a `/api/pronunciation` request (or tick **Save** in the
Testing panel of the demo page) and the attempt is kept in
`ai-server/recordings/<time>_<word>/`: the 16 kHz recording, Azure's answer,
our result and `meta.json`. Optional fields: `said` = the tones really said,
e.g. `said=3 4` for lǎo shī with a 4th tone on purpose (empty = said
correctly), and `note`. The folder is ignored by git: it holds voice
recordings.

```powershell
.venv\Scripts\python.exe evaluate_recordings.py --details
```

grades every saved attempt again with the current code (Azure is not called)
and prints how often the tone that was said is recognised, how often correct
syllables pass, and how often deliberate mistakes fail. Run it before and
after a change to the tone check to compare. Recordings from the session page
(below) are also split by section, by syllable boundary ("gap" / "no gap")
and by speaker.

### Recording session (test set from a native speaker)

<http://localhost:5000/session> is made for a Chinese teacher who records a
test set: 50 cards in five sections (single syllables, two syllables, tone
mistakes on purpose, tone changes and light tones, faster speech). Every card
shows the characters, the English meaning, the pinyin to say (the wrong
syllable in red on mistake cards) and buttons to hear the correct version and
the mistake. After each recording the page shows, per syllable, the tone on
the card and the tone the app heard, with a reminder that the app can be
wrong and that a card should only be recorded again for noise or the wrong
word. Keys: space = record / stop, D = next card, S = previous card.
The start screen lists everyone who has saved cards; click a name to continue
as that person.
A new take replaces the earlier one (it is marked `discarded` in
`meta.json`, not deleted).

The cards live in `pronunciation/session_tasks.json`; the card sends its id
(`task`) and the speaker's name (`speaker`) to `/api/pronunciation`, so the
tones said come from the card and nobody types tone numbers.

### Demo page

Start the server and open <http://localhost:5000/demo> on the same computer
(browsers allow the microphone only on `localhost` or HTTPS). Type a word,
press **Listen** to hear it, **Record** to say it, or upload a WAV file.
Under the word it shows the pinyin and the tones to say.

## How object recognition works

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
- `tests/test_tones.py`: pinyin, tone sandhi, and the tone check on synthetic
  voices (correct and wrong tones, low and high voices).
- `tests/test_pronunciation.py`: audio loading, the Azure client (network call
  replaced), grading of the saved recordings, and the API with a fake Azure.

GitHub Actions (`.github/workflows/ci_ai_server.yaml` in the repository root) runs ruff, pre-commit and
all tests, including the real models, on every push and pull request to `main`.

## Layout

```text
app.py                      Flask API
evaluate_recordings.py      measures the tone check on saved attempts
download_models.py          downloads the models into models/
run.ps1                     starts the server on Windows
demo/pronunciation.html     browser page to try the pronunciation check
demo/session.html           recording session page (50 cards, test set)
demo/recorder.js            microphone -> 16 kHz WAV, shared by both pages
pronunciation/
  syllables.py              pinyin, tones and tone sandhi of a word
  pitch.py                  voice pitch with Praat, semitones
  tones.py                  tone shapes, probabilities and feedback rules
  azure.py                  Azure pronunciation assessment and voice (REST)
  audio.py                  reads the upload, makes 16 kHz WAV for Azure
  grader.py                 combines Azure and the tone check into the result
  attempts.py               saving and loading practice attempts (test set)
  session.py                the cards of the recording session
  session_tasks.json        the 50 cards (words, tones to say, sections)
recognition/
  base.py                   Recognizer interface, Detection, Box
  mediapipe_detector.py     MediaPipe Object Detector
  models.py                 list of models and their download links
  images.py                 photo loading
  vocabulary.py             label -> Chinese word, best guesses
  coco_words.json           80 objects: characters, pinyin, English
tests/                      pytest tests, a test photo and test recordings
```
