"""Pronunciation check: audio loading, the Azure client, grading and the API.

Azure is never called: a fake assessor returns answers that the real service
gave for the recordings in tests/data/speech (made with Azure's Mandarin voice,
some with a deliberately wrong tone), so the tests run in CI without a key.
"""

import base64
import io
import json
import wave
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("parselmouth")

from app import create_app
from evaluate_recordings import evaluate
from pronunciation import azure
from pronunciation.attempts import load_attempts, parse_said
from pronunciation.audio import BadAudio, load_audio, to_wav
from pronunciation.azure import AzureAssessor, AzureError
from pronunciation.grader import (
    NoSpeech,
    azure_syllables,
    grade,
    match,
    status_for,
)
from pronunciation.syllables import syllables_for
from recognition.base import Recognizer
from recognition.vocabulary import Vocabulary

SPEECH = Path(__file__).parent / "data" / "speech"


def recording(name: str) -> bytes:
    return (SPEECH / f"{name}.wav").read_bytes()


def assessment(name: str) -> dict:
    return json.loads((SPEECH / f"{name}.assessment.json").read_text("utf-8"))


def graded(name: str, word: str) -> dict:
    return grade(word, load_audio(recording(name)), assessment(name))


def by_pinyin(result: dict) -> dict:
    return {s["pinyin"]: s for s in result["syllables"]}


# --- audio -----------------------------------------------------------------


def test_load_audio_gives_16khz_mono():
    samples = load_audio(recording("hao_tone3"))
    assert samples.ndim == 1
    assert 1.5 < len(samples) / 16000 < 2.0  # the file is 1.8 s long
    assert np.abs(samples).max() <= 1.0


def test_load_audio_converts_stereo_44khz():
    t = np.arange(44100) / 44100
    tone = (0.3 * np.sin(2 * np.pi * 200 * t) * 32767).astype("<i2")
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as file:
        file.setnchannels(2)
        file.setsampwidth(2)
        file.setframerate(44100)
        file.writeframes(np.repeat(tone, 2).tobytes())
    samples = load_audio(buffer.getvalue())
    assert len(samples) == pytest.approx(16000, abs=2)


def test_to_wav_round_trip():
    samples = load_audio(recording("hao_tone3"))
    again = load_audio(to_wav(samples))
    assert np.allclose(again, samples, atol=1e-3)


@pytest.mark.parametrize(
    "data", [b"", b"this is not audio at all", to_wav(np.zeros(800))]
)
def test_bad_audio(data):
    with pytest.raises(BadAudio):
        load_audio(data)


# --- Azure client (the network call is replaced) -------------------------


def test_from_env_reads_the_env_file(tmp_path, monkeypatch):
    monkeypatch.delenv("SPEECH_KEY", raising=False)
    monkeypatch.delenv("SPEECH_REGION", raising=False)
    env = tmp_path / ".env"
    env.write_text("SPEECH_KEY=abc123\nSPEECH_REGION=germanywestcentral\n")
    assessor = AzureAssessor.from_env(env)
    assert assessor == AzureAssessor("abc123", "germanywestcentral")


def test_from_env_without_a_key(tmp_path, monkeypatch):
    monkeypatch.delenv("SPEECH_KEY", raising=False)
    env = tmp_path / ".env"
    env.write_text("SPEECH_KEY=\n")
    assert AzureAssessor.from_env(env) is None


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


def test_assess_sends_the_reference_text(monkeypatch):
    sent = {}

    def fake_urlopen(request, timeout):
        sent["url"], sent["headers"], sent["data"] = (
            request.full_url,
            dict(request.header_items()),
            request.data,
        )
        return FakeResponse(json.dumps(assessment("hao_tone3")).encode())

    monkeypatch.setattr(azure.urllib.request, "urlopen", fake_urlopen)
    answer = AzureAssessor("key", "germanywestcentral").assess(b"RIFF", "好")
    assert answer["RecognitionStatus"] == "Success"
    assert sent["url"].startswith("https://germanywestcentral.stt.speech")
    assert "language=zh-CN" in sent["url"]
    assert sent["headers"]["Ocp-apim-subscription-key"] == "key"
    config = json.loads(base64.b64decode(sent["headers"]["Pronunciation-assessment"]))
    assert config["ReferenceText"] == "好"
    assert config["Granularity"] == "Phoneme"
    assert sent["data"] == b"RIFF"


