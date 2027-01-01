# HanziDay AI server

The AI server of **HanziDay**, an app that teaches Chinese from your daily life.
It does four things:

1. **Object recognition**: the phone sends a photo, and the server answers
   with the Chinese words for the objects in it.
2. **Pronunciation check**: the phone sends a recording of a word, and the
   server answers with a score and feedback for every character, including
   what is wrong with the tone ("It sounded like tone 1. Drop your voice low.").
3. **Handwriting**: the phone sends a photo of a character on paper, and the
   server answers with what it reads and where every stroke is.
4. **Tutor**: an AI agent plans the next lesson and answers questions.

It is a Flask server that runs on my own computer. The phone reaches it over the
local network (`http://192.168.x.x:5000`), like Backend server 1 of Mini Project 4.

## API

| Method | Path | What it does |
|---|---|---|
| `GET` | `/` | Service name, default model, loaded models, number of words |
| `GET` | `/api/models` | The loaded recognition models |
| `POST` | `/api/recognize` | Photo in the multipart field `image` → up to 3 Chinese words |
| `POST` | `/api/compare` | The same photo through every loaded model |
| `GET` | `/compare` | A web page that shows the models side by side (Week 7) |
| `GET` | `/api/lesson?word=苹果` | Everything to teach a word: characters, strokes, measure word, example |
| `GET` | `/api/translate?text=pencil case` | The Chinese word for an English one: `{"han": "笔袋", "pinyin": "bǐdài", "source": "..."}`. From the word list, else the tutor's language model |
| `POST` | `/api/tutor/plan` | The learner's words and progress → the next lesson |
| `POST` | `/api/tutor/chat` | The same plus the conversation → an answer |
| `POST` | `/api/pronunciation` | Recording in the multipart field `audio` + the word in `word` → score and feedback |
| `POST` | `/api/handwriting` | Photo in `image` + the character in `han` → what the model reads, and the place of every stroke |
| `GET` | `/api/speak?word=苹果` | A native voice saying the word (WAV), for the "listen" button; `&tones=21` says it with those tones (a deliberate mistake) |
| `GET` | `/api/word?word=老师` | Pinyin and the tones to say (after tone sandhi) |
| | … with the field `lips` | Also tips for the lips, see below |
| `GET` | `/demo` | A web page to try the pronunciation check from the browser |
| `GET` | `/session` | Recording session: 50 cards a native speaker reads to build a test set |
| `GET` | `/api/recordings/<name>` | One saved recording (only on the server's computer) |
| `GET` | `/api/session/recordings.zip?speaker=Teacher` | All cards of a speaker, to send to a teacher (same) |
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
  "method": "speech models",
  "overall_score": 70,
  "status": "warn",
  "heard": "苹果",
  "understood": {"text": "苹郭", "match": "sounds"},
  "azure": {"pronunciation": 99.4, "...": "..."},
  "syllables": [
    {"han": "苹", "score": 100, "status": "good", "...": "..."},
    {"han": "果", "pinyin": "guǒ", "target_tone": 3, "surface_tone": 3, "sandhi": null,
     "segment_score": 98, "tone_score": 0, "score": 39, "status": "fail",
     "feedback": "It sounded like tone 1. It stayed high. Drop your voice low.",
     "closest_tone": 1, "probabilities": {"1": 0.97, "2": 0.01, "3": 0.0, "4": 0.02, "5": 0.0},
     "sound_tip": null, "f0_norm": ["20 points"], "target_norm": ["20 points"]}
  ],
  "milliseconds": {"azure": 522.8, "tones": 310.4}
}
```

- `target_tone` is the tone in the dictionary, `surface_tone` the tone that is
  really spoken (tone sandhi: 你好 nǐ hǎo is said ní hǎo), and the one graded.
- `status`: `good` (85+), `warn` (55-84) or `fail` (below 55).
- `f0_norm` is the user's pitch and `target_norm` the ideal shape, 20 points
  from -1 (low) to 1 (high), for the pitch graph.
- Errors: 400 (no word, no audio, unreadable audio), 422 (the word was not
  heard: silence, noise or another word), 502 (Azure not reachable), 503
  (neither the speech models nor an Azure key).

### How it works

Azure's pronunciation assessment **does not check tones**: it gave 99.4 to 苹果
said with a level guǒ. So four ready-made models work together. None was
trained or changed by us.

| Model | Its job |
|---|---|
| [`wav2vec2-mms-1b-cmn-phonetic`](https://huggingface.co/Chuatury/wav2vec2-mms-1b-cmn-phonetic) | Finds each syllable (forced alignment) and gives the probability of every tone and consonant |
| [`wav2vec2-lv-60-espeak-cv-ft`](https://huggingface.co/facebook/wav2vec2-lv-60-espeak-cv-ft) | Second opinion on a consonant (b/p, z/zh, x/sh, ...), in the international phonetic alphabet |
| [`wav2vec2-large-xlsr-53-chinese-zh-cn`](https://huggingface.co/jonatasgrosman/wav2vec2-large-xlsr-53-chinese-zh-cn) | Writes the characters it understood (shown, not scored) |
| Azure AI Speech | Accuracy of the sounds, missing characters, and the native voice |

`score = 0.6 × tone + 0.4 × sounds`

- **Tone**: 100 × the probability of the right tone (Goodness of
  Pronunciation, `gop.py`). From 90% it is confirmed; if it is right but less
  clear, the tip names the tone it drifts to; if another tone won, the tip
  explains the difference between the two (`coach.py`, fixed rules).
- **Sounds**: the mean of the consonant's probability and Azure's accuracy. A
  wrong consonant is reported only if both models *and* Azure doubt it.
  Below 40 it is another syllable, and a right tone cannot save it.
- **Benefit of the doubt**: a tone 3 that sounds like tone 2 is checked again
  with the pitch rules, and the light tone (子) is never worse than "almost":
  the model is unsure about these two even with a native voice.
- Without Azure the models grade alone. Without the models, the first version
  (`grader.py`: Azure + our pitch rules with Praat) takes over.

Any Chinese word or short phrase (up to 8 characters) can be checked.
`syllables.py` finds the pinyin (pypinyin) and the spoken tones: 3 + 3 → 2 + 3,
不 before a 4th tone, 一 before other tones.

### Results

| | Pitch rules (first version) | Speech models |
|---|---|---|
| **My voice** (51 recordings, 91 syllables): tone recognised | 71% | 78% |
| said right, not failed | 49 of 71 | 60 of 71 |
| wrong tone on purpose, failed | 17 of 20 | 17 of 20 |
| **Native voice** (all words of the app, Azure): said right, "good" | 172 of 262 | 263 of 280 |
| wrong tone on purpose, failed | 67 of 80 | 73 of 80 |
| another word said, not accepted | 77 of 80 | 78 of 80 |

The rows for my voice come from `evaluate_recordings.py`. The labels are the
tones I meant to say; a teacher has not checked them yet. A few rules above
(the limit of 40, tone 2 or 3, the light tone) were chosen after looking at the
native recordings, so those numbers are a little too good. The old rules do not
grade the light tone, so they have fewer syllables.

Known limits: tone 3 alone (马, 碗) is often "almost" for a native voice, 鸡 can be
heard as qī, and vowels are not judged (except u/ü).

### Install the speech models (optional)

They need about 6.5 GB of disk. A word takes about 0.3 s on the graphics card
(RTX 4070 laptop) and 1.2 s on the processor, plus about 1 s for Azure.

```powershell
.venv\Scripts\python.exe -m pip install torch torchaudio torchvision --index-url https://download.pytorch.org/whl/cu130
.venv\Scripts\python.exe -m pip install -r requirements-huggingface.txt
.venv\Scripts\python.exe download_models.py speech
```

Licences: the phonetic model is CC BY-NC 4.0 (not for commercial use), the other
two are Apache 2.0.

### Azure key

The key is kept in `ai-server/.env`, which git ignores. Copy `.env.example` to
`.env` and fill in `SPEECH_KEY` (Azure portal → the Speech resource → Keys and
Endpoint). The Free F0 tier gives 5 audio hours a month. Without a key the
server still starts: the speech models grade alone and only the native voice is
off. The tests never call Azure: they use saved Azure answers.

### Lips

The field `lips` has what the phone's face model saw, no pictures:

```json
{"pictures": [[0.033, 0.01, 0.02], "..."]}
```

Every row is one camera picture: seconds from the start of the recording, pucker (0-1)
and the gap between the lips (divided by the distance of the eyes).
Every syllable of the answer then has `lips`, a list with `shape` (`round` or `closed`),
`ok` (`null`: not in the picture), `at` (seconds) and a `tip`. The score stays the same.

`python evaluate_lips.py video.webm` tests the rules with a video of a native speaker
(needs `pip install av` and MediaPipe's `face_landmarker.task` in `models/`).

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

grades every saved attempt again with both methods (Azure is not called)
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
word. Keys: space = record / stop, P = play your recording, D = next card,
S = previous card.
**Download my recordings (ZIP)** gives all cards of the speaker as files like
`23 老师 lǎo shì (mistake on purpose).wav`, to send them to a teacher. Recordings
can be played and downloaded only on the computer of the server, not from the
Wi-Fi.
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

## How photos of handwriting work

```bash
python download_models.py handwriting   # 85 MB, needs requirements-huggingface.txt
```

1. `writing/ink.py` takes the shadows off the paper, keeps the dark ink, and removes
   ruled lines, the table beside the paper and dirt (OpenCV).
2. `writing/reader.py` reads the character with PP-OCRv5 server, a ready-made text
   recognition model from Hugging Face. With several characters in the photo, it looks
   for the one that is practised.
3. `writing/strokes.py` lays the model strokes of the character over the ink. That tells
   which ink is which stroke, and what is missing.
4. The app compares these strokes with the model, as for writing on the screen. Order
   and direction can't be seen in a photo.

The photo is not stored. Measured in
[`docs/report-notes.md`](../docs/report-notes.md), section 11.

## Models: MediaPipe and Hugging Face

All models are ready-made and know the same 80 COCO objects, so they can be
compared fairly. `compare_models.py` shows each of them the same 311 photos
from COCO val2017 (67 objects, at most 5 photos each, the main object fills at
least 10% of the photo) and counts what the learner would get:

| Model | Framework | Size | First word right | In the 3 words | First word is in the photo | Nothing found | Processor | Graphics card |
|---|---|---|---|---|---|---|---|---|
| `efficientdet_lite0` (default) | MediaPipe | 14 MB | 62% | 79% | 90% | 3% | 49 ms | |
| `efficientdet_lite2` | MediaPipe | 23 MB | 61% | 78% | 92% | 2% | 145 ms | |
| `ssd_mobilenet_v2` | MediaPipe | 11 MB | 60% | 76% | 86% | 2% | 34 ms | |
| `detr_resnet50` | Hugging Face | 167 MB | 60% | 86% | 95% | 0% | 1099 ms | 106 ms |
| `rtdetr_v2_r18` | Hugging Face | 81 MB | 66% | 88% | 95% | 0% | 252 ms | 56 ms |

- For the *first* word the differences are within the margin (±5 points).
- For the *three words shown*, both Hugging Face models are better than the
  default (McNemar's test on the same photos: p < 0.001): RT-DETRv2 found the
  main object on 40 photos that EfficientDet-Lite0 missed, and missed 12-13
  that it had.
- MediaPipe is 5 times faster on the processor and needs no PyTorch.
- The models were trained on COCO (other photos), so real phone photos will be
  harder for all of them.

To use RT-DETRv2 in the app, set `$env:DEFAULT_MODEL = "rtdetr_v2_r18"` in
`run.ps1`. The page <http://localhost:5000/compare> shows all models on one photo.

```powershell
.venv\Scripts\python.exe -m pip install -r requirements-huggingface.txt
.venv\Scripts\python.exe download_models.py detr_resnet50 rtdetr_v2_r18
.venv\Scripts\python.exe compare_models.py --device cuda
```

## Tutor agent

`tutor/` is a CrewAI agent like in Week 12 (`config/agents.yaml`,
`config/tasks.yaml`). It has four tools that only read: the learner's progress,
the notebook, the objects still to find, and the lesson of a word. It plans up
to four steps (review, read, say, write, find a new object); each one opens a
screen of the app.

- **It cannot invent words**: the server removes every step that is not
  possible, such as an unknown word or a review when nothing is due.
- **It always answers**: without a model, or when the model fails, fixed rules
  make the plan. Only the chat needs a model.

Setup: `pip install -r requirements-tutor.txt`, then in `.env`:

```text
TUTOR_MODEL=qwen/qwen4-35b-a3b@alibaba
TUTOR_API_KEY=...
TUTOR_BASE_URL=https://openrouter.ai/api/v1
```

Any OpenAI-compatible address works, so the model can be changed without
changing code. It must support tool calls.

**Which model?** `compare_tutors.py` asks several models the same 34 questions
inside our own agent, with a made-up learner (`tutor/benchmark.json`). Every
question has a known answer, so no other model has to judge it. It also counts
wrong pinyin, lesson steps the app cannot open, seconds and cost:

```powershell
.venv\Scripts\python.exe compare_tutors.py --repeat 3 --save answers.md
```

Result of 2026-12-30, every question three times (qwen4-max once):

| Model | Right | Plan steps the app can open | No answer | Time | 1,000 answers |
|---|---|---|---|---|---|
| **`qwen/qwen4-35b-a3b@alibaba`** (used) | 100/102 | 30/30 | 0 | 3.3 s | $0.13 |
| `qwen/qwen4-35b-a3b`, any host | 97/102 | 28/28 | 3 | 2.7 s | $0.14 |
| `qwen/qwen4-max` | 34/34 | 9/9 | 0 | 4.7 s | $2.85 |
| `deepseek/deepseek-v4.1-flash@alibaba` | 102/102 | 34/34 | 0 | 2.6 s | $0.13 |
| `anthropic/claude-haiku-5.5` | 102/102 | 33/33 | 0 | 3.0 s | $0.38 |
| `meta/muse-ember-1.1` | 102/102 | 27/27 | 0 | 4.4 s | $0.76 |

With one host all of them are good enough, and the small differences can be luck.
OpenRouter passes an open model to many hosts; `@alibaba` keeps it on one. Without
it, Qwen sometimes hung for a minute. All answers of the five models that were
asked three times: [`docs/tutor-answers.md`](../docs/tutor-answers.md).

**Privacy**: the app sends the words, scores and averages, but no name, login or
photo. They go to the company that runs the model, and free models may use them
for training. The chat is not stored.

**Hermes Agent** also has such an address (`http://localhost:8642/v1`), but it
brings its own tools, for example a terminal. Learners' texts should not reach
it; connect the chat to a plain model.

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
- `tests/test_ensemble.py`: the check with the speech models, on made-up model
  answers; one test uses the real models if they are downloaded.
