"""The three ready-made speech models from Hugging Face (Week 9).

All are Wav2Vec2ForCTC models used as they are, without training: they listen
to a recording and give, for every 20 ms, the probability of each symbol.

- PHONETIC writes Mandarin sounds and tones (ㄅ, ㄟ1): the main model.
- IPA writes the sounds of any language in the phonetic alphabet: a second
  opinion on consonants and vowels.
- CHARACTERS writes Chinese characters: would a listener get the word?

Licences: PHONETIC is CC BY-NC 4.0 (not for commercial use), the other two are
Apache 2.0.
"""

import json
import threading
from dataclasses import dataclass
from pathlib import Path

import numpy as np

SAMPLE_RATE = 16_000
FOLDER = Path(__file__).resolve().parent.parent / "models" / "hf"
CONFIG_FILES = ("config.json", "vocab.json", "preprocessor_config.json")


@dataclass(frozen=True)
class SpeechModelInfo:
    name: str
    repo: str
    revision: str  # a fixed commit, so the model can't change unnoticed
    weights: tuple[str, ...]
    language: str | None = None  # the adapter to load, for the MMS model
    blank: str = "<pad>"  # the "no symbol" of CTC

    @property
    def path(self) -> Path:
        return FOLDER / self.repo.split("/")[1]

    @property
    def files(self) -> dict[str, Path]:
        """Download link -> where the file is kept."""
        base = f"https://huggingface.co/{self.repo}/resolve/{self.revision}"
        return {
            f"{base}/{name}": self.path / name for name in CONFIG_FILES + self.weights
        }

    @property
    def downloaded(self) -> bool:
        return all(path.exists() for path in self.files.values())


PHONETIC = SpeechModelInfo(
    "phonetic",
    "Chuatury/wav2vec2-mms-1b-cmn-phonetic",
    "b2f8834adc476d2bb80225d9264f8649bb68ff43",
    ("model.safetensors", "adapter.cmn_phonetic.safetensors"),
    language="cmn_phonetic",
    blank="[PAD]",
)
IPA = SpeechModelInfo(
    "ipa",
    "facebook/wav2vec2-lv-60-espeak-cv-ft",
    "ae45363bf3413b374fecd9dc8bc1df0e24c3b7f4",
    ("pytorch_model.bin",),
)
CHARACTERS = SpeechModelInfo(
    "characters",
    "jonatasgrosman/wav2vec2-large-xlsr-53-chinese-zh-cn",
    "99ccb2737be22b8bb50dcfcc39ad4d567fb90cfd",
    ("pytorch_model.bin",),
)
SPEECH_MODELS = (PHONETIC, IPA, CHARACTERS)


@dataclass(frozen=True)
class Emission:
    """What a model heard: log probabilities, one row per 20 ms."""

    log_probs: np.ndarray  # (time, symbols)
    symbols: dict[str, int]  # symbol -> column
    blank: int

    def text(self) -> list[str]:
        """The most likely symbols (CTC: join repeats, drop blanks)."""
        names = {column: symbol for symbol, column in self.symbols.items()}
        best = self.log_probs.argmax(axis=1)
        changed = np.append(True, best[1:] != best[:-1])
        return [names[i] for i in best[changed] if i != self.blank]


class SpeechModel:
    def __init__(self, info: SpeechModelInfo, device: str | None = None):
        import torch
        from transformers import AutoFeatureExtractor, Wav2Vec2ForCTC
        from transformers.utils.logging import disable_progress_bar

        disable_progress_bar()  # it fills the server's log

        self.info = info
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        options = {"target_lang": info.language} if info.language else {}
        self._extractor = AutoFeatureExtractor.from_pretrained(info.path)
        self._model = Wav2Vec2ForCTC.from_pretrained(
            info.path,
            # Half precision needs half the memory; CPUs are slow with it.
            dtype=torch.float16 if self.device == "cuda" else torch.float32,
            **options,
        )
        self._model.to(self.device).eval()
        symbols = json.loads((info.path / "vocab.json").read_text(encoding="utf-8"))
        self.symbols = symbols[info.language] if info.language else symbols
        self._lock = threading.Lock()

    def listen(self, samples: np.ndarray) -> Emission:
        import torch

        inputs = self._extractor(
            samples, sampling_rate=SAMPLE_RATE, return_tensors="pt"
        ).input_values
        with self._lock, torch.inference_mode():
            logits = self._model(inputs.to(self.device, self._model.dtype)).logits[0]
            log_probs = logits.float().log_softmax(dim=-1).cpu().numpy()
        return Emission(log_probs, self.symbols, self.symbols[self.info.blank])
