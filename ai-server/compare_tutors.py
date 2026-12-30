"""Compare language models for the tutor agent.

    python compare_tutors.py                          the models in MODELS
    python compare_tutors.py qwen/qwen4-35b-a3b ...   only these
    python compare_tutors.py qwen/qwen4-35b-a3b@alibaba   only on this host
    python compare_tutors.py --repeat 3               ask everything three times
    python compare_tutors.py --save answers.md        keep every answer to read

It needs TUTOR_API_KEY in .env (OpenRouter) and costs a few cents. Every model
works inside our own agent, with the same tools and the same made-up learner
(tutor/benchmark.py). No real learner's data is sent.

    right        the answer has the fact we asked for, and nothing forbidden
    form         at most 80 words and no Markdown
    pinyin       number of words with wrong pinyin, in all answers
    plan steps   steps of its lesson plans that the app can open
    failed       no usable answer
    time         median for one answer, tool calls included
    cost         for 1,000 chat answers, from the tokens really used
"""

import argparse
import contextlib
import dataclasses
import io
import json
import statistics
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from lessons.lesson import LessonBook
from recognition.vocabulary import Vocabulary
from tutor import benchmark
from tutor.benchmark import GROUPS, Question
from tutor.course import Course
from tutor.learner import Learner
from tutor.tutor import Settings, Tutor, conversation_text

MODELS = (
    "qwen/qwen4-35b-a3b@alibaba",
    "qwen/qwen4-35b-a3b",
    "qwen/qwen4-max",
    "deepseek/deepseek-v4.1-flash@alibaba",
    "anthropic/claude-haiku-5.5",
    "meta/muse-ember-1.1",
)
PLANS = 3  # lesson plans per model and round
WAIT, WAITS = 20, 15  # seconds and tries when our account asks too fast


@dataclass
class Answer:
    question: Question | None  # None: a lesson plan
    text: str = ""
    error: str = ""
    seconds: float = 0.0
    tokens_in: int = 0
    tokens_out: int = 0
    steps: int = 0
    possible: int = 0


def ask(tutor: Tutor, learner: Learner, question: Question | None) -> Answer:
    """One answer. OpenRouter's limit of requests per minute is about our account,
    not about the model, so then it waits and asks again."""
    for _ in range(WAITS):
        answer = ask_once(tutor, learner, question)
        if "Error code: 429" not in answer.error:
            break
        time.sleep(WAIT)
    return answer


def ask_once(tutor: Tutor, learner: Learner, question: Question | None) -> Answer:
    answer = Answer(question)
    crew, start = tutor.crew_for(learner), time.perf_counter()
    try:
        if question:
            answer.text = crew.chat(conversation_text(question.messages))
            if not answer.text:
                answer.error = "empty answer"
        else:
            plan = crew.plan()
            answer.steps = len(plan.steps)
            answer.possible = benchmark.possible_steps(plan, learner, tutor.course)
            answer.text = "; ".join(f"{s.kind} {s.word}".strip() for s in plan.steps)
    except Exception as error:  # noqa: BLE001 - a failure is a result here
        text = " ".join(f"{type(error).__name__}: {error}".split())
        text = text.replace(tutor.settings.api_key, "***")
        # The reason can be at the start or at the end of a long text.
        answer.error = text if len(text) < 250 else f"{text[:120]} … {text[-120:]}"
    answer.seconds = time.perf_counter() - start
    used = crew.llm.get_token_usage_summary()
    answer.tokens_in, answer.tokens_out = used.prompt_tokens, used.completion_tokens
    return answer


def prices(base_url: str) -> dict[str, tuple[float, float]]:
    """Dollars per token (in, out) of every model, from OpenRouter's public list."""
    try:
        with urllib.request.urlopen(f"{base_url}/models", timeout=20) as response:
            models = json.load(response)["data"]
        return {
            m["id"]: (float(m["pricing"]["prompt"]), float(m["pricing"]["completion"]))
            for m in models
        }
    except (KeyError, OSError, TypeError, ValueError) as error:
        print(f"No prices: {type(error).__name__}", file=sys.stderr)
        return {}


