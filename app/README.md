# HanziDay app

Flutter app (Android). It needs both servers:

| Server | Default address | What the app uses it for |
|---|---|---|
| [`cloud-server/`](../cloud-server) (Django) | `http://192.168.1.39:8000` | account, profile, words, reviews, progress |
| [`ai-server/`](../ai-server) (Flask) | `http://192.168.1.39:5000` | photo → word, lesson, voice, pronunciation, tutor |

Handwriting is read on the phone (Google ML Kit digital ink). Its Chinese model
is downloaded the first time, so that needs internet once.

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
| `lib/services` | everything outside the app: servers, storage, microphone, handwriting model |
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
