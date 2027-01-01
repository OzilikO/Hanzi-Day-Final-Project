import json

import numpy as np
import pytest

from pronunciation import lips
from pronunciation.grader import grade
from pronunciation.lips import BadLips, LipTrack, add_lips, shapes_for
from pronunciation.phonetics import sounds_for
from tests.test_pronunciation import (
    FakeAssessor,
    assessment,
    load_audio,
    make_client,
    post_audio,
    recording,
)

TIMES = [
    {"start": 0.5, "vowel": 0.6, "end": 0.8},
    {"start": 1.0, "vowel": 1.1, "end": 1.3},
]


def track(**changes) -> LipTrack:
    """Two seconds of a resting mouth, a little open. changes: round=(from, to)
    or closed=(from, to), in seconds."""
    time = np.arange(0, 2, 0.033)
    pucker, width, gap = (
        np.zeros_like(time),
        np.ones_like(time),
        np.full(len(time), 0.1),
    )
    for shape, (start, end) in changes.items():
        inside = (time >= start) & (time <= end)
        if shape == "round":
            pucker[inside], width[inside] = 0.4, 0.9
        else:
            gap[inside] = 0.01
    return LipTrack(time, pucker, width, gap)


def checked(word: str, lips_: LipTrack, times=TIMES) -> list[list[dict]]:
    result = {"word": word, "syllables": [{"time": t} for t in times[: len(word)]]}
    add_lips(result, lips_)
    return [syllable["lips"] for syllable in result["syllables"]]


@pytest.mark.parametrize(
    ("word", "shapes"),
    [
        ("书", ["round"]),
        ("鱼", ["round"]),
        ("果", ["round"]),
        ("狗", ["round"]),
        ("六", ["round"]),
        ("木", ["closed", "round"]),
        ("杯", ["closed"]),
        ("猫", ["closed"]),
        ("飞", []),
        ("茶", []),
        ("五", ["round"]),
        ("二", []),
    ],
)
def test_which_shapes_a_syllable_needs(word, shapes):
    assert shapes_for(sounds_for(word)[0]) == shapes


def test_right_lips():
    bei, zi = checked("杯子", track(closed=(0.4, 0.55)))
    assert [(s["shape"], s["ok"]) for s in bei] == [("closed", True)]
    assert 0.4 <= bei[0]["at"] <= 0.55
    assert zi == []


def test_wrong_lips_get_a_tip():
    [[fish]] = checked("鱼", track())
    assert fish["ok"] is False
    assert "whistle" in fish["tip"]
    [[book]] = checked("书", track())
    assert book["tip"] == "Push your lips forward into a small circle for u."
    [[cup, *_]] = checked("杯", track())
    assert "before b" in cup["tip"]


def test_round_lips_of_the_next_syllable_do_not_count():
    # 读书: round only for 书
    first, second = checked("读书", track(round=(1.05, 1.3)))
    assert [first[0]["ok"], second[0]["ok"]] == [False, True]


def test_a_narrow_mouth_is_round_enough():
    # Not every speaker pushes the lips forward in a way that the model sees.
    time = np.arange(0, 2, 0.033)
    narrow = LipTrack(time, 0 * time, 0 * time + 0.94, 0 * time + 0.1)
    assert checked("书", narrow)[0][0]["ok"] is True


def test_lips_outside_the_picture():
    seen = track()
    [[book]] = checked("书", seen.between(0, 0.3))
    assert book["ok"] is None and book["at"] is None
    assert book["tip"] == lips.NOT_SEEN


def test_a_syllable_that_was_not_heard():
    assert checked("书包", track(), [None, TIMES[1]])[0] == []


@pytest.mark.parametrize(
    "text",
    [
        "x",
        "[]",
        "{}",
        '{"resting_width": 0, "pictures": []}',
        '{"resting_width": 1, "pictures": [[1, 2, 3]]}',
        '{"resting_width": 1, "pictures": [[1, 2, 3, NaN]]}',
        '{"resting_width": 1, "pictures": 5}',
    ],
)
def test_bad_lips(text):
    with pytest.raises(BadLips):
        LipTrack.from_json(text)


def test_every_graded_syllable_has_a_time():
    samples = load_audio(recording("pingguo_guo_tone1"))
    result = grade("苹果", samples, assessment("pingguo_guo_tone1"))
    for time in (s["time"] for s in result["syllables"]):
        assert 0 <= time["start"] <= time["vowel"] <= time["end"]


def test_api_with_lips():
    client = make_client(FakeAssessor())
    pictures = [[t / 30, 0.4, 0.5, 0.0] for t in range(90)]
    good = json.dumps({"resting_width": 0.58, "pictures": pictures})
    audio = recording("pingguo_guo_tone1")
    body = post_audio(client, data=audio, lips=good).get_json()
    ping, guo = (s["lips"] for s in body["syllables"])
    assert [(s["shape"], s["ok"]) for s in ping + guo] == [
        ("closed", True),
        ("round", True),
    ]
    without = post_audio(client, data=audio).get_json()
    assert "lips" not in without["syllables"][0]
    assert without["overall_score"] == body["overall_score"]
    assert post_audio(client, data=audio, lips="x").status_code == 400
