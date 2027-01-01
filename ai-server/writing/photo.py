"""From a photo of a handwritten character to what the app shows about it."""

import base64

import cv2
import numpy as np
from PIL import Image

from writing.ink import Writing, find_ink, pieces
from writing.reader import Reader, Reading
from writing.strokes import find_strokes

BOX, BASELINE = 1024, 900  # of the character data, in which y goes up
PICTURE = 480  # pixels of the picture for the app
CANDIDATES = 5
UNCLEAR = 0.4  # more strokes missing than this: the ink can't be told apart


def check_photo(photo: Image.Image, han: str, medians: list, reader: Reader) -> dict:
    """Is it `han`, and where are its strokes? All points are in the writing
    square of the app: (0, 0) is the top left, (1, 1) the bottom right."""
    writing, reading = _find(find_ink(photo), han, reader)
    model = [
        np.array([(x / BOX, (BASELINE - y) / BOX) for x, y in median])
        for median in medians
    ]
    strokes, extra = [], []
    # Ink that looks like something else has no strokes of this character.
    if model and reading.rank(han) >= 0:
        found = find_strokes(writing.mask, model)
        if found.missing <= UNCLEAR * len(model):
            strokes, extra = found.strokes, found.extra
    place = _Place(writing.mask.shape, model)
    return {
        "han": han,
        "candidates": list(reading.chances)[:CANDIDATES],
        "chance": reading.chances.get(han, 0.0),
        "strokes": [None if s is None else place.points(s) for s in strokes],
        "extra": [place.points(line) for line in extra],
        "picture": base64.b64encode(place.picture(writing.gray)).decode(),
    }


def _find(writing: Writing, han: str, reader: Reader) -> tuple[Writing, Reading]:
    """The character on the sheet. With several on it, e.g. a whole word, the one
    that looks most like `han`."""
    whole = reader.read(writing)
    if len(whole.text) == 1:
        return writing, whole
    best = (writing, whole)
    for piece in pieces(writing):
        reading = reader.read(piece)
        chance = reading.chances.get(han, 0)
        # Cut out it can be a little less clear than in the whole word.
        if chance > best[1].chances.get(han, 0) * (0.5 if best[0] is writing else 1):
            best = (piece, reading)
    return best


class _Place:
    """Puts the writing into the square, as large as the model character: a
    photo does not tell how large it was meant to be."""

    def __init__(self, shape: tuple[int, int], model: list[np.ndarray]):
        points = np.vstack(model) if model else np.array([[0.1, 0.1], [0.9, 0.9]])
        low, high = points.min(axis=0), points.max(axis=0)
        size = np.array([shape[1], shape[0]], float)
        # By the longer side of the model, so 一 is as long as it should be.
        side = int((high - low).argmax())
        self.scale = min((high - low)[side] / size[side], 0.96 / size.max())
        corner = (low + high) / 2 - size * self.scale / 2
        # The whole writing stays inside of the square.
        self.corner = np.clip(corner, 0.02, 0.98 - size * self.scale)

    def points(self, line: np.ndarray) -> list[list[float]]:
        return np.round(line * self.scale + self.corner, 4).tolist()

    def picture(self, gray: np.ndarray) -> bytes:
        """The writing as a PNG of the whole square; the paper is transparent."""
        scale = self.scale * PICTURE
        matrix = np.array(
            [
                [scale, 0, self.corner[0] * PICTURE],
                [0, scale, self.corner[1] * PICTURE],
            ]
        )
        ink = cv2.warpAffine(
            255 - gray, matrix, (PICTURE, PICTURE), flags=cv2.INTER_AREA
        )
        image = np.zeros((PICTURE, PICTURE, 4), np.uint8)
        image[:, :] = (28, 28, 28, 0)  # the ink of the app
        image[:, :, 3] = np.clip(ink * 1.3, 0, 255)
        return cv2.imencode(".png", image)[1].tobytes()
