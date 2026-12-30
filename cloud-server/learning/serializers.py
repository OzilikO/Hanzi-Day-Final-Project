import json

from rest_framework import serializers

from . import schedule
from .models import Practice, Review, SavedWord


class WordSerializer(serializers.ModelSerializer):
    stage = serializers.CharField(read_only=True)
    strength = serializers.IntegerField(read_only=True)
    has_photo = serializers.SerializerMethodField()

    class Meta:
        model = SavedWord
        fields = (
            "id",
            "han",
            "pinyin",
            "english",
            "label",
            "category",
            "times_captured",
            "has_photo",
            "stage",
            "strength",
            "due",
            "created",
        )
        read_only_fields = ("times_captured", "due", "created")

    def get_has_photo(self, word) -> bool:
        return bool(word.photo)

    def validate_han(self, value):
        if not all("\u4e00" <= c <= "\u9fff" for c in value):
            raise serializers.ValidationError("Use Chinese characters only.")
        return value


class ReviewWordSerializer(WordSerializer):
    """A word in the review session, with the next date for each button."""

    intervals = serializers.SerializerMethodField()

    class Meta(WordSerializer.Meta):
        fields = (*WordSerializer.Meta.fields, "intervals")

    def get_intervals(self, word) -> dict:
        return schedule.next_intervals(word.card)


class RatingSerializer(serializers.Serializer):
    rating = serializers.ChoiceField(Review.Rating.choices)


class PracticeSerializer(serializers.ModelSerializer):
    class Meta:
        model = Practice
        fields = ("id", "kind", "score", "details", "created")
        read_only_fields = ("created",)

    def validate_details(self, value):
        if not isinstance(value, list) or len(json.dumps(value)) > 4000:
            raise serializers.ValidationError("Must be a short list.")
        return value
