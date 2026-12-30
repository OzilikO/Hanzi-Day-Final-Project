"""The pronunciation check with the speech models, on made-up model answers.

The models themselves are too big for CI (6.5 GB), so FakeSpeech writes down
the probabilities a model could have given. The last test uses the real models
when they are on this computer.
"""

import importlib.util
import io

import numpy as np
import pytest

from app import create_app
from pronunciation import ensemble
from pronunciation.azure import AzureError
from pronunciation.coach import CONSONANT_TIPS, DRIFT_TIPS, TONE_TIPS, tone_advice
from pronunciation.ensemble import Heard, understood
from pronunciation.grader import NoSpeech
from pronunciation.phonetics import FINALS, INITIALS, TONES, sounds_for, split
from pronunciation.second_opinion import IPA_SYMBOLS
from pronunciation.speech_models import SPEECH_MODELS, Emission
from pronunciation.tones import ToneResult
from recognition.vocabulary import Vocabulary
from tests.test_pronunciation import NoRecognizer, assessment, recording

needs_torch = pytest.mark.skipif(
    importlib.util.find_spec("torchaudio") is None, reason="torchaudio not installed"
)
PHONETIC = [*INITIALS, "j", *(f"{final}{tone}" for final in FINALS for tone in TONES)]
IPA = sorted({symbol for symbols in IPA_SYMBOLS.values() for symbol in symbols})
SECONDS = 1.0


def emission(symbols: list[str], heard: list[str | dict]) -> Emission:
    """Every entry of `heard` gets the same share of the recording: a symbol,
    or {symbol: probability}. Between them the model hears nothing (blank)."""
    columns = {symbol: i + 1 for i, symbol in enumerate(symbols)}
    table = np.full((50, len(symbols) + 1), 1e-6)
    table[:, 0] = 1
    step = 50 // max(1, len(heard))
    for i, sound in enumerate(heard):
        row = i * step + step // 2
        table[row, 0] = 1e-6
        for symbol, p in (sound if isinstance(sound, dict) else {sound: 1}).items():
            table[row, columns[symbol]] = p
    table /= table.sum(axis=1, keepdims=True)
    return Emission(np.log(table), columns, 0)


def heard(phonetic: list, ipa: list = (), text: str = "") -> Heard:
    return Heard(
        emission(PHONETIC, phonetic),
        emission(IPA, list(ipa)),
        emission(list(dict.fromkeys(text)) or ["?"], list(text)),
    )


def azure(word: str, *accuracy: float, error: str = "None") -> dict:
    length = int(SECONDS * 10_000_000 / len(word))
    parts = [
        {"Offset": i * length, "Duration": length, "AccuracyScore": a}
        for i, a in enumerate(accuracy)
    ]
    words = [{"Word": word, "ErrorType": error, "Syllables": parts}]
    return {"RecognitionStatus": "Success", "NBest": [{"Words": words}]}


def grade(word: str, answers: Heard, assessment: dict | None) -> dict:
    return ensemble.grade(word, np.zeros(int(16000 * SECONDS)), answers, assessment)


# --- symbols and rules ----------------------------------------------------------


def test_words_as_sounds():
    assert [(s.initial, s.final) for s in sounds_for("杯子")] == [
        ("ㄅ", "ㄟ"),
        ("ㄗ", "ㄭ-"),
    ]
    assert split("ㄕˋ").final == "ㄭ+"
    assert split("ㄩㄝˋ").initial == "j"
    assert split("ㄦˋ").initial is None


def test_every_word_of_the_app_can_be_graded():
    for word in Vocabulary.load().words.values():
        han = word.han
        for sounds in sounds_for(han):
            assert sounds.final in FINALS, han
            assert sounds.initial in (*INITIALS, "j", None), han


def test_every_pair_of_tones_has_a_tip():
    pairs = {(a, b) for a in TONES for b in TONES if a != b}
    assert set(TONE_TIPS) == pairs
    assert {pair for pair in pairs if 5 not in pair} == set(DRIFT_TIPS)
    assert set(IPA_SYMBOLS) == set(INITIALS)
    assert {letter for pair in CONSONANT_TIPS for letter in pair} <= set(
        INITIALS.values()
    )


@pytest.mark.parametrize(
    ("right", "starts"),
    [(0.95, None), (0.80, "Tone 3 is right."), (0.30, "It sounded like tone 2.")],
)
def test_three_tiers_of_tone_advice(right, starts):
    tip = tone_advice(3, {1: 0, 2: 1 - right, 3: right, 4: 0, 5: 0})
    assert tip is None if starts is None else tip.startswith(starts)


