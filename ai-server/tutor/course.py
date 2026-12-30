"""The words the app can teach: everything the camera models recognise."""

from dataclasses import dataclass

from lessons.lesson import LessonBook
from recognition.vocabulary import Vocabulary


@dataclass(frozen=True)
class CourseWord:
    han: str
    pinyin: str
    english: str
    category: str


class Course:
    def __init__(self, vocabulary: Vocabulary, lessons: LessonBook):
        self.lessons = lessons
        self.words = {
            w.han: CourseWord(w.han, w.py, w.en, lessons.category(w.han))
            for w in vocabulary.words.values()
        }

    @property
    def categories(self) -> list[str]:
        return sorted({w.category for w in self.words.values()})

    def in_category(self, category: str) -> list[CourseWord]:
        return [w for w in self.words.values() if w.category == category]
