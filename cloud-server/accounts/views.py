import logging

from django.contrib.auth import authenticate, get_user_model
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.exceptions import AuthenticationFailed, PermissionDenied
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .models import Profile
from .serializers import ProfileSerializer, SignupSerializer

logger = logging.getLogger(__name__)
User = get_user_model()


def profile_of(user) -> Profile:
    # A user made with "createsuperuser" has no profile yet.
    return Profile.objects.get_or_create(
        user=user, defaults={"display_name": user.username}
    )[0]


def session(user, code=status.HTTP_200_OK) -> Response:
    """The answer to sign up and log in: the token and the profile."""
    token, _ = Token.objects.get_or_create(user=user)
    return Response(
        {"token": token.key, "profile": ProfileSerializer(profile_of(user)).data},
        status=code,
    )


class PublicView(APIView):
    """Works without a login, but only a limited number of times per minute."""

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"


class SignupView(PublicView):
    def post(self, request):
        serializer = SignupSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        logger.info("new account %s", user.pk)
        return session(user, status.HTTP_201_CREATED)


class LoginView(PublicView):
    def post(self, request):
        name = str(request.data.get("username", "")).strip()
        # Sign up refuses names that differ only in case, so this finds one user.
        known = User.objects.filter(username__iexact=name).first()
        user = authenticate(
            request,
            username=known.username if known else name,
            password=str(request.data.get("password", "")),
        )
        if user is None:  # the same message for both, to not reveal user names
            raise AuthenticationFailed("Wrong user name or password.")
        return session(user)

    def handle_exception(self, exc):
        response = super().handle_exception(exc)
        if isinstance(exc, AuthenticationFailed):
            response.status_code = status.HTTP_401_UNAUTHORIZED
        return response


class LogoutView(APIView):
    def post(self, request):
        request.auth.delete()  # the token stops working on every device
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    """The profile of the user who is logged in."""

    def get(self, request):
        return Response(ProfileSerializer(profile_of(request.user)).data)

    def patch(self, request):
        serializer = ProfileSerializer(
            profile_of(request.user), data=request.data, partial=True
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    def delete(self, request):
        """Delete the account with all words, photos and results."""
        if not request.user.check_password(str(request.data.get("password", ""))):
            raise PermissionDenied("Wrong password.")
        for word in request.user.words.exclude(photo=""):
            word.photo.delete(save=False)
        request.user.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
