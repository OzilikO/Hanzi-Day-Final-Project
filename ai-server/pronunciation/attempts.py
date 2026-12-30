"""Saved practice attempts: a test set made from real voices.

When the app or the demo page asks for it (form field save=1), an attempt is
kept in its own folder:

    recordings/2026-12-26_153012_老师/
        audio.wav          the recording, 16 kHz mono (what was analysed)
        assessment.json    Azure's answer, so it can be graded again offline
        result.json        what the server answered at the time
        meta.json          word, the tones really said, a note, the time

"said" holds the tones the speaker really said, e.g. [3, 4] when lǎo shī was
said with a 4th tone on purpose. It is the ground truth for measuring the tone
check (evaluate_recordings.py). Empty means "the correct tones".

Attempts from the recording session (/session) also keep the card ("task"),
the speaker's name, the card's section and boundary type. Recording the same
card again marks the earlier take "discarded", so only the last one counts.

Recordings are personal data: the folder is ignored by git.
"""

import json
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

DEFAULT_DIR = Path(__file__).resolve().parent.parent / "recordings"
MAX_NOTE = 200


@dataclass(frozen=True)
class Attempt:
    folder: Path
    word: str
    said: list[int]  # tones really said, one per syllable (surface tones)
    note: str
    meta: dict  # everything in meta.json (task, speaker, section, ...)

    @property
    def wav(self) -> bytes:
        return (self.folder / "audio.wav").read_bytes()

    @property
    def assessment(self) -> dict | None:
        """None: Azure did not answer when this was recorded."""
        return json.loads((self.folder / "assessment.json").read_text("utf-8"))


def parse_said(text: str | None, syllable_count: int) -> list[int] | None:
    """'3 4', '3,4' or '34' -> [3, 4]. None if empty. ValueError if wrong."""
    digits = re.sub(r"[\s,;/-]", "", text or "")
    if not digits:
        return None
    if not digits.isdigit() or any(d not in "12345" for d in digits):
        raise ValueError("Write the tones you said as numbers 1-5, e.g. '3 4'.")
    if len(digits) != syllable_count:
        raise ValueError(
            f"Give one tone per character: {syllable_count} expected, "
            f"{len(digits)} given."
        )
    return [int(d) for d in digits]


def save_attempt(
    folder: Path,
    word: str,
    wav: bytes,
    assessment: dict | None,
    result: dict,
    said: list[int],
    note: str = "",
    extra: dict | None = None,
) -> str:
    """Store one attempt; returns the name of its folder. `extra` adds
    fields to meta.json (the session card, the speaker, ...)."""
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    name, n = f"{stamp}_{word}", 1
    while (folder / name).exists():  # two attempts in the same second
        n += 1
        name = f"{stamp}_{word}_{n}"
    target = folder / name
    target.mkdir(parents=True)
    (target / "audio.wav").write_bytes(wav)
    _write_json(target / "assessment.json", assessment)
    _write_json(target / "result.json", result)
    meta = {
        "word": word,
        "said": said,
        "note": note.strip()[:MAX_NOTE],
        "time": datetime.now().isoformat(timespec="seconds"),
        **(extra or {}),
    }
    _write_json(target / "meta.json", meta)
    return name


def load_attempts(
    folder: Path = DEFAULT_DIR, include_discarded: bool = False
) -> list[Attempt]:
    attempts = []
    for meta_file in sorted(folder.glob("*/meta.json")):
        meta = json.loads(meta_file.read_text("utf-8"))
        if meta.get("discarded") and not include_discarded:
            continue
        attempts.append(
            Attempt(
                meta_file.parent,
                meta["word"],
                meta["said"],
                meta.get("note", ""),
                meta,
            )
        )
    return attempts


def discard_takes(folder: Path, speaker: str, task: str) -> int:
    """Mark the speaker's earlier takes of a session card as discarded."""
    count = 0
    for attempt in load_attempts(folder):
        if (attempt.meta.get("speaker"), attempt.meta.get("task")) == (speaker, task):
            attempt.meta["discarded"] = True
            _write_json(attempt.folder / "meta.json", attempt.meta)
            count += 1
    return count


def _write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
