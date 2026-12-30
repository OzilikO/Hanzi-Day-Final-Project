"""The tools of the tutor agent: they look up facts, they change nothing."""

import json

from crewai.tools import BaseTool, tool

from tutor.course import Course
from tutor.learner import Learner


def tools_for(learner: Learner, course: Course) -> list[BaseTool]:
    def answer(data: object) -> str:
        return json.dumps(data, ensure_ascii=False)

    @tool("learner_progress")
    def learner_progress() -> str:
        """The learner's numbers: goal, due reviews, averages, difficult words
        and which groups of objects they photograph most."""
        return answer(
            {
                "level": learner.level,
                "words_in_notebook": len(learner.words),
                "due_reviews": learner.due,
                "practised_today": learner.practised_today,
                "daily_goal": learner.daily_goal,
                "writing_average": learner.writing_average,
                "pronunciation_average": learner.pronunciation_average,
                "difficult_words": list(learner.hardest),
                "photographed_most": [
                    {"category": c, "photos": n} for c, n in learner.interests
                ],
                "all_categories": course.categories,
            }
        )

    @tool("notebook")
    def notebook() -> str:
        """The words the learner has already saved, the weakest first."""
        weakest = sorted(learner.words, key=lambda w: w.strength)[:60]
        return answer(
            [
                {
                    "word": w.han,
                    "pinyin": w.pinyin,
                    "english": w.english,
                    "category": w.category,
                    "stage": w.stage,
                    "remembered_percent": w.strength,
                    "due": w.due,
                }
                for w in weakest
            ]
        )

    @tool("words_to_find")
    def words_to_find(category: str) -> str:
        """The objects of one category that the learner has not found yet."""
        if category not in course.categories:
            return answer({"error": "Unknown category", "use": course.categories})
        return answer(
            [
                {"word": w.han, "pinyin": w.pinyin, "english": w.english}
                for w in course.in_category(category)
                if learner.word(w.han) is None
            ]
        )

    @tool("word_lesson")
    def word_lesson(word: str) -> str:
        """Measure word, example sentence and characters of one Chinese word."""
        if word not in course.words and learner.word(word) is None:
            return answer({"error": "This word is not in the course."})
        lesson = course.lessons.lesson(word)
        return answer(
            {
                "measure": lesson["measure"],
                "example": lesson["example"],
                "characters": [
                    {k: c[k] for k in ("han", "pinyin", "meaning", "radical", "origin")}
                    for c in lesson["characters"]
                ],
            }
        )

    return [learner_progress, notebook, words_to_find, word_lesson]
