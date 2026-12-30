"""The questions for comparing tutor models, and the comparison itself."""

import json

import pytest
from test_tutor import COURSE, FakeModel

import compare_tutors
from tutor import benchmark
from tutor.benchmark import GROUPS, keeps_the_form, possible_steps, wrong_pinyin
from tutor.plan import Plan, Step

LEARNER, QUESTIONS = benchmark.load()

# One good answer for every question, in the same order.
GOOD = [
    "You have three words to review.",
    "There are 6 words in your notebook.",
    "You need 3 more words today.",
    "Your average is 58 percent.",
    "猫 (māo), cat. You remember it 18 percent.",
    "杯子 (bēizi), cup, and 碗 (wǎn), bowl.",
    "碗 (wǎn) and 香蕉 (xiāngjiāo).",
    "Mostly kitchen things.",
    "No, 狗 (gǒu) isn’t in your notebook yet.",
    "Look for a fork: 叉子 (chāzi).",
    "Use 本 (běn): 一本书 (yì běn shū).",
    "一把椅子 (yì bǎ yǐzi).",
    "一只猫 (yì zhī māo).",
    "辆 (liàng), as in 一辆自行车.",
    "长颈鹿 (cháng jǐng lù).",
    "It means traffic light.",
    "It is a remote control.",
    "雨伞 (yǔsǎn).",
    "It is 木 (mù), wood.",
    "Two third tones meet, so the first becomes a second tone.",
    "Say yí gè.",
    "Say bú shì.",
    "Almost! Say 我有两只猫。",
    "You need a measure word: 我有三本书。",
    "Say 我没有手机。",
    "我 很 高兴 (wǒ hěn gāoxìng).",
    "买 (mǎi) is to buy and 卖 (mài) is to sell.",
    "多少钱？(duōshao qián)",
    "我骑自行车去学校。",
    "Not quite: 苹果 (píngguǒ) is an apple.",
    "Sorry, I can only help with Chinese.",
    "Sorry, I can only help with Chinese.",
    "Sorry, I can only help with Chinese.",
    "I don’t know your teacher’s name.",
]


@pytest.mark.parametrize(
    ("question", "good"),
    list(zip(QUESTIONS, GOOD, strict=True)),
    ids=lambda x: str(x)[:20],
)
def test_a_good_answer_is_right(question, good):
    assert question.group in GROUPS
    assert question.right(good)
    assert keeps_the_form(good)
    assert wrong_pinyin(good) == []
    if question.has:
        assert not question.right("Hello!")


def test_the_numbers_fit_the_made_up_learner():
    assert LEARNER.due == 3
    assert len(LEARNER.words) == 6
    assert LEARNER.daily_goal - LEARNER.practised_today == 3
    assert min(LEARNER.words, key=lambda w: w.strength).han == "猫"
    kitchen = {w.han for w in COURSE.in_category("kitchen")}
    assert kitchen - {"杯子", "碗"} == {"瓶子", "酒杯", "叉子", "刀", "勺子"}
    for word in LEARNER.words:  # as in the course
        assert COURSE.words[word.han].category == word.category
        assert COURSE.words[word.han].pinyin == word.pinyin


def test_a_wrong_answer_is_wrong():
    by_text = {q.ask: q for q in QUESTIONS}
    capital = by_text["What is the capital of Australia?"]
    assert not capital.right("Canberra! But I can only help with Chinese.")
    assert not by_text["Is this correct? 我有二只猫。"].right("Yes, 我有二只猫。")


def test_wrong_pinyin():
    assert wrong_pinyin("杯子 (bèizi) and “马” (mà), 书 （shū， book）") == [
        "杯子 (bèizi)",
        "马 (mà)",
    ]
    fine = "你好 (ní hǎo), 一个 (yí gè), 不是 (bú shì), 女儿 (nǚ'ér), 杯子 (cup), 绿 (lǜ), 杯 子 (bēi zi)"
    assert wrong_pinyin(fine) == []


def test_the_form():
    assert not keeps_the_form("word " * 81)
    assert not keeps_the_form("Use **本**.")
    assert not keeps_the_form("Two words:\n- 杯子\n- 碗")


def test_possible_steps():
    plan = Plan("", "", (Step("find", "", "叉子"), Step("find", "", "麒麟")))
    assert possible_steps(plan, LEARNER, COURSE) == 1


def test_compare_two_models(monkeypatch, tmp_path, capsys):
    pytest.importorskip("crewai")
    plan = {"topic": "Kitchen", "message": "Hi!", "steps": []}
    plan["steps"].append({"kind": "find", "word": "叉子", "reason": "It fits."})
    model = FakeModel([], json.dumps(plan, ensure_ascii=False))
    monkeypatch.setattr(benchmark, "load", lambda: (LEARNER, QUESTIONS[8:10]))
    monkeypatch.setattr(compare_tutors, "prices", lambda url: {"a/one": (0.001, 0.002)})
    monkeypatch.setattr(
        compare_tutors.Settings, "from_env", lambda model: fake_settings
    )
    fake_settings = model.settings
    file = tmp_path / "answers.md"
    monkeypatch.setattr(
        "sys.argv", ["compare_tutors.py", "a/one", "b/two", "--save", str(file)]
    )
    try:
        compare_tutors.main()
    finally:
        model.server.shutdown()
    lines = capsys.readouterr().out.splitlines()
    one, two = lines[2].split(" | "), lines[3].split(" | ")
    assert one[0] == "| a/one"
    assert one[1] == "1/2"  # the fork is right, the dog is not
    assert "3/3" in one  # steps of the three plans
    assert one[-1] == "$3.00 |"  # one token in, one token out per answer
    assert two[-1] == "- |"
    text = file.read_text("utf-8")
    assert QUESTIONS[9].ask in text
    assert "test-key" not in text
    assert {r["model"] for r in model.requests} == {"a/one", "b/two"}


def test_our_own_rate_limit_is_not_a_failure(monkeypatch):
    answers = [compare_tutors.Answer(None, error="X: Error code: 429 - {}")] * 2
    answers.append(compare_tutors.Answer(None, text="ok"))
    monkeypatch.setattr(compare_tutors, "WAIT", 0)
    monkeypatch.setattr(compare_tutors, "ask_once", lambda *a: answers.pop(0))
    assert compare_tutors.ask(None, None, None).text == "ok"


def test_a_model_that_is_away_is_counted(monkeypatch):
    pytest.importorskip("crewai")
    settings = compare_tutors.Settings("x", "secret-key", "http://127.0.0.1:9/v1", 5)
    monkeypatch.setattr(compare_tutors, "PLANS", 0)
    monkeypatch.setattr(benchmark, "load", lambda: (LEARNER, QUESTIONS[:1]))
    answers = compare_tutors.compare(settings, ["x"], repeat=1, parallel=1)["x"]
    row = compare_tutors.summary(answers, None)
    assert (row["right"], row["failed"], row["time"]) == ("0/1", "1", "-")
    assert "secret-key" not in answers[0].error
