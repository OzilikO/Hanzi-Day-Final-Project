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

## Versions

Semantic versioning with semantic-release, as in Week 11
(`release.config.js`, `.github/workflows/ci_version.yaml`). Every push to
`main` reads the new commit messages and, if needed, makes a release: it
updates [`VERSION`](VERSION) and [`CHANGELOG.md`](CHANGELOG.md), tags it and
creates a GitHub Release. The AI server shows the version on `GET /`.

| Commit message | Release |
|---|---|
| `fix: ...` | patch: 0.1.0 → 0.1.1 |
| `feat: ...` | minor: 0.1.0 → 0.2.0 |
| `ci:`, `docs:`, `test:`, `chore:`, `refactor:` | no release |
| `BREAKING CHANGE: ...` | major: only once, for 1.0.0 when the project is finished |

The project started at `v0.0.0` (a tag on the first commit), so it stays at
0.x while in development. After a push, run `git pull` before the next one:
the release adds its own commit to `main`.

## Code checks

Each part has its own GitHub Actions workflow in `.github/workflows/`, which
runs only when that folder changes. `pre-commit` runs ruff on every commit:

```powershell
pip install pre-commit
pre-commit install
```
