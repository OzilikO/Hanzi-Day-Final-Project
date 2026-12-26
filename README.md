# Hanzi-Day-Final-Project

**HanziDay** teaches Chinese from your daily life: photograph an object, learn
its Chinese word, write its characters by hand, say it aloud, and review it at
the right time.

EE 471 Modern Software Development Practices and Technologies, final project.
Ozan İnan, Izmir Institute of Technology.

## Parts

| Folder | What it is | Status |
|---|---|---|
| [`ai-server/`](ai-server) | Flask AI server on my computer: photo → Chinese words (MediaPipe object detection), pronunciation and tone feedback (Azure AI Speech + pitch analysis) | working |
| `app/` | Flutter mobile app | planned |
| `cloud-server/` | Django server in Docker on a cloud VM: words, scores, review schedule | planned |

Planned next: feedback on handwritten strokes (too long, too short, wrong
direction or wrong place), compared with open stroke data for each character.

Results and experiments for the final report: [`docs/report-notes.md`](docs/report-notes.md).

## Code checks

Each part has its own GitHub Actions workflow in `.github/workflows/`, which
runs only when that folder changes. `pre-commit` runs ruff on every commit:

```powershell
pip install pre-commit
pre-commit install
```
