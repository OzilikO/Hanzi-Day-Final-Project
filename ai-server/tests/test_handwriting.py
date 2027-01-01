"""Photos of handwriting. The photos are drawn here; the model that reads them is
made up, so the tests need no model file."""

import base64
import io
import json

import cv2
import numpy as np
import pytest
from PIL import Image

from app import create_app
from lessons.lesson import CHARACTERS_FILE
from recognition.vocabulary import Vocabulary
from tests.test_app import FakeRecognizer
from writing.ink import NoInk, find_ink, pieces
from writing.photo import check_photo
from writing.reader import Reader, Reading
from writing.strokes import evenly, find_strokes

CHARACTERS = json.loads(CHARACTERS_FILE.read_text(encoding="utf-8"))


class FakeReader(Reader):
    """Gives the answers one after the other, the last one again and again."""

    def __init__(self, *answers: Reading):
        self.answers = list(answers)
        self.seen = []

    def read(self, writing):
        self.seen.append(writing)
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]


CUP = Reading("杯", {"杯": 0.98, "林": 0.01})


def model(han: str) -> list[np.ndarray]:
    return [
        np.array([(x / 1024, (900 - y) / 1024) for x, y in median])
        for median in CHARACTERS[han]["medians"]
    ]


def write(image: np.ndarray, strokes, size=600, at=(200, 150), pen=14) -> np.ndarray:
    """Draws strokes; returns where they are in the picture."""
    lines = [stroke * size + np.array(at) for stroke in strokes]
    for line in lines:
        points = np.int32(line).reshape(-1, 1, 2)
        cv2.polylines(image, [points], False, (35, 35, 40), pen, cv2.LINE_AA)
    return lines


def sheet() -> np.ndarray:
    return np.full((1000, 1000, 3), 236, np.uint8)


def photo(image: np.ndarray) -> Image.Image:
    return Image.fromarray(image)


def jpeg(image: np.ndarray) -> bytes:
    buffer = io.BytesIO()
    photo(image).save(buffer, format="JPEG", quality=85)
    return buffer.getvalue()


# ---- the ink ----


def test_ink_is_found_in_the_shadow():
    image = sheet()
    lines = np.vstack(write(image, model("杯")))
    shadow = np.linspace(1, 0.45, 1000)[None, :, None]
    writing = find_ink(photo((image * shadow).astype(np.uint8)))
    width, height = np.ptp(lines, axis=0) + 14
    assert writing.mask.shape == pytest.approx((height, width), abs=8)


def test_ruled_lines_table_and_dirt_are_not_ink():
    image = sheet()
    for y in range(60, 1000, 110):  # gray lines: color does not give them away
        cv2.line(image, (0, y), (999, y + 9), (120, 120, 120), 3)
    lines = np.vstack(write(image, model("杯")))
    cv2.circle(image, (900, 900), 2, (40, 40, 40), -1)
    image[:, :70] = (70, 50, 40)
    writing = find_ink(photo(image))
    width, height = np.ptp(lines, axis=0) + 14
    assert writing.mask.shape == pytest.approx((height, width), abs=12)


def test_empty_paper_has_no_ink():
    image = sheet()
    noise = np.random.default_rng(1).normal(0, 4, image.shape)
    with pytest.raises(NoInk):
        find_ink(photo(np.clip(image + noise, 0, 255).astype(np.uint8)))


def test_red_pen_is_ink_too():
    image = sheet()
    cv2.line(image, (200, 500), (800, 480), (225, 40, 40), 14)
    assert find_ink(photo(image)).mask.shape[1] == pytest.approx(614, abs=10)


def test_characters_of_a_word_are_cut_apart():
    image = sheet()
    write(image, model("杯"), size=380, at=(80, 300))
    write(image, model("子"), size=380, at=(520, 300))
    found = pieces(find_ink(photo(image)))
    widths = [piece.mask.shape[1] for piece in found]
    assert sum(250 < width < 420 for width in widths) >= 2


# ---- the strokes ----


@pytest.mark.parametrize("han", ["三", "人", "杯", "水", "明", "书"])
def test_every_stroke_is_found_where_it_was_written(han):
    strokes = model(han)
    middle = np.vstack(strokes).mean(axis=0)
    # Smaller, narrower and a little slanted, like written by a person.
    turn = np.array([[0.8, 0.05], [-0.03, 0.95]])
    strokes = [(stroke - middle) @ turn + middle for stroke in strokes]
    image = np.zeros((1000, 1000), np.uint8)
    lines = [stroke * 600 + 150 for stroke in strokes]
    for line in lines:
        cv2.polylines(image, [np.int32(line)], False, 255, 16)
    found = find_strokes(image, model(han))
    assert found.missing == 0 and found.extra == []
    for line, stroke in zip(lines, found.strokes, strict=True):
        apart = np.hypot(*(evenly(line, 16) - evenly(stroke, 16)).T).mean()
        assert apart < 0.05 * 600


