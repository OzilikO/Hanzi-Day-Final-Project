# Hanzi-Day-Final-Project

**HanziDay** teaches Chinese from your daily life: photograph an object, learn
its Chinese word, write its characters by hand, say it aloud, and review it at
the right time.

EE 471 Modern Software Development Practices and Technologies, final project.
Ozan İnan, Izmir Institute of Technology.

## Parts

| Folder | What it is | Status |
|---|---|---|
| [`app/`](app) | Flutter app: photograph (RT-DETRv2 on the phone finds the word), learn, say, write, review | working; tested on a Galaxy S23 FE |
| [`ai-server/`](ai-server) | Flask AI server on my computer: photo → Chinese words (MediaPipe or Hugging Face), lesson for each word, pronunciation and tone feedback (three speech models + Azure AI Speech), photos of handwriting, AI tutor | working |
| [`cloud-server/`](cloud-server) | Django server in Docker: accounts and profiles, saved words with photos, review schedule, progress | working, on an Azure VM: <https://hanziday.belgiumcentral.cloudapp.azure.com> |
| [`help-bot/`](help-bot) | Answers questions about the app with a small Hugging Face model, in a Cog container beside Django | working; on the VM from the next deployment |

## Course topics in this project

| Week | Topic | Where |
|---|---|---|
| 1–2 | Git, version control | this repository |
| 3–4 | OOP, clean code, Figma, Flask REST | `ai-server/`, design of `app/` |
| 5 | Azure AI Speech | `ai-server/pronunciation/` |
| 5, 6 | Azure VM, Docker | `cloud-server/Dockerfile`, `compose.yaml`, `setup_vm.sh` |
| 6 | Cog | `help-bot/cog.yaml`, `run.py` |
| 7 | PyTorch, comparing models side by side | `ai-server/compare_models.py` and its page `/compare` |
| 8 | MediaPipe | object detection in `ai-server/recognition/`; hands for writing in the air and lips for the pronunciation in `app/` |
| 9 | Hugging Face Transformers | speech models in `ai-server/pronunciation/`, the handwriting reader in `ai-server/writing/`, the sentence model in `help-bot/`, detectors in `ai-server/recognition/` and on the phone (`app/`, measured in `phone-benchmark/`) |
| 10 | Flutter + Flask + Django | `app/`, `ai-server/`, `cloud-server/` |
| 11 | CI/CD, semantic versioning | `.github/workflows/` (every release is deployed to the VM), `release.config.js` |
| 12 | AI agents (CrewAI) | the tutor in `ai-server/tutor/` |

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
