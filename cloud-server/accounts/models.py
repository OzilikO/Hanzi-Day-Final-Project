from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class Profile(models.Model):
    """What the learner chooses about themselves. The user name and password
    are in Django's own User model."""

    class Level(models.TextChoices):
        BEGINNER = "beginner", "Complete beginner"
        SOME_WORDS = "some_words", "I know some words"

    class Avatar(models.TextChoices):
        PANDA = "panda"
        TIGER = "tiger"
        DRAGON = "dragon"
        RABBIT = "rabbit"
        MONKEY = "monkey"
        CAT = "cat"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile"
    )
    display_name = models.CharField(max_length=40)
    level = models.CharField(
        max_length=20, choices=Level.choices, default=Level.BEGINNER
    )
    avatar = models.CharField(
        max_length=20, choices=Avatar.choices, default=Avatar.PANDA
    )
    daily_goal = models.PositiveSmallIntegerField(
        "words to practise per day",
        default=5,
        validators=[MinValueValidator(1), MaxValueValidator(50)],
    )
    created = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.display_name} ({self.user.username})"
