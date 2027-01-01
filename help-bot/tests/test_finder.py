"""The real model on real questions: it is small enough for CI."""

import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from finder import Finder, load_help
from model import MINILM
from serve import handler

QUESTIONS = json.loads(
    (Path(__file__).parent / "questions.json").read_text(encoding="utf-8")
)
# The pages that the app can open, see app/lib/ui/help_page.dart.
PAGES = {
    "today",
    "capture",
    "words",
    "progress",
    "review",
    "tutor",
    "profile",
    "servers",
}


@pytest.fixture(scope="session")
def finder() -> Finder:
    MINILM.download()
    return Finder.load()


def test_help_texts_are_complete():
    topics, unknown = load_help()
    ids = [topic.id for topic in topics]
    assert len(set(ids)) == len(ids) and unknown
    for topic in topics:
        assert topic.title and topic.answer and len(topic.questions) >= 4
        assert (topic.page is None) == (topic.button is None)
        assert topic.page is None or topic.page in PAGES
    for questions in QUESTIONS.values():
        assert set(questions) == {*ids, ""}


def test_test_questions_are_not_the_examples():
    topics, unknown = load_help()
    examples = {q.lower() for t in topics for q in [*t.questions, *unknown]}
    asked = [q for s in QUESTIONS.values() for qs in s.values() for q in qs]
    assert not [q for q in asked if q.lower() in examples]


@pytest.mark.parametrize("name", QUESTIONS)
def test_answers(finder, name, capsys):
    first = among = wrong = count = refused = unknown = 0
    for topic, questions in QUESTIONS[name].items():
        for question in questions:
            found = finder.find(question)
            best = found["answer"] and found["answer"]["id"]
            if not topic:
                unknown += 1
                refused += best is None
                continue
            count += 1
            offered = [t["id"] for t in found["others"]]
            first += best == topic
            among += topic in [best, *offered]
            wrong += best not in (None, topic)
    with capsys.disabled():
        print(
            f"\n{name}: {first}/{count} right, {among}/{count} right or offered, "
            f"{wrong} wrong, {refused}/{unknown} unknown ones refused"
        )
    assert first / count > 0.8 and among / count > 0.95
    assert wrong / count < 0.15 and refused / unknown > 0.85


def test_an_empty_question_is_refused(finder):
    with pytest.raises(ValueError):
        finder.find("  ")


def test_a_very_long_question_is_cut(finder):
    assert finder.find("How do I delete my account? " * 500)["answer"]


def test_the_letters_of_a_turkish_keyboard(finder):
    assert finder.find("how do ı log out") == finder.find("how do i log out")


def test_server_answers_like_cog(finder):
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler(finder))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/predictions"

    def ask(body) -> dict:
        with urllib.request.urlopen(url, json.dumps(body).encode()) as response:
            return json.load(response)

    output = ask({"input": {"question": "How do I log out?"}})["output"]
    assert output["answer"]["id"] == "logout" and output["answer"]["page"] == "profile"
    for bad in ({}, {"input": {"question": ""}}, {"input": {"question": 5}}, []):
        with pytest.raises(urllib.error.HTTPError) as error:
            ask(bad)
        assert error.value.code == 422
    server.shutdown()
