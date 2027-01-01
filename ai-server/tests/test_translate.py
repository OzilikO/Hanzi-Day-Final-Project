import io
import json

import pytest

from app import create_app
from recognition.vocabulary import Vocabulary
from tests.test_tutor import FakeRecognizer
from tutor import translate
from tutor.translate import NoTranslation, Translator
from tutor.tutor import Settings

SETTINGS = Settings("maker/model@host", "secret")


@pytest.fixture
def model(monkeypatch):
    """A language model with prepared answers; gives the requests it got."""

    class Model:
        def __init__(self):
            self.answers, self.requests = [], []

        def __call__(self, request, timeout):
            self.requests.append(json.loads(request.data))
            answer = self.answers.pop(0)
            if isinstance(answer, Exception):
                raise answer
            body = {"choices": [{"message": {"content": answer}}]}
            return io.BytesIO(json.dumps(body).encode())

    model = Model()
    monkeypatch.setattr(translate.urllib.request, "urlopen", model)
    return model


def test_known_words_need_no_model(model):
    translator = Translator(Vocabulary.load(), SETTINGS)
    for english in ("cup", " A  Cup ", "the cup"):
        assert translator.translate(english) == {
            "han": "杯子",
            "pinyin": "bēizi",
            "source": "word list",
        }
    assert model.requests == []


def test_other_words_are_asked_once(model):
    model.answers = ["笔袋。"]
    translator = Translator(Vocabulary.load(), SETTINGS)
    for _ in range(2):
        found = translator.translate("Pencil case")
        assert found == {"han": "笔袋", "pinyin": "bǐdài", "source": "maker/model"}
    [request] = model.requests
    assert request["model"] == "maker/model"
    assert request["provider"] == {"only": ["host"]}
    assert request["messages"][-1]["content"] == "pencil case"


def test_a_second_try(model):
    model.answers = ["?", "乌龟"]
    found = Translator(Vocabulary.load(), SETTINGS).translate("turtle")
    assert found["han"] == "乌龟"


@pytest.mark.parametrize(
    "answers",
    [["?", "?"], ["a turtle", None], ["一二三四五六七八九", ""], [OSError("x")]],
)
def test_no_usable_answer(model, answers):
    model.answers = list(answers)
    with pytest.raises(NoTranslation):
        Translator(Vocabulary.load(), SETTINGS).translate("turtle")
    assert model.answers == []


def test_api():
    api = create_app(
        {"fake": FakeRecognizer()}, assessor=None, tutor_settings=None
    ).test_client()
    assert api.get("/api/translate?text=Cup").get_json()["han"] == "杯子"
    assert api.get("/api/translate?text=").status_code == 400
    assert api.get("/api/translate?text=turtle").status_code == 404  # no model