def test_azure_errors_are_wrapped(monkeypatch):
    def offline(request, timeout):
        raise azure.urllib.error.URLError("no network")

    monkeypatch.setattr(azure.urllib.request, "urlopen", offline)
    with pytest.raises(AzureError):
        AzureAssessor("key", "germanywestcentral").assess(b"RIFF", "好")


# --- grading -----------------------------------------------------------------


def test_status_tiers():
    assert [status_for(s) for s in (100, 85, 84, 55, 54, 0)] == [
        "good",
        "good",
        "warn",
        "warn",
        "fail",
        "fail",
    ]


def test_correct_word_is_good():
    result = graded("pingguo_correct", "苹果")
    assert result["word"] == "苹果"
    assert result["status"] == "good"
    ping, guo = result["syllables"]
    assert (ping["pinyin"], ping["target_tone"], ping["status"]) == ("píng", 2, "good")
    assert guo["closest_tone"] == 3
    assert guo["status"] != "fail"
    assert len(ping["f0_norm"]) == len(ping["target_norm"]) == 20


def test_wrong_tone_is_caught_although_azure_scores_it_high():
    """The main reason for the tone check: Azure gave this 98.8 / 100."""
    result = graded("pingguo_guo_tone1", "苹果")
    assert result["azure"]["pronunciation"] > 95
    guo = by_pinyin(result)["guǒ"]
    assert guo["segment_score"] > 90  # the sounds were right...
    assert guo["closest_tone"] == 1  # ...but the tone was level
    assert guo["status"] == "fail"
    assert "too flat" in guo["feedback"]
    assert result["overall_score"] < 70


def test_ni_hao_with_joined_syllables():
    """Azure joined 你好 into one "syllable"; its phonemes are still separate."""
    answer = assessment("nihao_correct")
    syllables = answer["NBest"][0]["Words"][0]["Syllables"]
    assert [s["Grapheme"] for s in syllables] == ["你好"]
    result = graded("nihao_correct", "你好")
    ni, hao = result["syllables"]
    assert (ni["target_tone"], ni["surface_tone"], ni["closest_tone"]) == (3, 2, 2)
    assert hao["closest_tone"] == 3
    assert result["status"] == "good"


def test_neutral_tone_recording():
    result = graded("beizi_correct", "杯子")
    bei, zi = result["syllables"]
    assert (bei["closest_tone"], bei["status"]) == (1, "good")
    assert (zi["surface_tone"], zi["tone_score"]) == (5, None)


def test_word_time_is_shared_when_azure_gives_no_syllables():
    answer = _azure_answer("苹果")
    word = answer["NBest"][0]["Words"][0]
    del word["Syllables"]
    word.update(Offset=1_000_000, Duration=4_000_000, AccuracyScore=80.0)
    found = azure_syllables(answer)
    assert [(f["han"], f["offset"], f["duration"]) for f in found] == [
        ("苹", 1_000_000, 2_000_000),
        ("果", 3_000_000, 2_000_000),
    ]


def test_tone_4_instead_of_tone_3():
    result = graded("hao_tone4", "好")
    assert result["azure"]["pronunciation"] > 90
    (hao,) = result["syllables"]
    assert hao["closest_tone"] == 4
    assert hao["status"] == "fail"
    assert "tone 4" in hao["feedback"]


def test_sandhi_is_reported():
    syllables = syllables_for("你好")
    found = [
        {"han": h, "offset": 0, "duration": 1, "accuracy": 90.0, "missing": False}
        for h in "你好"
    ]
    assert match(syllables, found) == found
    result = grade("你好", np.zeros(16000), _azure_answer("你好"))
    ni = result["syllables"][0]
    assert (ni["target_tone"], ni["surface_tone"]) == (3, 2)
    assert "3rd tone" in ni["sandhi"]


def _azure_answer(word: str, error: str = "None", status="Success") -> dict:
    syllables = [
        {"Grapheme": c, "Offset": i * 3_000_000, "Duration": 3_000_000}
        | {"AccuracyScore": 90.0}
        for i, c in enumerate(word)
    ]
    return {
        "RecognitionStatus": status,
        "NBest": [
            {
                "Lexical": word,
                "PronScore": 90.0,
                "Words": [{"Word": word, "ErrorType": error, "Syllables": syllables}],
            }
        ],
    }


