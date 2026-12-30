"""Object detection with Hugging Face Transformers, with the pipeline of Week 9.

pipeline("object-detection") does the three steps in one call: the image
processor resizes the photo, the model runs, and the boxes are read out.
It uses the graphics card when there is one.
"""

import threading
from pathlib import Path

from PIL import Image

from recognition.base import Box, Detection, Recognizer

# Some models use the older names of the PASCAL VOC data set for COCO objects.
COCO_NAMES = {
    "aeroplane": "airplane",
    "diningtable": "dining table",
    "motorbike": "motorcycle",
    "pottedplant": "potted plant",
    "sofa": "couch",
    "tvmonitor": "tv",
}


class HuggingFaceDetector(Recognizer):
    def __init__(
        self,
        name: str,
        description: str,
        model_path: Path,
        score_threshold: float = 0.3,
        device: str | None = None,  # "cpu" or "cuda"; None: the best there is
    ):
        super().__init__(name, description)
        import torch
        from transformers import pipeline
        from transformers.utils.logging import disable_progress_bar

        disable_progress_bar()  # it fills the server's log

        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.score_threshold = score_threshold
        self._pipeline = pipeline(
            "object-detection", model=str(model_path), device=self.device
        )
        self._lock = threading.Lock()
        self.detect(Image.new("RGB", (640, 480)))  # the first run is slow

    def detect(self, image: Image.Image) -> list[Detection]:
        with self._lock:
            found = self._pipeline(image.convert("RGB"), threshold=self.score_threshold)
        detections = [
            Detection(
                label=COCO_NAMES.get(item["label"], item["label"]),
                score=float(item["score"]),
                box=_box(item["box"]),
            )
            for item in found
        ]
        return sorted(detections, key=lambda d: d.score, reverse=True)

    def info(self) -> dict:
        return {**super().info(), "device": self.device}


def _box(corners: dict) -> Box:
    x, y = corners["xmin"], corners["ymin"]
    return Box(x, y, corners["xmax"] - x, corners["ymax"] - y)