@pytest.mark.parametrize(
    ("text", "match"), [("老师", "word"), ("老失", "sounds"), ("朗斯", "other")]
)
def test_understood(text, match):
    assert understood("老师", text) == {"text": text, "match": match}


# --- grading --------------------------------------------------------------------


@needs_torch
def test_right_word():
    result = grade(
        "苹果",
        heard(["ㄆ", "ㄧㄥ2", "ㄍ", "ㄨㄛ3"], text="苹果"),
        azure("苹果", 96, 90),
    )
    assert result["method"] == ensemble.METHOD
    assert result["status"] == "good"
    assert result["understood"]["match"] == "word"
    for syllable in result["syllables"]:
        assert syllable["tone_score"] >= 99
        assert syllable["feedback"] == "good"
        assert syllable["issue"] is None


@needs_torch
def test_wrong_tone_fails_with_the_right_tip():
    result = grade(
        "苹果", heard(["ㄆ", "ㄧㄥ2", "ㄍ", "ㄨㄛ1"]), azure("苹果", 100, 100)
    )
    ping, guo = result["syllables"]
    assert ping["status"] == "good"
    assert (guo["closest_tone"], guo["status"], guo["tier"]) == (1, "fail", "other")
    assert guo["score"] == 40  # 0.4 * sounds
    assert TONE_TIPS[3, 1] in guo["feedback"]


@needs_torch
def test_unclear_tone_is_right_but_gets_a_tip():
    sounds = ["ㄏ", {"ㄠ3": 0.7, "ㄠ2": 0.3}]
    (hao,) = grade("好", heard(sounds), azure("好", 100))["syllables"]
    assert (hao["score"], hao["status"], hao["tier"]) == (82, "warn", "close")
    assert hao["issue"] is None
    assert DRIFT_TIPS[3, 2] in hao["feedback"]


@needs_torch
def test_wrong_consonant_needs_three_opinions():
    phonetic = ["ㄆ", "ㄟ1", "ㄗ", "ㄭ-5"]  # pēi zi for bēi zi

    def bei(ipa, accuracy):
        answers = heard(phonetic, ipa)
        return grade("杯子", answers, azure("杯子", accuracy, 100))["syllables"][0]

    said_p = ["ph", {}, "ts", {}]
    said_b = ["p", {}, "ts", {}]
    wrong = bei(said_p, 62)
    assert wrong["sound_tip"].startswith("b sounded like p.")
    assert wrong["feedback"] == wrong["sound_tip"]
    assert wrong["status"] == "warn"
    assert bei(said_b, 62)["sound_tip"] is None  # the IPA model heard a b
    sure = bei(said_p, 100)  # Azure had no doubt
    assert (sure["sound_tip"], sure["score"]) == (None, 100)


@needs_torch
def test_u_and_umlaut():
    def lü(final):
        return grade("绿", heard(["ㄌ", final]), azure("绿", 80))["syllables"][0]

    assert lü("ㄩ4")["sound_tip"] is None
    assert lü("ㄧ4")["sound_tip"] is None  # how the model writes a native ü
    assert "round your lips" in lü("ㄨ4")["sound_tip"]


@needs_torch
def test_light_tone_is_right_or_almost():
    def zi(final):
        answers = heard(["ㄅ", "ㄟ1", "ㄗ", final])
        return grade("杯子", answers, azure("杯子", 100, 100))["syllables"][1]

    assert zi({"ㄭ-5": 0.5, "ㄭ-3": 0.4})["score"] == 100  # unsure, but right
    wrong = zi("ㄭ-4")
    assert (wrong["score"], wrong["status"]) == (70, "warn")
    assert "short and light" in wrong["feedback"]


@needs_torch
@pytest.mark.parametrize(("closest", "status"), [(3, "warn"), (2, "fail")])
def test_pitch_decides_between_tone_2_and_3(monkeypatch, closest, status):
    opinion = ToneResult(3, closest, {}, 80, None, [0.1], [0.2])
    monkeypatch.setattr(ensemble, "judge_tone", lambda *args, **options: opinion)
    (ma,) = grade("马", heard(["ㄇ", "ㄚ2"]), azure("马", 100))["syllables"]
    assert ma["closest_tone"] == 2
    assert ma["status"] == status
    assert "Go down low first" in ma["feedback"]


@needs_torch
def test_skipped_character():
    answer = azure("苹果", 0, 0, error="Omission")
    silent = grade("苹果", heard(["ㄆ", "ㄧㄥ2"]), answer)["syllables"]
    assert "missing" in silent[1]["feedback"]
    # Azure sometimes skips a character that the models heard well.
    said = grade("苹果", heard(["ㄆ", "ㄧㄥ2", "ㄍ", "ㄨㄛ3"]), answer)
    assert said["status"] == "good"


