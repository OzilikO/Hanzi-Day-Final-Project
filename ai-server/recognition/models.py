"""The object recognition models the server can use.

All three are MediaPipe object detectors trained on the same COCO objects, so
they can be compared fairly: accuracy, speed and file size. Download them with
"python download_models.py".
"""

from dataclasses import dataclass
from pathlib import Path

MODELS_DIR = Path(__file__).resolve().parent.parent / "models"
BASE_URL = "https://storage.googleapis.com/mediapipe-models/object_detector"


@dataclass(frozen=True)
class ModelInfo:
    name: str
    description: str

    @property
    def file(self) -> str:
        return f"{self.name}.tflite"

    @property
    def path(self) -> Path:
        return MODELS_DIR / self.file

    @property
    def url(self) -> str:
        return f"{BASE_URL}/{self.name}/float32/latest/{self.file}"


MODELS = {
    info.name: info
    for info in [
        ModelInfo("efficientdet_lite0", "EfficientDet-Lite0: small and fast"),
        ModelInfo("efficientdet_lite2", "EfficientDet-Lite2: larger, more accurate"),
        ModelInfo("ssd_mobilenet_v2", "SSD MobileNetV2: an older, light design"),
    ]
}

DEFAULT_MODEL = "efficientdet_lite0"
