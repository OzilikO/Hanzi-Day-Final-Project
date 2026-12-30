"""Tests with the real MediaPipe models.

They are skipped when MediaPipe or a model file is missing. CI downloads the
models first, so there they always run.
"""

from functools import cache
from pathlib import Path

import pytest

from recognition.images import load_image
from recognition.models import MEDIAPIPE, MODELS
from recognition.vocabulary import Vocabulary

pytest.importorskip("mediapipe")
from recognition.mediapipe_detector import MediaPipeDetector, model_labels

CUP_PHOTO = Path(__file__).parent / "data" / "cup.jpg"

downloaded = [i for i in MODELS.values() if i.framework == MEDIAPIPE and i.downloaded]
needs_models = pytest.mark.skipif(not downloaded, reason="no models downloaded")


@cache
def load(info):
    """Load a model once and keep it until the end, as the server does.

    MediaPipe 1.5.0 on Windows sometimes hangs when a detector is destroyed, or
    in the next detection after that.
    """
    return MediaPipeDetector(info.name, info.description, info.path)


@needs_models
@pytest.mark.parametrize("info", downloaded, ids=lambda info: info.name)
def test_every_label_of_the_model_has_a_chinese_word(info):
    labels = model_labels(info.path)
    assert len(labels) == 80
    missing = [label for label in labels if Vocabulary.load().lookup(label) is None]
    assert missing == []


@needs_models
@pytest.mark.parametrize("info", downloaded, ids=lambda info: info.name)
def test_model_finds_the_cup(info):
    image = load_image(CUP_PHOTO.read_bytes())
    guesses = Vocabulary.load().guesses(load(info).detect(image))
    assert "cup" in [g["label"] for g in guesses]
