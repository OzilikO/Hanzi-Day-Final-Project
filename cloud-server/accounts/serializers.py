from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from rest_framework import serializers

from .models import Profile

User = get_user_model()


class ProfileSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source="user.username", read_only=True)

    class Meta:
        model = Profile
        fields = (
            "username",
            "display_name",
            "level",
            "avatar",
            "daily_goal",
            "created",
        )
        read_only_fields = ("created",)


class SignupSerializer(serializers.Serializer):
    username = serializers.RegexField(
        r"^[\w.-]+$",
        min_length=3,
        max_length=30,
        error_messages={"invalid": "Use only letters, digits, dot, - and _."},
    )
    password = serializers.CharField(
        max_length=128, write_only=True, trim_whitespace=False
    )
    display_name = serializers.CharField(max_length=40, required=False)
    level = serializers.ChoiceField(Profile.Level.choices, required=False)
    avatar = serializers.ChoiceField(Profile.Avatar.choices, required=False)

    def validate_username(self, value):
        # "Ozan" and "ozan" would be confusing as two accounts.
        if User.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError("This user name is already taken.")
        return value

    def validate(self, attrs):
        try:
            validate_password(attrs["password"], User(username=attrs["username"]))
        except DjangoValidationError as exception:
            raise serializers.ValidationError(
                {"password": list(exception.messages)}
            ) from exception
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        user = User.objects.create_user(
            validated_data.pop("username"), password=validated_data.pop("password")
        )
        validated_data.setdefault("display_name", user.username)
        Profile.objects.create(user=user, **validated_data)
        return user
