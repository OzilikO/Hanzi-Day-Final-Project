"""Tests for the recording session: the cards, the /session page and API,
and the evaluation split by section / boundary / speaker."""

import io
import json
import zipfile

import pytest
from test_pronunciation import FakeAssessor, make_client, post_audio, recording

from evaluate_recordings import evaluate
from pronunciation.attempts import load_attempts
from pronunciation.session import load_tasks, make_task, sapi_phonemes


def cards() -> dict:
    return {task.id: task for task in load_tasks()}


# --- the cards -----------------------------------------------------------------


def test_fifty_cards_with_unique_ids():
    tasks = load_tasks()
    assert len(tasks) == 50
    assert len({t.id for t in tasks}) == 50
    assert len({t.section for t in tasks}) == 5


def test_mistake_card():
    task = cards()["c-laoshi-34"]
    assert task.mistake
    assert task.pinyin == ["lǎo", "shī"]
    assert task.say == ["lǎo", "shì"]
    assert task.said == [3, 4]
    assert task.changed == [1]
    assert "tone 4" in task.note and "师" in task.note


def test_correct_card_with_tone_sandhi():
    task = cards()["d-nihao"]
    assert not task.mistake
    assert task.said == task.surface == [2, 3]
    assert "你 is spoken with tone 2" in task.note


def test_every_mistake_card_changes_a_tone():
    for task in load_tasks():
        if task.section == "Tone mistakes on purpose":
            assert task.changed, task.id
        if task.section in ("Two syllables", "Faster speech"):
            assert not task.changed, task.id
            assert task.boundary in ("gap", "no gap"), task.id


def test_bad_card_is_refused():
    with pytest.raises(ValueError):
        make_task({"id": "x", "section": "s", "word": "老师", "said": [3]})


def test_sapi_phonemes():
    assert sapi_phonemes("老师", [3, 4]) == "lao 3 shi 4"
    assert sapi_phonemes("杯子", [1, 5]) == "bei 1 zi 5"


# --- the API -------------------------------------------------------------------


def post_card(client, card, word, name, speaker="Teacher"):
    return post_audio(client, word, recording(name), task=card, speaker=speaker)


def test_session_lists_cards_and_recorded_ones(tmp_path):
    client = make_client(FakeAssessor("pingguo_guo_tone1"), tmp_path)
    body = client.get("/api/session?speaker=Teacher").get_json()
    assert len(body["tasks"]) == 50
    assert body["recorded"] == {}

    response = post_card(client, "c-pingguo-21", "苹果", "pingguo_guo_tone1")
    assert response.status_code == 200
    saved = response.get_json()["saved"]

    body = client.get("/api/session?speaker=Teacher").get_json()
    assert body["recorded"] == {"c-pingguo-21": saved}
    other = client.get("/api/session?speaker=Someone else").get_json()
    assert other["recorded"] == {}


def test_session_lists_saved_speakers(tmp_path):
    client = make_client(FakeAssessor("pingguo_correct"), tmp_path)
    assert client.get("/api/session").get_json()["speakers"] == []
    post_card(client, "b-pingguo", "苹果", "pingguo_correct", speaker="Ozan")
    post_card(client, "b-pingguo", "苹果", "pingguo_correct", speaker="Ozan")  # again
    post_card(client, "e-pingguo", "苹果", "pingguo_correct", speaker="Ozan")
    post_card(client, "b-pingguo", "苹果", "pingguo_correct", speaker="Teacher")
    post_audio(client, "苹果", recording("pingguo_correct"), save="1")  # demo page
    body = client.get("/api/session").get_json()  # no speaker chosen yet
    assert body["speakers"] == [
        {"name": "Ozan", "recorded": 2},
        {"name": "Teacher", "recorded": 1},
    ]
    assert body["recorded"] == {}


def test_card_sets_the_label_and_meta(tmp_path):
    client = make_client(FakeAssessor("pingguo_guo_tone1"), tmp_path)
    post_card(client, "c-pingguo-21", "苹果", "pingguo_guo_tone1", "  Li   Laoshi ")
    (attempt,) = load_attempts(tmp_path)
    assert attempt.said == [2, 1]
    meta = json.loads((attempt.folder / "meta.json").read_text(encoding="utf-8"))
    assert meta["speaker"] == "Li Laoshi"
    assert meta["task"] == "c-pingguo-21"
    assert meta["section"] == "Tone mistakes on purpose"
    assert meta["boundary"] == "gap"
    assert meta["speed"] == "normal"


def test_recording_again_keeps_only_the_last_take(tmp_path):
    client = make_client(FakeAssessor("pingguo_correct"), tmp_path)
    first = post_card(client, "b-pingguo", "苹果", "pingguo_correct").get_json()
    second = post_card(client, "b-pingguo", "苹果", "pingguo_correct").get_json()
    assert first["saved"] != second["saved"]
    (attempt,) = load_attempts(tmp_path)
    assert attempt.folder.name == second["saved"]
    assert len(load_attempts(tmp_path, include_discarded=True)) == 2
    # another speaker's take of the same card is kept
    post_card(client, "b-pingguo", "苹果", "pingguo_correct", speaker="Ozan")
    assert len(load_attempts(tmp_path)) == 2


