from datetime import date, datetime, timedelta
from unittest import mock
from zoneinfo import ZoneInfo

from django.test import SimpleTestCase
from django.utils import timezone

from learning import schedule
from learning.models import Practice, Review, SavedWord
from learning.progress import streak

from .base import CUP, ApiTest

NOW = datetime(2027, 1, 4, 12, tzinfo=ZoneInfo("Europe/Istanbul"))


class ScheduleTest(SimpleTestCase):
    def test_new_word_is_due_now(self):
        self.assertEqual(schedule.stage(schedule.new_card()), "new")

    def test_better_ratings_wait_longer(self):
        card = schedule.new_card()
        dates = [schedule.due(schedule.review(card, r, NOW)) for r in schedule.RATINGS]
        self.assertEqual(dates, sorted(dates))
        self.assertEqual(schedule.next_intervals(card, NOW)["easy"], "8 days")

    def test_word_is_mastered_after_successful_reviews(self):
        card, now, stages = schedule.new_card(), NOW, []
        for _ in range(4):
            card = schedule.review(card, "good", now)
            now = schedule.due(card)
            stages.append(schedule.stage(card))
        self.assertEqual((stages[0], stages[-1]), ("learning", "mastered"))

    def test_strength_drops_with_time(self):
        card = schedule.review(schedule.new_card(), "easy", NOW)
        fresh = schedule.strength(card, NOW)
        later = schedule.strength(card, NOW + timedelta(days=60))
        self.assertEqual(fresh, 100)
        self.assertLess(later, 80)

    def test_interval_text(self):
        for interval, text in [
            (timedelta(seconds=20), "1 min"),
            (timedelta(minutes=10), "10 min"),
            (timedelta(hours=5), "5 h"),
            (timedelta(days=1), "1 day"),
            (timedelta(days=12), "12 days"),
        ]:
            self.assertEqual(schedule.interval_text(interval), text)

    def test_streak(self):
        today = date(2027, 1, 4)
        before = [today - timedelta(days=n) for n in range(5)]
        self.assertEqual(streak(set(before[:3]), today), 3)
        self.assertEqual(streak(set(before[1:3]), today), 2)  # today is not over
        self.assertEqual(streak(set(before[2:]), today), 0)
        self.assertEqual(streak(set(), today), 0)


class ReviewApiTest(ApiTest):
    def setUp(self):
        super().setUp()
        self.client = self.signup("ozan")
        self.pk = self.client.post("/api/words", CUP).data["id"]

    def test_review_moves_the_word_to_later(self):
        session = self.client.get("/api/reviews").data
        self.assertEqual(session["total"], 1)
        self.assertEqual(set(session["words"][0]["intervals"]), set(schedule.RATINGS))
        response = self.client.post(f"/api/words/{self.pk}/review", {"rating": "easy"})
        self.assertEqual(response.data["stage"], "learning")
        self.assertEqual(self.client.get("/api/reviews").data["total"], 0)
        self.assertEqual(Review.objects.get().rating, "easy")

    def test_unknown_rating(self):
        response = self.client.post(f"/api/words/{self.pk}/review", {"rating": "ok"})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Review.objects.count(), 0)

    def test_progress(self):
        url = f"/api/words/{self.pk}"
        self.client.post(f"{url}/review", {"rating": "again"})
        self.client.post(f"{url}/practices", {"kind": "pronunciation", "score": 70})
        self.client.post(f"{url}/practices", {"kind": "pronunciation", "score": 81})
        self.client.post("/api/words", CUP)
        data = self.client.get("/api/progress").data
        self.assertEqual(data["total_words"], 1)
        self.assertEqual(data["stages"], {"new": 0, "learning": 1, "mastered": 0})
        self.assertEqual((data["streak"], data["practised_today"]), (1, 1))
        self.assertEqual([d["words"] for d in data["week"]], [0] * 6 + [1])
        self.assertEqual(data["averages"], {"writing": None, "pronunciation": 76})
        self.assertEqual(data["hardest"], [self.pk])
        self.assertEqual(data["interests"], [{"category": "kitchen", "count": 2}])

    def test_streak_counts_istanbul_days(self):
        # 23:30 UTC on the 3rd is already the 4th in Istanbul.
        late = datetime(2027, 1, 3, 23, 30, tzinfo=ZoneInfo("UTC"))
        SavedWord.objects.update(created=late)
        with mock.patch.object(timezone, "now", return_value=NOW):
            data = self.client.get("/api/progress").data
        self.assertEqual((data["streak"], data["week"][-1]["words"]), (1, 1))
        self.assertEqual(Practice.objects.count(), 0)
