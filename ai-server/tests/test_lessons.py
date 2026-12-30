"""Tests of the lesson that teaches a photographed word."""

import json

import pytest
from test_pronunciation import FakeAssessor, make_client

from lessons.lesson import LessonBook, sentence_pinyin
from pronunciation.syllables import syllables_for
from recognition.vocabulary import VOCABULARY_FILE

WORDS = json.loads(VOCABULARY_FILE.read_text(encoding="utf-8")).values()


@pytest.fixture(scope="module")
def book():
    return LessonBook.load()


def test_every_word_of_the_vocabulary_has_a_complete_lesson(book):
    for word in WORDS:
        lesson = book.lesson(word["han"])
        assert lesson["category"], word
        assert lesson["example"]["english"], word
        for character in lesson["characters"]:
            assert character["meaning"], word
            assert len(character["strokes"]) == len(character["medians"]) > 0, word


def test_readings_agree_with_the_vocabulary():
    """Two sources: written by hand in coco_words.json, and pypinyin."""
    for word in WORDS:
        reading = "".join(s.pinyin for s in syllables_for(word["han"]))
        assert reading == word["py"].replace(" ", ""), word["han"]


def test_sentences_use_their_word(book):
    for word, example in book.examples.items():
        assert word in example.sentence


def test_lesson_of_cup(book):
    lesson = book.lesson("杯子")
    assert lesson["category"] == "kitchen"
    assert lesson["measure"]["han"] == "一个杯子"
    cup = lesson["characters"][0]
    assert (cup["pinyin"], cup["radical"], len(cup["strokes"])) == ("bēi", "木", 8)


def test_sentence_pinyin():
    assert sentence_pinyin("他坐在长椅上。") == "tā zuò zài cháng yǐ shàng"
    assert sentence_pinyin("这只狗很可爱。") == "zhè zhī gǒu hěn kě ài"
    assert sentence_pinyin("我的背包在哪儿？") == "wǒ de bēi bāo zài nǎr"


def test_api_lesson():
    client = make_client(None)  # works without Azure
    body = client.get("/api/lesson?word=苹果").get_json()
    assert body["example"]["han"] == "这个苹果很甜。"
    assert [s["pinyin"] for s in body["syllables"]] == ["píng", "guǒ"]
    # A word typed by the learner: no example, but still pinyin and characters.
    own = client.get("/api/lesson?word=手表").get_json()
    assert own["example"] is None and own["measure"] is None
    assert own["characters"][0]["strokes"]  # 手 is also in 手机
    assert own["characters"][1]["strokes"] == []
    assert client.get("/api/lesson?word=cup").status_code == 400


def test_every_example_can_be_listened_to(book):
    client = make_client(FakeAssessor())
    for example in book.examples.values():
        response = client.get(f"/api/speak?word={example.sentence}")
        assert response.status_code == 200, example.sentence
    assert client.get(f"/api/speak?word={'好' * 25}").status_code == 400
