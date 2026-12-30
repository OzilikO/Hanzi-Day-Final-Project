"""The numbers of the Today and Progress screens."""

from collections import Counter
from datetime import date, timedelta

from django.db.models import Avg, Count, Q
from django.utils import timezone

from .models import Practice, Review, SavedWord


def active_days(user) -> set[date]:
    """The days on which the learner saved, reviewed or practised a word."""
    moments = [
        *SavedWord.objects.filter(user=user).values_list("created", flat=True),
        *Review.objects.filter(word__user=user).values_list("created", flat=True),
        *Practice.objects.filter(word__user=user).values_list("created", flat=True),
    ]
    return {timezone.localdate(moment) for moment in moments}


def streak(days: set[date], today: date) -> int:
    """Days in a row until today. A streak is not lost before the day is over,
    so it may also end yesterday."""
    day = today if today in days else today - timedelta(days=1)
    count = 0
    while day in days:
        count += 1
        day -= timedelta(days=1)
    return count


def words_practised_on(user, day: date) -> int:
    reviewed = Review.objects.filter(word__user=user, created__date=day)
    practised = Practice.objects.filter(word__user=user, created__date=day)
    return len(
        {*reviewed.values_list("word", flat=True)}
        | {*practised.values_list("word", flat=True)}
    )


def progress(user) -> dict:
    today = timezone.localdate()
    words = SavedWord.objects.filter(user=user)
    all_words = list(words)
    added = Counter(timezone.localdate(w.created) for w in all_words)
    week = [today - timedelta(days=n) for n in range(6, -1, -1)]
    averages = Practice.objects.filter(word__user=user).aggregate(
        writing=Avg("score", filter=Q(kind=Practice.Kind.WRITING)),
        pronunciation=Avg("score", filter=Q(kind=Practice.Kind.PRONUNCIATION)),
    )
    # Hardest = forgotten most often, then the lowest practice score.
    hardest = (
        words.annotate(
            forgotten=Count(
                "reviews", filter=Q(reviews__rating=Review.Rating.AGAIN), distinct=True
            ),
            average=Avg("practices__score"),
        )
        .filter(Q(forgotten__gt=0) | Q(average__lt=80))
        .order_by("-forgotten", "average")[:3]
    )
    interests = Counter()
    for word in all_words:
        if word.category:
            interests[word.category] += word.times_captured
    return {
        "total_words": len(all_words),
        "stages": {
            stage: sum(w.stage == stage for w in all_words)
            for stage in ("new", "learning", "mastered")
        },
        "due": words.filter(due__lte=timezone.now()).count(),
        "streak": streak(active_days(user), today),
        "practised_today": words_practised_on(user, today),
        "week": [{"date": d.isoformat(), "words": added[d]} for d in week],
        "averages": {k: None if v is None else round(v) for k, v in averages.items()},
        "hardest": [w.pk for w in hardest],
        "interests": [
            {"category": name, "count": n} for name, n in interests.most_common(5)
        ],
    }
