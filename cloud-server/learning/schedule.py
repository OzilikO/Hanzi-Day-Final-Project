"""When to review a word again.

FSRS (Free Spaced Repetition Scheduler, the algorithm Anki uses) decides it,
through the ready-made "fsrs" package. This module only stores its card in the
word and translates it into the texts the app shows.
"""

from datetime import UTC, datetime, timedelta

from django.utils import timezone
from fsrs import Card, Rating, Scheduler

RATINGS = {
    "again": Rating.Again,
    "hard": Rating.Hard,
    "good": Rating.Good,
    "easy": Rating.Easy,
}

# Anki calls a card "mature" when it is remembered for 21 days or more.
MASTERED_DAYS = 21

# Fuzzing would move the dates by a few random days; without it the app can
# show the exact next date on each button.
_scheduler = Scheduler(enable_fuzzing=False)


def new_card() -> dict:
    return Card().to_dict()


def review(card: dict, rating: str, now: datetime | None = None) -> dict:
    """The card after the learner rated how well they remembered the word."""
    now = _utc(now or timezone.now())
    updated, _ = _scheduler.review_card(Card.from_dict(card), RATINGS[rating], now)
    return updated.to_dict()


def due(card: dict) -> datetime:
    return Card.from_dict(card).due


def next_intervals(card: dict, now: datetime | None = None) -> dict[str, str]:
    """{"again": "1 min", ..., "easy": "8 days"} for the rating buttons."""
    now = _utc(now or timezone.now())
    return {
        rating: interval_text(due(review(card, rating, now)) - now)
        for rating in RATINGS
    }


def strength(card: dict, now: datetime | None = None) -> int:
    """How likely the learner still remembers the word now, in percent."""
    now = _utc(now or timezone.now())
    return round(100 * _scheduler.get_card_retrievability(Card.from_dict(card), now))


def stage(card: dict) -> str:
    fsrs_card = Card.from_dict(card)
    if fsrs_card.last_review is None:
        return "new"
    return "mastered" if fsrs_card.stability >= MASTERED_DAYS else "learning"


def interval_text(interval: timedelta) -> str:
    minutes = max(1, round(interval.total_seconds() / 60))
    if minutes < 60:
        return f"{minutes} min"
    hours = round(minutes / 60)
    if hours < 24:
        return f"{hours} h"
    days = round(hours / 24)
    return "1 day" if days == 1 else f"{days} days"


def _utc(moment: datetime) -> datetime:
    return moment.astimezone(UTC)  # fsrs accepts only UTC
