# HanziDay help bot

Answers questions about the app: "how do I set my goal", "what do the red strokes
mean". It does not write answers itself. A small ready-made model finds the help text
that fits the question, so the bot can't invent a button that does not exist. When no
text fits, it says so.

```text
app → cloud-server (POST /api/help, login, limit) → help bot (Cog container)
```

| File | What it does |
|---|---|
| `help.json` | the 24 help texts with example questions, the button and the page it opens |
| `finder.py` | finds the help text for a question |
| `model.py` | which model, and its download |
| `run.py`, `cog.yaml` | the [Cog](https://cog.run) container |
| `serve.py` | the same API without Docker, for development |

The model is
[all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2)
(Hugging Face, Apache 2.0) with ONNX Runtime on the processor. It turns a sentence into
384 numbers; sentences with a similar meaning get similar numbers. The question is
compared with the example questions and the answers. Results:
[`docs/report-notes.md`](../docs/report-notes.md), section 12.

## Change a help text

Edit `help.json`, copy it to `app/assets/help.json` (the app shows the topics without the
server; a test checks that both are equal), and run the tests. `page` is one of the
pages in `app/lib/ui/help_page.dart`. `not_in_the_app` are questions that should get
"I do not know that".

## Run it on this computer

```powershell
powershell -ExecutionPolicy Bypass -File .\run.ps1
```

The first time it also installs the packages. `python model.py` downloads the model.

```bash
curl http://127.0.0.1:5001/predictions -H "Content-Type: application/json" \
  -d '{"input": {"question": "how do I log out"}}'
```

## The container

`./build.sh hanziday-help:latest` (Linux with Docker) downloads Cog and the model and
builds the image. CI does this for every change, and the virtual machine for every
release. On the machine it runs beside Django (`cloud-server/compose.yaml`) and has no
port to the internet.

## Tests

```powershell
.venv\Scripts\python.exe -m pytest
```
