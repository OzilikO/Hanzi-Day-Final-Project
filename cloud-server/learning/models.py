import secrets

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from . import schedule


def photo_path(word, filename) -> str:
    # A random name: the name of the file on the phone is not kept.
    return f"{word.user_id}/{secrets.token_hex(8)}.jpg"


class SavedWord(models.Model):
    """A word in the notebook of one learner, with its review schedule."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="words"
    )
    han = models.CharField("characters", max_length=16)
    pinyin = models.CharField(max_length=60)
    english = models.CharField(max_length=80)
    # What the recognition model saw ("cup") and its group ("kitchen"). The
    # groups show what the learner photographs most (for the AI tutor).
    label = models.CharField(max_length=60, blank=True)
    category = models.CharField(max_length=40, blank=True)
    times_captured = models.PositiveIntegerField(default=1)
    photo = models.ImageField(upload_to=photo_path, blank=True)
    created = models.DateTimeField(auto_now_add=True)

    card = models.JSONField("FSRS card", default=schedule.new_card, editable=False)
    due = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ["-created", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["user", "han"], name="one_word_per_user")
        ]

    def __str__(self):
        return f"{self.han} ({self.english})"

    @property
    def stage(self) -> str:
        return schedule.stage(self.card)

    @property
    def strength(self) -> int:
        return schedule.strength(self.card)

    def review(self, rating: str) -> "Review":
        """Rate the word: plan the next review and keep the answer."""
        self.card = schedule.review(self.card, rating)
        self.due = schedule.due(self.card)
        self.save(update_fields=["card", "due"])
        return self.reviews.create(rating=rating)


class Review(models.Model):
    class Rating(models.TextChoices):
        AGAIN = "again"
        HARD = "hard"
        GOOD = "good"
        EASY = "easy"

    word = models.ForeignKey(
        SavedWord, on_delete=models.CASCADE, related_name="reviews"
    )
    rating = models.CharField(max_length=5, choices=Rating.choices)
    created = models.DateTimeField(auto_now_add=True, db_index=True)

    def __str__(self):
        return f"{self.word.han}: {self.rating}"


class Practice(models.Model):
    """One try at saying or writing a word."""

    class Kind(models.TextChoices):
        PRONUNCIATION = "pronunciation"
        WRITING = "writing"

    word = models.ForeignKey(
        SavedWord, on_delete=models.CASCADE, related_name="practices"
    )
    kind = models.CharField(max_length=15, choices=Kind.choices)
    score = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(0), MaxValueValidator(100)]
    )
    # Short feedback per syllable or character, for the history and the tutor.
    details = models.JSONField(default=list, blank=True)
    created = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created", "-id"]

    def __str__(self):
        return f"{self.word.han} {self.kind}: {self.score}"
