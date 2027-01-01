"""Read a handwritten character with a ready-made text recognition model.

PP-OCRv5 (PaddleOCR, Apache 2.0) reads lines of printed and handwritten Chinese.
It was the best of four on real handwriting, see docs/report-notes.md.
"""

import json
import threading
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from writing.ink import Writing

FOLDER = Path(__file__).resolve().parent.parent / "models" / "hf"
REPO = "PaddlePaddle/PP-OCRv5_server_rec_safetensors"
# A fixed commit, so the model can't change unnoticed.
REVISION = "542979d7cc3791732bb12af35313a6840952d79f"
NAME = "PP-OCRv5 server"
MARGIN = 0.1  # white around the character; less or more reads worse


@dataclass(frozen=True)
class ReaderInfo:
    name: str = "handwriting"

    @property
    def path(self) -> Path:
        return FOLDER / REPO.split("/")[1]

    @property
    def files(self) -> dict[str, Path]:
        """Download link -> where the file is kept."""
        base = f"https://huggingface.co/{REPO}/resolve/{REVISION}"
        names = ("config.json", "preprocessor_config.json", "model.safetensors")
        return {f"{base}/{name}": self.path / name for name in names}

    @property
    def downloaded(self) -> bool:
        return all(path.exists() for path in self.files.values())


@dataclass(frozen=True)
class Reading:
    text: str  # everything the model read, usually one character
    chances: dict[str, float]  # the likeliest characters, best first

    def rank(self, han: str) -> int:
        """0: the best guess, -1: not among the guesses."""
        guesses = list(self.chances)
        return guesses.index(han) if han in guesses else -1


class Reader:
    GUESSES = 10

    def __init__(self, info: ReaderInfo | None = None, device: str | None = None):
        import torch
        from transformers import AutoImageProcessor, AutoModelForTextRecognition
        from transformers.utils.logging import disable_progress_bar

        disable_progress_bar()
        info = info or ReaderInfo()
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self._processor = AutoImageProcessor.from_pretrained(info.path)
        model = AutoModelForTextRecognition.from_pretrained(info.path)
        self._model = model.to(self.device).eval()
        settings = json.loads(
            (info.path / "preprocessor_config.json").read_text(encoding="utf-8")
        )
        self._characters = settings["character_list"]
        self._lock = threading.Lock()

    @classmethod
    def load(cls) -> "Reader | None":
        """None when the model or Transformers is not there."""
        if not ReaderInfo().downloaded:
            return None
        try:
            return cls()
        except ImportError:
            return None

    def read(self, writing: Writing) -> Reading:
        import torch

        inputs = self._processor(images=on_paper(writing.gray), return_tensors="pt")
        with self._lock, torch.inference_mode():
            output = self._model(pixel_values=inputs["pixel_values"].to(self.device))
        # For every step from left to right the chance of every character.
        steps = output.last_hidden_state[0].float().cpu().numpy()
        return self.decode(steps)

    def decode(self, steps: np.ndarray) -> Reading:
        best = steps.argmax(axis=1)
        new = np.append(True, best[1:] != best[:-1])
        text = "".join(self._characters[i] for i in best[new] if i != 0)  # 0: blank
        chances = steps.max(axis=0)
        chances[0] = 0
        order = np.argsort(-chances)
        found = {}
        for i in order[: 5 * self.GUESSES]:
            character = self._characters[i]
            if "\u4e00" <= character <= "\u9fff" and len(found) < self.GUESSES:
                found[character] = round(float(chances[i]), 4)
        return Reading(text.strip(), found)


def on_paper(gray: np.ndarray) -> np.ndarray:
    """The writing in the middle of a white square, as an RGB image."""
    height, width = gray.shape
    side = round(max(height, width) * (1 + 2 * MARGIN))
    paper = np.full((side, side), 255, np.uint8)
    top, left = (side - height) // 2, (side - width) // 2
    paper[top : top + height, left : left + width] = gray
    return cv2.cvtColor(paper, cv2.COLOR_GRAY2RGB)
