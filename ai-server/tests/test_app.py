"""API tests with a fake model, so they need neither MediaPipe nor model files."""

import io
import re

import pytest
from PIL import Image

from app import create_app
from recognition.base import Box, Detection, Recognizer
from recognition.vocabulary import Vocabulary


class FakeRecognizer(Recognizer):
    def __init__(self, name="fake", detections=None):
        super().__init__(name, "a fake model for tests")
        self.detections = detections if detections is not None else []
        self.seen = None

    def detect(self, image):
        self.seen = image
        return self.detections


def png(width=40, height=30, color=(200, 120, 40)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), color).save(buffer, format="PNG")
    return buffer.getvalue()


def post_photo(client, data=None, query=""):
    files = {} if data is None else {"image": (io.BytesIO(data), "photo.png")}
    return client.post(
        f"/api/recognize{query}", data=files, content_type="multipart/form-data"
    )


@pytest.fixture
def table_scene():
    return FakeRecognizer(
        "fake",
        [
            Detection("something new", 0.95, Box(0, 0, 5, 5)),  # no Chinese word
            Detection("cup", 0.81, Box(10, 5, 12, 14)),
            Detection("dining table", 0.62, Box(0, 15, 40, 15)),
            Detection("cup", 0.55, Box(25, 5, 10, 12)),  # second cup, lower score
            Detection("spoon", 0.41, Box(2, 20, 8, 3)),
            Detection("bowl", 0.35, Box(30, 20, 9, 6)),
        ],
    )


@pytest.fixture
def client(table_scene):
    recognizers = {"fake": table_scene, "other": FakeRecognizer("other")}
    return create_app(recognizers, Vocabulary.load(), "fake").test_client()


def test_service_info(client):
    body = client.get("/").get_json()
    assert body["service"] == "hanziday-ai"
    assert re.fullmatch(r"\d+\.\d+\.\d+", body["version"])  # from VERSION
    assert body["default_model"] == "fake"
    assert body["models"] == ["fake", "other"]
    assert body["words"] == 80


def test_models_list_marks_the_default(client):
    models = client.get("/api/models").get_json()
    assert [(m["name"], m["default"]) for m in models] == [
        ("fake", True),
        ("other", False),
    ]


def test_recognize_returns_the_best_three_words(client):
    response = post_photo(client, png())
    assert response.status_code == 200
    body = response.get_json()
    assert body["model"] == "fake"
    assert body["image"] == {"width": 40, "height": 30}

    guesses = body["guesses"]
    # Unknown labels are skipped, the two cups become one guess, and only the
    # three best different words are returned.
    assert [g["label"] for g in guesses] == ["cup", "dining table", "spoon"]
    assert guesses[0] == {
        "label": "cup",
        "han": "杯子",
        "py": "bēizi",
        "en": "cup",
        "category": "kitchen",
        "score": 0.81,
        "box": {"x": 10, "y": 5, "width": 12, "height": 14},
    }


def test_chinese_is_sent_as_utf8_not_escaped(client):
    raw = post_photo(client, png()).get_data()
    assert "杯子".encode() in raw


def test_choose_another_model(client):
    body = post_photo(client, png(), "?model=other").get_json()
    assert body["model"] == "other"
    assert body["guesses"] == []  # nothing found -> the app lets the user type


def test_unknown_model(client):
    response = post_photo(client, png(), "?model=nope")
    assert response.status_code == 404
    assert "Unknown model" in response.get_json()["error"]


def test_missing_photo(client):
    response = post_photo(client)
    assert response.status_code == 400
    assert "image" in response.get_json()["error"]


def test_file_that_is_not_an_image(client):
    response = post_photo(client, b"this is not a photo")
    assert response.status_code == 400
    assert "not a readable image" in response.get_json()["error"]


def test_get_is_not_allowed_on_recognize(client):
    response = client.get("/api/recognize")
    assert response.status_code == 405
    assert "error" in response.get_json()


def test_large_photo_is_made_smaller_before_the_model(table_scene, client):
    post_photo(client, png(4000, 3000))
    assert max(table_scene.seen.size) == 1280
    assert table_scene.seen.size == (1280, 960)
