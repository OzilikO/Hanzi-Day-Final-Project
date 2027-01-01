"""The model of the help bot and its download. Only the standard library, so that
"python model.py" works everywhere, also on the virtual machine before the build."""

import urllib.request
from dataclasses import dataclass
from pathlib import Path

FOLDER = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Model:
    repo: str  # on Hugging Face
    revision: str  # a fixed commit, so the model can't change unnoticed
    weights: str = "onnx/model.onnx"

    @property
    def folder(self) -> Path:
        return FOLDER / "models" / self.repo.split("/")[1]

    def download(self) -> None:
        base = f"https://huggingface.co/{self.repo}/resolve/{self.revision}"
        for name in ("tokenizer.json", self.weights):
            path = self.folder / name
            if path.exists():
                continue
            print(f"Downloading {base}/{name}")
            path.parent.mkdir(parents=True, exist_ok=True)
            partial = path.with_name(path.name + ".part")
            urllib.request.urlretrieve(f"{base}/{name}", partial)
            partial.replace(path)  # only a complete file gets the real name


# 23 million parameters, 90 MB, Apache 2.0. Compared with others in
# docs/report-notes.md.
MINILM = Model(
    "sentence-transformers/all-MiniLM-L6-v2",
    "1110a243fdf4706b3f48f1d95db1a4f5529b4d41",
)

if __name__ == "__main__":
    MINILM.download()