def test_silence_gives_tone_feedback_not_a_crash():
    result = grade("好", np.zeros(16000), _azure_answer("好"))
    (hao,) = result["syllables"]
    assert hao["tone_score"] is None
    assert "louder" in hao["feedback"]


def test_omitted_and_inserted_words():
    answer = _azure_answer("苹果")
    answer["NBest"][0]["Words"] = [
        {"Word": "大", "ErrorType": "Insertion", "Syllables": []},
        {"Word": "苹果", "ErrorType": "Omission"},
    ]
    found = azure_syllables(answer)
    assert [f["han"] for f in found] == ["苹", "果"]
    assert all(f["missing"] for f in found)
    result = grade("苹果", np.zeros(16000), answer)
    assert [s["status"] for s in result["syllables"]] == ["fail", "fail"]
    assert "missing" in result["syllables"][0]["feedback"]


def test_neutral_tone_is_not_tone_graded():
    result = grade("杯子", np.zeros(16000), _azure_answer("杯子"))
    zi = result["syllables"][1]
    assert zi["surface_tone"] == 5
    assert zi["tone_score"] is None
    assert zi["score"] == 90  # only Azure's segment score counts


def test_no_speech():
    with pytest.raises(NoSpeech):
        azure_syllables({"RecognitionStatus": "NoMatch"})


# --- API -----------------------------------------------------------------------


class FakeAssessor:
    """Answers like Azure, from the saved responses."""

    def __init__(self, name="pingguo_guo_tone1", fail=None):
        self.name, self.fail, self.calls = name, fail, []

    def assess(self, wav, reference_text):
        self.calls.append(reference_text)
        if self.fail:
            raise self.fail
        return assessment(self.name)

    def speak(self, text, phonemes=None):
        self.calls.append(f"{text} [{phonemes}]" if phonemes else text)
        return recording("pingguo_correct")


class NoRecognizer(Recognizer):
    def detect(self, image):
        return []


def make_client(assessor, recordings_dir=None):
    recognizers = {"fake": NoRecognizer("fake", "unused")}
    extra = {"recordings_dir": recordings_dir} if recordings_dir else {}
    app = create_app(recognizers, Vocabulary.load(), "fake", assessor=assessor, **extra)
    return app.test_client()


def post_audio(client, word="苹果", data=None, **fields):
    form = {"word": word, **fields} if word is not None else {}
    if data is not None:
        form["audio"] = (io.BytesIO(data), "recording.wav")
    return client.post(
        "/api/pronunciation", data=form, content_type="multipart/form-data"
    )


def test_api_pronunciation():
    assessor = FakeAssessor()
    response = post_audio(make_client(assessor), data=recording("pingguo_guo_tone1"))
    assert response.status_code == 200
    body = response.get_json()
    assert assessor.calls == ["苹果"]
    assert body["word"] == "苹果"
    assert [s["pinyin"] for s in body["syllables"]] == ["píng", "guǒ"]
    for key in ("status", "score", "feedback", "closest_tone", "f0_norm"):
        assert key in body["syllables"][1]
    assert body["syllables"][1]["closest_tone"] == 1
    assert set(body["milliseconds"]) == {"azure", "tones"}


@pytest.mark.parametrize(
    ("word", "data", "status"),
    [
        (None, b"x", 400),  # no word
        ("apple", b"x", 400),  # no Chinese characters
        ("一二三四五六七八九", b"x", 400),  # too long
        ("苹果", None, 400),  # no audio
        ("苹果", b"not audio", 400),
    ],
)
def test_api_pronunciation_bad_requests(word, data, status):
    response = post_audio(make_client(FakeAssessor()), word, data)
    assert response.status_code == status
    assert response.get_json()["error"]


def test_api_pronunciation_without_azure_key():
    response = post_audio(make_client(None), data=recording("hao_tone3"))
    assert response.status_code == 503
    assert "SPEECH_KEY" in response.get_json()["error"]
    assert make_client(None).get("/").get_json()["pronunciation"] is False


def test_api_pronunciation_azure_down():
    client = make_client(FakeAssessor(fail=AzureError("Could not reach Azure.")))
    response = post_audio(client, data=recording("hao_tone3"))
    assert response.status_code == 502