def summary(answers: list[Answer], price: tuple[float, float] | None) -> dict:
    chats = [a for a in answers if a.question]
    plans = [a for a in answers if not a.question]
    good = [a for a in chats if not a.error]
    right = [a for a in good if a.question.right(a.text)]
    result = {"right": f"{len(right)}/{len(chats)}"}
    for group in GROUPS:
        asked = sum(a.question.group == group for a in chats)
        result[group] = f"{sum(a.question.group == group for a in right)}/{asked}"
    form = sum(benchmark.keeps_the_form(a.text) for a in good)
    result["form"] = f"{form}/{len(good)}"
    result["pinyin"] = str(sum(len(benchmark.wrong_pinyin(a.text)) for a in good))
    result["plan steps"] = (
        f"{sum(a.possible for a in plans)}/{sum(a.steps for a in plans)}"
    )
    result["failed"] = str(sum(bool(a.error) for a in answers))
    result["time"] = (
        f"{statistics.median(a.seconds for a in good):.1f} s" if good else "-"
    )
    result["cost"] = "-"
    if price and good:
        dollars = sum(a.tokens_in * price[0] + a.tokens_out * price[1] for a in good)
        result["cost"] = f"${1000 * dollars / len(good):.2f}"
    return result


def table(rows: dict[str, dict]) -> str:
    columns = ["model", *next(iter(rows.values()))]
    lines = [columns, ["---"] * len(columns)]
    lines += [[model, *row.values()] for model, row in rows.items()]
    return "\n".join("| " + " | ".join(line) + " |" for line in lines)


def report(results: dict[str, list[Answer]], rows: dict[str, dict]) -> str:
    """Every answer, question by question, to read and compare."""
    parts = ["# Tutor models: every answer", table(rows)]
    first = next(iter(results.values()))
    for i, answer in enumerate(first):
        title = answer.question.ask if answer.question else "Lesson plan"
        parts.append(f"## {i + 1}. {title}")
        for model, answers in results.items():
            a = answers[i]
            mark = "failed" if a.error else ""
            if a.question and not a.error:
                mark = "right" if a.question.right(a.text) else "WRONG"
                if pairs := benchmark.wrong_pinyin(a.text):
                    mark += f", pinyin: {', '.join(pairs)}"
            text = " ".join((a.error or a.text).split())
            parts.append(f"- **{model}** ({mark or 'plan'}, {a.seconds:.1f} s): {text}")
    return "\n\n".join(parts) + "\n"


def compare(
    settings: Settings, models: list[str], repeat: int, parallel: int
) -> dict[str, list[Answer]]:
    course = Course(Vocabulary.load(), LessonBook.load())
    learner, questions = benchmark.load()
    jobs = [*questions, *[None] * PLANS] * repeat

    def ask_all(model: str) -> list[Answer]:
        tutor = Tutor(course, dataclasses.replace(settings, model=model))
        with ThreadPoolExecutor(parallel) as pool:
            return list(pool.map(lambda job: ask(tutor, learner, job), jobs))

    # All models at the same time, so a slow minute of the internet hits all.
    with ThreadPoolExecutor(len(models)) as pool:
        return dict(zip(models, pool.map(ask_all, models), strict=True))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("models", nargs="*", default=list(MODELS))
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--parallel", type=int, default=3, help="per model")
    parser.add_argument("--save", type=Path, help="Markdown file for all answers")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    settings = Settings.from_env(model=args.models[0])
    if not settings:
        sys.exit("Put TUTOR_API_KEY into .env first (see README.md).")
    with contextlib.redirect_stdout(io.StringIO()):  # CrewAI prints a lot
        results = compare(settings, args.models, args.repeat, args.parallel)
    price = prices(settings.base_url)
    rows = {
        m: summary(answers, price.get(m.partition("@")[0]))
        for m, answers in results.items()
    }
    print(table(rows))
    for model, answers in results.items():
        for error in sorted({a.error for a in answers if a.error}):
            print(f"{model}: {error}")
    if args.save:
        args.save.write_text(report(results, rows), "utf-8")
        print(f"All answers: {args.save}")


if __name__ == "__main__":
    main()
