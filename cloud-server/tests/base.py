"""Shared helpers: a logged-in learner and a temporary folder for photos."""

import io
import shutil
import tempfile

from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image
from rest_framework.test import APIClient, APITestCase

PASSWORD = "nihao-xiexie-88"
CUP = {
    "han": "杯子",
    "pinyin": "bēizi",
    "english": "cup",
    "label": "cup",
    "category": "kitchen",
}


def photo(size=(1600, 1200), exif=None) -> SimpleUploadedFile:
    data = io.BytesIO()
    Image.new("RGB", size, "orange").save(data, "JPEG", exif=exif or Image.Exif())
    return SimpleUploadedFile("my cup.jpg", data.getvalue(), "image/jpeg")


class ApiTest(APITestCase):
    def setUp(self):
        cache.clear()  # forget the login attempts of the other tests
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        settings = override_settings(MEDIA_ROOT=folder)
        settings.enable()
        self.addCleanup(settings.disable)

    def signup(self, username="ozan", **extra) -> APIClient:
        """Create an account through the API; returns its logged-in client."""
        client = APIClient()
        response = client.post(
            "/api/auth/signup", {"username": username, "password": PASSWORD, **extra}
        )
        self.assertEqual(response.status_code, 201, response.data)
        client.credentials(HTTP_AUTHORIZATION=f"Token {response.data['token']}")
        return client
