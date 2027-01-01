# HanziDay app

Flutter app (Android). It needs both servers:

| Server | Default address | What the app uses it for |
|---|---|---|
| [`cloud-server/`](../cloud-server) (Django) | `https://hanziday.belgiumcentral.cloudapp.azure.com` | account, profile, words, reviews, progress, questions about the app |
| [`ai-server/`](../ai-server) (Flask) | `http://192.168.1.39:5000` | lesson, voice, pronunciation, tutor (and photo → word as a backup) |

Four ready-made models run on the phone itself. Each is downloaded the first time,
so that needs internet once:

- **Photo → word**: RT-DETRv2 (Hugging Face, 41 MB) with ONNX Runtime, about half
  a second per photo on a Galaxy S23 FE. The model does not need the photo to leave
  the phone; a photo is sent only when the word is saved, or to the AI server when
  the model does not work. Measured in [`phone-benchmark/`](../phone-benchmark).
- **Handwriting**: Google ML Kit digital ink reads the character. `stroke_check.dart`
  compares the strokes with the model: order, direction, size and distance of strokes
  and parts.
  A photo of writing on paper goes to the AI server instead, which reads it and finds
  the strokes; the same file then compares them.
- **Hands**: MediaPipe's gesture recognizer (8 MB) on the front camera, for
  writing in the air. The pictures are not stored or sent.
- **Lips**: MediaPipe's face model (4 MB) on the front camera, for *Say it*.

### Writing

*Write it* has three ways: on the screen, in the air, and on paper with a photo.
**Hint** shows the next stroke only, until it is written. **Show trace** shows the whole
character in gray to write over.

### Writing in the air

*Write it* → *Air*. Stand the phone on the desk and show both hands. The
index finger of one hand is the pen. The other hand is the button: closed, the pen
is down; open, it is up. The arrows button swaps the hands.

The pen stays down for a moment when the closed hand is lost, because the model often
does not see a fist from the side.

`HandFinder.kt` only reports the 21 points and the gesture of each hand;
`lib/services/air_pen.dart` decides which hand is which, when the pen is down, and
smooths the line (1 euro filter). The handwriting model then reads the strokes like
those from the screen.

### The lip check

*Say it* → *Check my lips too*. `LipFinder.kt` reports the points of the lips and how
far they are pushed forward; the page draws them as a mouth. With the recording the
app sends only numbers: time, pucker, width and gap for every picture. The AI server
knows which sounds need round or closed lips and answers with a tip
(`ai-server/pronunciation/lips.py`). The tips do not change the score.

### Help

The question mark on *Today*, in the profile and on the login page. Topics are in
`assets/help.json` (a copy of `help-bot/help.json`) and work without internet. A typed
question goes to the help bot. An answer has a button that opens the right page;
questions about Chinese go on to the tutor.

## Screens

Sign up / log in → **Today** (reviews, daily goal, the tutor's plan and chat), **Capture** (photo →
word), **Words** (notebook), **Progress**. Every word has a lesson: measure
word, example sentence, characters with stroke order, *Say it* and *Write it*.

## Run it

Start both servers with their `run.ps1`, connect the phone by USB, then:

```powershell
flutter run
```

If the computer has another address, change it in the app (server icon on the
login page, or Profile → Servers), or give it at build time:

```powershell
flutter run --dart-define=AI_URL=http://192.168.1.50:5000 --dart-define=CLOUD_URL=http://192.168.1.50:8000
```

## Code

| Folder | What is in it |
|---|---|
| `lib/models` | data from the servers |
| `lib/services` | everything outside the app: servers, storage, microphone, camera, the models on the phone |
| `lib/state` | `AppState` (provider): login, profile, words |
| `lib/ui` | the screens |

## Tests

```powershell
flutter analyze
flutter test
```

They use fake servers. `test_live/` runs the whole learning loop against the
two real servers (one Azure pronunciation check per run):

```powershell
flutter test test_live --dart-define=AI_URL=http://localhost:5000 --dart-define=CLOUD_URL=http://localhost:8000
```

The photo model itself needs a real phone:

```powershell
flutter run --release -t test_live/phone_model_check.dart
```
