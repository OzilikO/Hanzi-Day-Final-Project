import logging

from django.db import transaction
from django.db.models import F
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import SavedWord
from .photos import BadPhoto, clean_photo
from .progress import progress
from .serializers import (
    PracticeSerializer,
    RatingSerializer,
    ReviewWordSerializer,
    WordSerializer,
)

logger = logging.getLogger(__name__)
MAX_REVIEW_WORDS = 30  # in one session


class WordView(APIView):
    """Base of the views below: finds only words of the logged-in user, so a
    guessed id of someone else's word is "not found"."""

    def words(self):
        return SavedWord.objects.filter(user=self.request.user)

    def word(self, pk, lock=False) -> SavedWord:
        words = self.words().select_for_update() if lock else self.words()
        return get_object_or_404(words, pk=pk)


class WordListView(WordView):
    def get(self, request):
        return Response(WordSerializer(self.words(), many=True).data)

    def post(self, request):
        """Save a photographed word. The same word again only counts up and
        updates the photo; its review schedule stays."""
        serializer = WordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        photo = self._photo(request)
        values = dict(serializer.validated_data)
        with transaction.atomic():
            word, created = SavedWord.objects.get_or_create(
                user=request.user, han=values.pop("han"), defaults=values
            )
            if not created:
                SavedWord.objects.filter(pk=word.pk).update(
                    times_captured=F("times_captured") + 1, **values
                )
                word.refresh_from_db()
        if photo:
            old = word.photo.name
            word.photo.save("photo.jpg", photo)
            if old:
                word.photo.storage.delete(old)
        return Response(
            WordSerializer(word).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )

    @staticmethod
    def _photo(request):
        upload = request.FILES.get("photo")
        if upload is None:
            return None
        try:
            return clean_photo(upload)
        except BadPhoto as exception:
            raise ValidationError({"photo": str(exception)}) from exception


class WordDetailView(WordView):
    def get(self, request, pk):
        word = self.word(pk)
        history = PracticeSerializer(word.practices.all()[:20], many=True).data
        return Response({**WordSerializer(word).data, "practices": history})

    def delete(self, request, pk):
        word = self.word(pk)
        if word.photo:
            word.photo.delete(save=False)
        word.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class WordPhotoView(WordView):
    def get(self, request, pk):
        word = self.word(pk)
        if not word.photo:
            raise NotFound("This word has no photo.")
        response = FileResponse(word.photo.open("rb"), content_type="image/jpeg")
        response["Cache-Control"] = "private, max-age=86400"
        return response


class ReviewListView(WordView):
    """The words to review now, the most overdue first."""

    def get(self, request):
        due = self.words().filter(due__lte=timezone.now()).order_by("due")
        words = ReviewWordSerializer(due[:MAX_REVIEW_WORDS], many=True).data
        return Response({"total": due.count(), "words": words})


class ReviewView(WordView):
    @transaction.atomic
    def post(self, request, pk):
        serializer = RatingSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        word = self.word(pk, lock=True)
        word.review(serializer.validated_data["rating"])
        # With the next intervals: a forgotten word comes back in the session.
        return Response(ReviewWordSerializer(word).data)


class PracticeView(WordView):
    def post(self, request, pk):
        word = self.word(pk)
        serializer = PracticeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save(word=word)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class ProgressView(APIView):
    def get(self, request):
        return Response(progress(request.user))