@pytest.mark.parametrize(("han", "gone"), [("三", 0), ("杯", 5), ("书", 3)])
def test_a_missing_stroke_is_noticed(han, gone):
    image = np.zeros((900, 900), np.uint8)
    for n, stroke in enumerate(model(han)):
        if n != gone:
            cv2.polylines(image, [np.int32(stroke * 600 + 150)], False, 255, 16)
    found = find_strokes(image, model(han))
    assert [n for n, s in enumerate(found.strokes) if s is None] == [gone]


def test_a_stroke_too_many_is_noticed():
    image = np.zeros((1000, 1000), np.uint8)
    for stroke in model("三"):
        cv2.polylines(image, [np.int32(stroke * 600 + 150)], False, 255, 16)
    cv2.line(image, (620, 270), (640, 430), 255, 16)
    assert len(find_strokes(image, model("三")).extra) == 1


# ---- the whole answer ----


def test_result_is_in_the_square_of_the_app():
    image = sheet()
    write(image, model("杯"), size=300, at=(600, 620))  # small, in the corner
    result = check_photo(
        photo(image), "杯", CHARACTERS["杯"]["medians"], FakeReader(CUP)
    )
    assert result["candidates"] == ["杯", "林"] and result["chance"] == 0.98
    assert len(result["strokes"]) == 8 and result["extra"] == []
    for stroke, line in zip(result["strokes"], model("杯"), strict=True):
        assert np.abs(np.mean(stroke, axis=0) - evenly(line).mean(axis=0)).max() < 0.05
    picture = Image.open(io.BytesIO(base64.b64decode(result["picture"])))
    alpha = np.asarray(picture)[:, :, 3]
    assert picture.size == (480, 480) and alpha[0, 0] == 0 and alpha.max() > 200


def test_a_character_is_looked_for_in_a_word():
    image = sheet()
    write(image, model("杯"), size=380, at=(80, 300))
    write(image, model("子"), size=380, at=(520, 300))
    word = Reading("杯子", {"子": 0.9, "杯": 0.8})
    other = Reading("子", {"子": 0.99})
    reader = FakeReader(word, other, CUP, other)
    result = check_photo(photo(image), "杯", CHARACTERS["杯"]["medians"], reader)
    assert len(reader.seen) > 2 and result["candidates"][0] == "杯"


def test_strokes_are_left_out_when_the_ink_is_something_else():
    image = sheet()
    cv2.line(image, (200, 500), (800, 500), (30, 30, 30), 14)
    answer = Reading("一", {"一": 0.99})
    result = check_photo(
        photo(image),
        "鼻",
        [[[x, 900 - 60 * k] for x in (100, 900)] for k in range(14)],
        FakeReader(answer),
    )
    assert result["strokes"] == [] and result["chance"] == 0


def test_decoding_joins_repeats():
    reader = FakeReader(CUP)
    reader._characters = ["blank", "a", "杯", "子"]
    steps = np.array(
        [[0.9, 0, 0.1, 0], [0.1, 0, 0.9, 0], [0.2, 0, 0.8, 0], [0, 0.3, 0, 0.7]]
    )
    reading = reader.decode(steps)
    assert reading.text == "杯子"
    assert reading.chances == {"杯": 0.9, "子": 0.7}
    assert reading.rank("子") == 1 and reading.rank("水") == -1


# ---- the API ----


def client(reader):
    return create_app(
        {"fake": FakeRecognizer()},
        Vocabulary.load(),
        "fake",
        assessor=None,
        tutor_settings=None,
        reader=reader,
    ).test_client()


def send(client, han="杯", data=None):
    form = {"han": han}
    if data is not None:
        form["image"] = (io.BytesIO(data), "photo.jpg")
    return client.post(
        "/api/handwriting", data=form, content_type="multipart/form-data"
    )


def test_api():
    image = sheet()
    write(image, model("杯"))
    response = send(client(FakeReader(CUP)), data=jpeg(image))
    body = response.get_json()
    assert response.status_code == 200
    assert body["han"] == "杯" and len(body["strokes"]) == 8
    assert body["milliseconds"] > 0


def test_api_character_without_stroke_data():
    image = sheet()
    write(image, model("杯"))
    body = send(client(FakeReader(CUP)), "鑫", jpeg(image)).get_json()
    assert body["strokes"] == [] and body["candidates"] == ["杯", "林"]


@pytest.mark.parametrize(
    ("han", "data", "status"),
    [
        ("", b"", 400),
        ("杯子", b"", 400),
        ("cup", b"", 400),
        ("杯", None, 400),
        ("杯", b"no photo", 400),
        ("杯", jpeg(sheet()), 422),
    ],
)
def test_api_says_what_is_wrong(han, data, status):
    response = send(client(FakeReader(CUP)), han, data)
    assert response.status_code == status and response.get_json()["error"]


def test_api_without_the_model():
    assert send(client(None), data=b"").status_code == 503