@needs_torch
def test_another_word_with_the_same_tone_fails():
    (mao,) = grade("猫", heard(["ㄉ", "ㄠ1"]), azure("猫", 30))["syllables"]  # 刀
    assert mao["tone_score"] >= 99
    assert mao["status"] == "fail"
    assert "did not sound like māo" in mao["feedback"]


@needs_torch
def test_silence_is_no_score():
    answer = azure("苹果", 0, 0, error="Omission")
    with pytest.raises(NoSpeech, match="closer to the microphone"):
        grade("苹果", heard([]), answer)
    with pytest.raises(NoSpeech, match="sounded like 风筝"):
        grade("苹果", heard([], text="风筝"), answer)


@needs_torch
def test_without_azure():
    result = grade("好", heard(["ㄏ", "ㄠ3"], text="好"), None)
    assert (result["status"], result["azure"], result["heard"]) == ("good", None, "好")
    with pytest.raises(NoSpeech):
        grade("好", heard([]), None)


@needs_torch
def test_recording_too_short_for_the_word():
    full = emission(PHONETIC, ["ㄅ"])
    short = Emission(full.log_probs[:2], full.symbols, full.blank)
    answers = Heard(short, short, short)
    with pytest.raises(NoSpeech, match="too short"):
        grade("杯子", answers, azure("杯子", 90, 90))


# --- API ------------------------------------------------------------------------


class FakeListener:
    def listen(self, samples):
        return heard(["ㄆ", "ㄧㄥ2", "ㄍ", "ㄨㄛ1"], text="苹锅")


class FakeAzure:
    def __init__(self, fail=None):
        self.fail = fail

    def assess(self, wav, reference_text):
        if self.fail:
            raise self.fail
        return assessment("pingguo_guo_tone1")


@needs_torch
@pytest.mark.parametrize(
    "assessor", [FakeAzure(), FakeAzure(AzureError("Azure answered HTTP 401.")), None]
)
def test_api_uses_the_models_with_and_without_azure(assessor, tmp_path):
    client = create_app(
        {"fake": NoRecognizer("fake", "unused")},
        Vocabulary.load(),
        "fake",
        assessor=assessor,
        tutor_settings=None,
        listener=FakeListener(),
        recordings_dir=tmp_path,
    ).test_client()
    assert client.get("/").get_json()["pronunciation_method"] == ensemble.METHOD
    audio = (io.BytesIO(recording("pingguo_guo_tone1")), "recording.wav")
    response = client.post(
        "/api/pronunciation", data={"word": "苹果", "audio": audio, "save": "1"}
    )
    assert response.status_code == 200
    body = response.get_json()
    assert [s["status"] for s in body["syllables"]] == ["good", "fail"]
    assert body["understood"] == {"text": "苹锅", "match": "sounds"}
    assert (tmp_path / body["saved"] / "assessment.json").exists()


class FullCard:
    def listen(self, samples):
        raise RuntimeError("CUDA out of memory")


@pytest.mark.parametrize(("assessor", "status"), [(FakeAzure(), 200), (None, 503)])
def test_api_when_the_models_fail(assessor, status):
    """With Azure's answer the pitch rules take over."""
    client = create_app(
        {"fake": NoRecognizer("fake", "unused")},
        assessor=assessor,
        tutor_settings=None,
        listener=FullCard(),
    ).test_client()
    audio = (io.BytesIO(recording("pingguo_guo_tone1")), "recording.wav")
    response = client.post("/api/pronunciation", data={"word": "苹果", "audio": audio})
    assert response.status_code == status
    if status == 200:
        assert response.get_json()["method"] == "pitch rules"


@pytest.mark.skipif(
    not all(info.downloaded for info in SPEECH_MODELS),
    reason="speech models not downloaded",
)
@needs_torch
def test_real_models_hear_a_wrong_tone():
    from pronunciation.audio import load_audio

    listener = ensemble.Listener.load()
    for name, tone in (("pingguo_correct", 3), ("pingguo_guo_tone1", 1)):
        samples = load_audio(recording(name))
        answers = listener.listen(samples)
        for azure_answer in (assessment(name), None):
            result = ensemble.grade("苹果", samples, answers, azure_answer)
            ping, guo = result["syllables"]
            assert (ping["closest_tone"], guo["closest_tone"]) == (2, tone)
            assert ping["f0_norm"], "the pitch curve can be drawn"
            assert guo["f0_norm"], "the pitch curve can be drawn"