def test_api_pronunciation_no_speech():
    class Silent(FakeAssessor):
        def assess(self, wav, reference_text):
            return {"RecognitionStatus": "NoMatch"}

    response = post_audio(make_client(Silent()), data=recording("hao_tone3"))
    assert response.status_code == 422


def test_api_speak_is_cached():
    assessor = FakeAssessor()
    client = make_client(assessor)
    for _ in range(2):
        response = client.get("/api/speak?word=苹果")
        assert response.status_code == 200
        assert response.mimetype == "audio/wav"
        assert response.data[:4] == b"RIFF"
    assert assessor.calls == ["苹果"]


def test_demo_page():
    response = make_client(None).get("/demo")
    assert response.status_code == 200
    assert b"/api/pronunciation" in response.data


# --- saved attempts ------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "tones"),
    [("3 4", [3, 4]), ("3,4", [3, 4]), ("34", [3, 4]), ("", None), (None, None)],
)
def test_parse_said(text, tones):
    assert parse_said(text, 2) == tones


@pytest.mark.parametrize("text", ["3", "3 4 1", "3 6", "three four"])
def test_parse_said_rejects(text):
    with pytest.raises(ValueError):
        parse_said(text, 2)


def test_api_saves_an_attempt(tmp_path):
    client = make_client(FakeAssessor("pingguo_guo_tone1"), tmp_path)
    response = post_audio(
        client,
        data=recording("pingguo_guo_tone1"),
        save="1",
        said="2 1",
        note="guǒ level on purpose",
    )
    assert response.status_code == 200
    name = response.get_json()["saved"]
    assert name.endswith("_苹果")
    assert {f.name for f in (tmp_path / name).iterdir()} == {
        "audio.wav",
        "assessment.json",
        "result.json",
        "meta.json",
    }
    (attempt,) = load_attempts(tmp_path)
    assert (attempt.word, attempt.said, attempt.note) == (
        "苹果",
        [2, 1],
        "guǒ level on purpose",
    )
    assert attempt.assessment == assessment("pingguo_guo_tone1")
    saved = load_audio(attempt.wav)
    assert len(saved) == len(load_audio(recording("pingguo_guo_tone1")))


def test_saved_attempt_without_label_means_said_correctly(tmp_path):
    client = make_client(FakeAssessor("nihao_correct"), tmp_path)
    post_audio(client, "你好", recording("nihao_correct"), save="1")
    (attempt,) = load_attempts(tmp_path)
    assert attempt.said == [2, 3]  # the spoken tones, after tone sandhi


def test_nothing_is_saved_without_save(tmp_path):
    client = make_client(FakeAssessor(), tmp_path)
    response = post_audio(client, data=recording("pingguo_guo_tone1"))
    assert "saved" not in response.get_json()
    assert list(tmp_path.iterdir()) == []


def test_wrong_label_is_refused_before_azure(tmp_path):
    assessor = FakeAssessor()
    client = make_client(assessor, tmp_path)
    response = post_audio(client, data=recording("hao_tone3"), save="1", said="3")
    assert response.status_code == 400
    assert assessor.calls == []


def test_api_word():
    body = make_client(None).get("/api/word?word=你好").get_json()
    assert [(s["pinyin"], s["tone"], s["surface_tone"]) for s in body["syllables"]] == [
        ("nǐ", 3, 2),
        ("hǎo", 3, 3),
    ]
    assert make_client(None).get("/api/word?word=abc").status_code == 400


def test_evaluate_saved_attempts(tmp_path, capsys):
    for name, word, said in [
        ("pingguo_correct", "苹果", ""),
        ("pingguo_guo_tone1", "苹果", "2 1"),
        ("hao_tone4", "好", "4"),
    ]:
        client = make_client(FakeAssessor(name), tmp_path)
        post_audio(client, word, recording(name), save="1", said=said)
    counts = evaluate(tmp_path, details=True)
    assert counts["attempts"] == 3
    assert counts["syllables"] == 5
    assert counts["mistakes"] == 2  # guǒ said with tone 1, hǎo with tone 4
    assert counts["mistakes_caught"] == 2
    assert "said 4, closest 4" in capsys.readouterr().out
