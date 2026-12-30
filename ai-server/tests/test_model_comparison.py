"""The comparison of the models: the page's API, the photo list, the measures."""

import json

import pytest
from test_app import FakeRecognizer, png

from app import create_app
from compare_models import mcnemar, measure, summary
from recognition.base import Detection
from recognition.benchmark import PER_WORD, Photo, choose, load_photos
from recognition.images import load_image
from recognition.models import HUGGING_FACE, MODELS, ModelInfo
from recognition.vocabulary import Vocabulary

downloaded = [
    i for i in MODELS.values() if i.framework == HUGGING_FACE and i.downloaded
]


def test_compare_asks_every_model():
    client = create_app(
        {
            "detr_resnet50": FakeRecognizer("detr_resnet50", [Detection("cup", 0.9)]),
            "ssd_mobilenet_v2": FakeRecognizer("ssd_mobilenet_v2"),
        },
        Vocabulary.load(),
    ).test_client()
    answer = client.post("/api/compare", data={"image": (png_file(), "photo.png")})
    first, second = answer.get_json()["results"]
    assert (first["framework"], first["guesses"][0]["han"]) == ("Hugging Face", "杯子")
    assert (second["framework"], second["guesses"]) == ("MediaPipe", [])
    assert client.post("/api/compare").status_code == 400
    assert "Compare the models" in client.get("/compare").get_data(as_text=True)


def test_a_model_that_cannot_load_is_left_out(monkeypatch):
    from recognition import load

    def load_recognizer(info):
        if info.name == "broken":
            raise ImportError("timm is missing")
        return FakeRecognizer(info.name)

    models = [ModelInfo("broken", ""), ModelInfo("fine", "")]
    monkeypatch.setattr(load, "available", lambda: models)
    monkeypatch.setattr(load, "load_recognizer", load_recognizer)
    assert list(load.load_recognizers()) == ["fine"]


def png_file():
    import io

    return io.BytesIO(png())


def test_photo_list_is_balanced():
    photos = load_photos()
    labels = Vocabulary.load().words.keys()
    counts = {label: sum(p.main == label for p in photos) for label in labels}
    assert sum(counts.values()) == len(photos) == len({p.file for p in photos})
    assert max(counts.values()) == PER_WORD
    assert all(p.main in p.labels for p in photos)


def test_choose_takes_the_largest_object():
    def thing(image, category, area, crowd=0):
        return {
            "image_id": image,
            "category_id": category,
            "area": area,
            "iscrowd": crowd,
        }

    coco = {
        "categories": [{"id": 1, "name": "cup"}, {"id": 2, "name": "person"}],
        "images": [
            {"id": i, "file_name": f"{i}.jpg", "width": 100, "height": 100}
            for i in (1, 2, 3)
        ],
        "annotations": [
            thing(1, 1, 3000),
            thing(1, 2, 9000, crowd=1),  # a crowd is not one object
            thing(2, 1, 900),  # too small
        ],
    }
    assert choose(coco) == [
        {"file": "1.jpg", "main": "cup", "labels": ["cup", "person"]}
    ]


def test_measures(tmp_path, monkeypatch):
    monkeypatch.setattr("recognition.benchmark.PHOTOS_DIR", tmp_path)
    # The size comes from the files, and those of DETR are not on every computer.
    monkeypatch.setattr(ModelInfo, "megabytes", 167)
    photos = [
        Photo("a.png", "cup", frozenset({"cup", "bowl"})),
        Photo("b.png", "bowl", frozenset({"cup", "bowl"})),
        Photo("c.png", "dog", frozenset({"dog"})),
    ]
    for photo in photos:
        photo.path.write_bytes(png())
    model = FakeRecognizer("m", [Detection("cup", 0.9), Detection("bowl", 0.5)])
    result = summary("detr_resnet50", measure(model, photos, Vocabulary.load()), "cpu")
    assert (result["first"], result["in 3 words"]) == (33.3, 66.7)
    assert (result["in photo"], result["nothing"]) == (66.7, 0)


@pytest.mark.skipif(not downloaded, reason="no Hugging Face models downloaded")
@pytest.mark.parametrize("info", downloaded, ids=lambda info: info.name)
def test_hugging_face_models(info):
    pytest.importorskip("torch")
    pytest.importorskip("transformers")
    from recognition.huggingface_detector import COCO_NAMES
    from recognition.load import load_recognizer

    # Every word can be found, whatever the model calls it.
    names = json.loads((info.path / "config.json").read_text())["id2label"].values()
    known = {COCO_NAMES.get(name, name) for name in names}
    assert set(Vocabulary.load().words) <= known

    recognizer = load_recognizer(info, device="cpu")
    with open("tests/data/cup.jpg", "rb") as photo:
        best = recognizer.detect(load_image(photo.read()))[0]
    assert best.label == "cup"
    assert best.box.width > 100


def test_mcnemar():
    assert mcnemar(5, 5) == 1
    assert mcnemar(0, 0) == 1
    assert mcnemar(10, 0) == pytest.approx(2 / 2**10)
