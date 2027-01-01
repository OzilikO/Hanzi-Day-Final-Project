"""Finds the help text that answers a question.

A small ready-made model from Hugging Face turns sentences into lists of numbers
(embeddings): sentences with a similar meaning get similar numbers. The learner's
question is compared with the example questions and the answer of every topic. So
the bot can only answer with texts we wrote, and never invents a button.
"""

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from model import FOLDER, MINILM, Model

HELP_FILE = FOLDER / "help.json"
MAX_LENGTH = 300  # characters of a question
OTHERS = 2  # topics offered besides the answer

# Chosen with tests/questions.json.
ANSWER_WEIGHT = 0.5  # the answer counts half as much as the example questions
SURE = 0.35  # less alike than this: the bot says that it does not know


@dataclass(frozen=True)
class Topic:
    id: str
    title: str
    questions: list[str]
    answer: str
    button: str | None
    page: str | None  # the page of the app that the button opens

    def to_json(self) -> dict:
        """What the app needs."""
        return {
            "id": self.id,
            "title": self.title,
            "answer": self.answer,
            "button": self.button,
            "page": self.page,
        }


def load_help(path: Path = HELP_FILE) -> tuple[list[Topic], list[str]]:
    """The topics, and questions about things that the app does not have."""
    data = json.loads(path.read_text(encoding="utf-8"))
    return [Topic(**topic) for topic in data["topics"]], data["not_in_the_app"]


class Embedder:
    """Sentences -> one list of numbers each, of length 1. Runs on the processor."""

    def __init__(self, model: Model = MINILM):
        import onnxruntime
        from tokenizers import Tokenizer

        self._tokenizer = Tokenizer.from_file(str(model.folder / "tokenizer.json"))
        self._tokenizer.enable_truncation(128)
        self._tokenizer.enable_padding()
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = 1  # the virtual machine has two slow cores
        self._session = onnxruntime.InferenceSession(
            str(model.folder / model.weights),
            options,
            providers=["CPUExecutionProvider"],
        )

    def __call__(self, sentences: list[str]) -> np.ndarray:
        tokens = self._tokenizer.encode_batch(sentences)
        mask = np.array([t.attention_mask for t in tokens], np.int64)
        words = self._session.run(
            None,
            {
                "input_ids": np.array([t.ids for t in tokens], np.int64),
                "attention_mask": mask,
                "token_type_ids": np.zeros_like(mask),
            },
        )[0]
        # A sentence is the average of its words.
        vectors = (words * mask[..., None]).sum(axis=1)
        return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)


class Finder:
    def __init__(self, embed, topics: list[Topic], unknown: list[str]):
        """`embed`: an Embedder, or a made-up one in the tests."""
        self.topics = topics
        self._embed = embed
        self._examples = [embed([*t.questions, t.title]) for t in topics]
        self._answers = embed([f"{t.title}. {t.answer}" for t in topics])
        self._unknown = embed(unknown)

    @classmethod
    def load(cls) -> "Finder":
        return cls(Embedder(), *load_help())

    def find(self, question: str) -> dict:
        """{"answer": a topic or None, "others": topics, "score": 0 to 1}"""
        question = " ".join(question.split())[:MAX_LENGTH]
        # A Turkish keyboard writes "ı forgot": the model does not know this letter.
        question = question.replace("ı", "i")
        if not question:
            raise ValueError("Ask a question.")
        vector = self._embed([question])[0]
        examples = np.array([(e @ vector).max() for e in self._examples])
        scores = examples + ANSWER_WEIGHT * (self._answers @ vector)
        scores /= 1 + ANSWER_WEIGHT
        order = np.argsort(-scores)
        known = (
            scores[order[0]] >= SURE and (self._unknown @ vector).max() < examples.max()
        )
        best = [self.topics[i].to_json() for i in order[: OTHERS + 1]]
        return {
            "answer": best[0] if known else None,
            "others": best[1:] if known else best,
            "score": round(float(scores[order[0]]), 3),
        }
