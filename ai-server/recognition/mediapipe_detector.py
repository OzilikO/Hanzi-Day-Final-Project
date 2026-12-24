"""Object detection with MediaPipe, like the object_detector.py demo of Week 8.

The MediaPipe models are trained on the COCO dataset and know 80 everyday
objects (cup, chair, cell phone, apple, ...). They follow the 4-step pattern of
the MediaPipe Tasks API: BaseOptions -> ObjectDetectorOptions ->
create_from_options -> detect.
"""

import threading
import zipfile
from pathlib import Path

import mediapipe as mp
import numpy as np
from mediapipe.tasks import python
from mediapipe.tasks.python import vision
from PIL import Image

from recognition.base import Box, Detection, Recognizer

NOT_OBJECTS = {"???", "background"}


class MediaPipeDetector(Recognizer):
    """A MediaPipe object detector (.tflite model file)."""

    def __init__(
        self,
        name: str,
        description: str,
        model_path: Path,
        score_threshold: float = 0.3,
        max_results: int = 10,
    ):
        super().__init__(name, description)
        self.model_path = Path(model_path)
        options = vision.ObjectDetectorOptions(
            base_options=python.BaseOptions(model_asset_path=str(self.model_path)),
            running_mode=vision.RunningMode.IMAGE,
            score_threshold=score_threshold,
            max_results=max_results,
        )
        self._detector = vision.ObjectDetector.create_from_options(options)
        # One detector object is not meant to be used by two requests at once.
        self._lock = threading.Lock()

    def detect(self, image: Image.Image) -> list[Detection]:
        pixels = np.ascontiguousarray(np.asarray(image.convert("RGB")))
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=pixels)
        with self._lock:
            result = self._detector.detect(mp_image)

        detections = []
        for found in result.detections:
            best = found.categories[0]
            box = found.bounding_box
            detections.append(
                Detection(
                    label=best.category_name,
                    score=float(best.score),
                    box=Box(box.origin_x, box.origin_y, box.width, box.height),
                )
            )
        return sorted(detections, key=lambda d: d.score, reverse=True)

    def info(self) -> dict:
        return {**super().info(), "file": self.model_path.name}


def model_labels(model_path: Path) -> list[str]:
    """The labels a MediaPipe model can output.

    A .tflite model file is also a zip archive that holds its label list.
    "???" marks unused class numbers and "background" means "no object"
    (SSD MobileNetV2), so both are left out.
    """
    with zipfile.ZipFile(model_path) as archive:
        name = next(n for n in archive.namelist() if n.endswith(".txt"))
        lines = archive.read(name).decode("utf-8").splitlines()
    labels = (line.strip() for line in lines)
    return [label for label in labels if label and label not in NOT_OBJECTS]
