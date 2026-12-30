"""Load the models that are downloaded."""

import importlib.util
import logging

from recognition.base import Recognizer
from recognition.models import HUGGING_FACE, MODELS, ModelInfo

logger = logging.getLogger("hanziday-ai")


def load_recognizer(info: ModelInfo, **options) -> Recognizer:
    if info.framework == HUGGING_FACE:
        from recognition.huggingface_detector import HuggingFaceDetector as Detector
    else:
        from recognition.mediapipe_detector import MediaPipeDetector as Detector
    return Detector(info.name, info.description, info.path, **options)


def available() -> list[ModelInfo]:
    """Downloaded models. The Hugging Face ones also need PyTorch, which is
    optional (requirements-huggingface.txt)."""
    torch = importlib.util.find_spec("torch") and importlib.util.find_spec(
        "transformers"
    )
    return [
        info
        for info in MODELS.values()
        if info.downloaded and (torch or info.framework != HUGGING_FACE)
    ]


def load_recognizers() -> dict[str, Recognizer]:
    recognizers = {}
    for info in available():
        try:
            recognizers[info.name] = load_recognizer(info)
        except (ImportError, OSError, RuntimeError) as error:
            # e.g. a package is missing or the graphics card is full: the
            # server can do its work with the other models.
            logger.warning("%s was not loaded: %s", info.name, error)
            continue
        logger.info("Loaded %s (%s)", info.name, info.framework)
    if not recognizers:
        raise SystemExit("No models found. Run: python download_models.py")
    return recognizers