- `tests/test_model_comparison.py`: the comparison page, the photo list and the
  measures; the real Hugging Face detectors if they are downloaded.
- `tests/test_tutor_benchmark.py`: a good answer passes every question of the
  model comparison, and the comparison runs against a small fake model.
- `tests/test_tutor.py`: the plan's rules, and the real CrewAI agent against a
  small fake model server.
- `tests/test_pronunciation.py`: audio loading, the Azure client (network call
  replaced), grading of the saved recordings, and the API with a fake Azure.

GitHub Actions (`.github/workflows/ci_ai_server.yaml` in the repository root) runs ruff, pre-commit and
all tests, including the real models, on every push and pull request to `main`.

## Layout

```text
app.py                      Flask API
compare_models.py           measures the object recognition models
compare_tutors.py           compares language models for the tutor
evaluate_recordings.py      measures the tone check on saved attempts
download_models.py          downloads the models into models/
run.ps1                     starts the server on Windows
demo/pronunciation.html     browser page to try the pronunciation check
demo/compare.html           the object recognition models side by side
demo/session.html           recording session page (50 cards, test set)
demo/recorder.js            microphone -> 16 kHz WAV, shared by both pages
tutor/                      the agent (CrewAI), its tools and the rules
pronunciation/
  ensemble.py               combines the speech models and Azure
  speech_models.py          the three Hugging Face models
  phonetics.py              word -> symbols of the phonetic model
  gop.py                    forced alignment, Goodness of Pronunciation
  second_opinion.py         the IPA model on a doubtful consonant
  coach.py                  what was heard -> advice
  syllables.py              pinyin, tones and tone sandhi of a word
  pitch.py                  voice pitch with Praat, semitones
  tones.py                  tone shapes, probabilities and feedback rules
  azure.py                  Azure pronunciation assessment and voice (REST)
  lips.py                   are the lips round or closed when they should be?
  audio.py                  reads the upload, makes 16 kHz WAV for Azure
  grader.py                 first version: Azure and the pitch rules (fallback)
  attempts.py               saving and loading practice attempts (test set)
  session.py                the cards of the recording session
  session_tasks.json        the 50 cards (words, tones to say, sections)
recognition/
  base.py                   Recognizer interface, Detection, Box
  mediapipe_detector.py     MediaPipe Object Detector
  huggingface_detector.py   Hugging Face pipeline("object-detection")
  load.py                   loads the downloaded models
  benchmark.py              the 311 photos of the comparison
  models.py                 list of models and their download links
  images.py                 photo loading
  vocabulary.py             label -> Chinese word, best guesses
  coco_words.json           80 objects: characters, pinyin, English
writing/
  ink.py                    photo -> clean ink
  reader.py                 reads the character (PP-OCRv5)
  strokes.py                finds the strokes of the character in the ink
  photo.py                  puts the three together for the app
tests/                      pytest tests, a test photo and test recordings
```
