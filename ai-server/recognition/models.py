"""The object recognition models the server can use.

All of them are ready-made and were trained on the same 80 COCO objects, so
they can be compared fairly: accuracy, speed and size.

- MediaPipe (Week 8): small convolutional networks made for phones.
- Hugging Face Transformers (Week 9): transformer networks, larger.

Download them with "python download_models.py".
"""

from dataclasses import dataclass
from pathlib import Path

MODELS_DIR = Path(__file__).resolve().parent.parent / "models"
MEDIAPIPE_URL = "https://storage.googleapis.com/mediapipe-models/object_detector"
MEDIAPIPE, HUGGING_FACE = "MediaPipe", "Hugging Face"


@dataclass(frozen=True)
class ModelInfo:
    """A MediaPipe model: one .tflite file."""

    name: str
    description: str
    framework: str = MEDIAPIPE

    @property
    def path(self) -> Path:
        return MODELS_DIR / f"{self.name}.tflite"

    @property
    def files(self) -> dict[str, Path]:
        """Download link -> where the file is kept."""
        return {
            f"{MEDIAPIPE_URL}/{self.name}/float32/latest/{self.path.name}": self.path
        }

    @property
    def downloaded(self) -> bool:
        return all(path.exists() for path in self.files.values())

    @property
    def megabytes(self) -> float:
        return sum(path.stat().st_size for path in self.files.values()) / 1e6


@dataclass(frozen=True)
class HuggingFaceInfo(ModelInfo):
    """A model from the Hugging Face Hub: a folder with three files."""

    framework: str = HUGGING_FACE
    repo: str = ""
    revision: str = ""  # a fixed commit, so the model can't change unnoticed

    @property
    def path(self) -> Path:
        return MODELS_DIR / "hf" / self.repo.split("/")[1]

    @property
    def files(self) -> dict[str, Path]:
        base = f"https://huggingface.co/{self.repo}/resolve/{self.revision}"
        names = ("config.json", "preprocessor_config.json", "model.safetensors")
        return {f"{base}/{name}": self.path / name for name in names}


MODELS = {
    info.name: info
    for info in [
        ModelInfo("efficientdet_lite0", "EfficientDet-Lite0: small and fast"),
        ModelInfo("efficientdet_lite2", "EfficientDet-Lite2: larger, more accurate"),
        ModelInfo("ssd_mobilenet_v2", "SSD MobileNetV2: an older, light design"),
        HuggingFaceInfo(
            "detr_resnet50",
            "DETR ResNet-50: the first transformer detector",
            repo="facebook/detr-resnet-50",
            revision="1d5f47bd3bdd2c4bbfa585418ffe6da5028b4c0b",
        ),
        HuggingFaceInfo(
            "rtdetr_v2_r18",
            "RT-DETRv2 R18: a newer transformer made for speed",
            repo="PekingU/rtdetr_v2_r18vd",
            revision="5650961749fa93567c0d46fc7f43ea4f9e914107",
        ),
    ]
}

DEFAULT_MODEL = "efficientdet_lite0"