@pytest.mark.parametrize(
    ("card", "word"),
    [("no-such-card", "苹果"), ("b-laoshi", "苹果")],  # unknown / other word
)
def test_bad_card_requests(tmp_path, card, word):
    assessor = FakeAssessor()
    client = make_client(assessor, tmp_path)
    response = post_card(client, card, word, "pingguo_correct")
    assert response.status_code == 400
    assert assessor.calls == []
    assert list(tmp_path.iterdir()) == []


def test_play_a_recording(tmp_path):
    client = make_client(FakeAssessor("pingguo_correct"), tmp_path)
    saved = post_card(client, "b-pingguo", "苹果", "pingguo_correct").get_json()[
        "saved"
    ]
    response = client.get(f"/api/recordings/{saved}")
    assert response.mimetype == "audio/wav"
    assert response.data == (tmp_path / saved / "audio.wav").read_bytes()
    for name in ("nothing", "..", "..%2F..%2F.env"):
        assert client.get(f"/api/recordings/{name}").status_code == 404


def test_download_the_recordings_of_one_speaker(tmp_path):
    client = make_client(FakeAssessor("pingguo_guo_tone1"), tmp_path)
    post_card(client, "c-pingguo-21", "苹果", "pingguo_guo_tone1", speaker="Ozan")
    post_card(client, "b-pingguo", "苹果", "pingguo_correct", speaker="Ozan")
    post_card(client, "e-pingguo", "苹果", "pingguo_correct", speaker="Teacher")
    response = client.get("/api/session/recordings.zip?speaker=Ozan")
    assert "HanziDay Ozan.zip" in response.headers["Content-Disposition"]
    names = zipfile.ZipFile(io.BytesIO(response.data)).namelist()
    assert [name[3:] for name in names] == [
        "苹果 píng guǒ.wav",
        "苹果 píng guō (mistake on purpose).wav",
    ]
    assert client.get("/api/session/recordings.zip?speaker=X").status_code == 404


def test_other_computers_get_no_recordings(tmp_path):
    client = make_client(FakeAssessor("pingguo_correct"), tmp_path)
    saved = post_card(client, "b-pingguo", "苹果", "pingguo_correct").get_json()[
        "saved"
    ]
    phone = {"REMOTE_ADDR": "192.168.1.50"}
    for path in (
        f"/api/recordings/{saved}",
        "/api/session/recordings.zip?speaker=Teacher",
    ):
        assert client.get(path, environ_base=phone).status_code == 403


def test_speak_with_tones(tmp_path):
    assessor = FakeAssessor()
    client = make_client(assessor, tmp_path)
    for _ in range(2):
        assert client.get("/api/speak?word=老师&tones=34").status_code == 200
        assert client.get("/api/speak?word=老师").status_code == 200
    assert assessor.calls == ["老师 [lao 3 shi 4]", "老师"]
    assert client.get("/api/speak?word=老师&tones=3").status_code == 400


def test_pages(tmp_path):
    client = make_client(None, tmp_path)
    page = client.get("/session")
    assert page.status_code == 200
    assert b"/api/session" in page.data
    script = client.get("/demo/recorder.js")
    assert script.status_code == 200
    assert script.mimetype == "text/javascript"
    assert b"HanziRecorder" in script.data
    assert client.get("/demo/session.html").status_code == 404
    assert client.get("/demo/..%2Fapp.py").status_code == 404


# --- evaluation ----------------------------------------------------------------


def test_evaluation_by_section_and_boundary(tmp_path):
    for card, word, name in [
        ("b-pingguo", "苹果", "pingguo_correct"),
        ("c-pingguo-21", "苹果", "pingguo_guo_tone1"),
        ("a-hao", "好", "hao_tone3"),
    ]:
        client = make_client(FakeAssessor(name), tmp_path)
        post_card(client, card, word, name)
    groups = {}
    counts = evaluate(tmp_path, details=False, groups=groups)
    assert counts["attempts"] == 3
    assert counts["syllables"] == 5
    sections = groups["section"]
    assert sections["Two syllables"]["correct"] == 2
    assert sections["Tone mistakes on purpose"]["mistakes"] == 1
    assert sections["Tone mistakes on purpose"]["mistakes_caught"] == 1
    assert sections["Single syllables"]["syllables"] == 1
    assert groups["boundary"]["gap"]["syllables"] == 4
    assert groups["boundary"]["-"]["syllables"] == 1  # one syllable: no boundary
    assert groups["speaker"]["Teacher"]["syllables"] == 5
