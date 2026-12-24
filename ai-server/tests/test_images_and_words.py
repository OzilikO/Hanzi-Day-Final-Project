"""Tests for photo loading and the Chinese word list."""

import io
import re

import pytest
from PIL import Image

from recognition.images import BadImage, load_image
from recognition.vocabulary import Vocabulary

HAN = re.compile(r"^[\u4e00-\u9fff]+$")  # only Chinese characters
TONE_MARKS = set("āáǎàēéěèīíǐìōóǒòūúǔùǖǘǚǜü")


def test_phone_rotation_tag_is_applied():
    # A sideways phone photo: stored 40 wide x 20 high, with the EXIF tag
    # "rotate 90 degrees" (orientation 6). The model must see it upright.
    buffer = io.BytesIO()
    exif = Image.Exif()
    exif[0x0112] = 6
    Image.new("RGB", (40, 20)).save(buffer, format="JPEG", exif=exif)
    image = load_image(buffer.getvalue())
    assert image.size == (20, 40)


def test_other_colour_modes_become_rgb():
    buffer = io.BytesIO()
    Image.new("RGBA", (8, 8), (0, 0, 0, 0)).save(buffer, format="PNG")
    assert load_image(buffer.getvalue()).mode == "RGB"


def test_not_an_image():
    with pytest.raises(BadImage):
        load_image(b"\x00\x01 not an image")


def test_every_word_is_complete():
    vocabulary = Vocabulary.load()
    assert len(vocabulary.words) == 80
    for label, word in vocabulary.words.items():
        assert HAN.match(word.han), label
        assert word.en, label
        # Pinyin uses tone marks, not tone numbers.
        assert not re.search(r"\d", word.py), label
        syllable_marks = sum(ch in TONE_MARKS for ch in word.py)
        assert syllable_marks >= 1, label
