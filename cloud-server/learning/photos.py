"""Checks an uploaded photo and makes it small."""

import io
import warnings

from django.core.files.base import ContentFile
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_SIDE = 1024  # pixels: enough for the phone screen


class BadPhoto(ValueError):
    pass


def clean_photo(upload) -> ContentFile:
    """The photo as a new JPEG file. Re-encoding also removes the EXIF data, so
    the place where the photo was taken is not stored."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            image = ImageOps.exif_transpose(Image.open(upload)).convert("RGB")
    except (
        UnidentifiedImageError,
        OSError,
        ValueError,
        SyntaxError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ) as exception:
        raise BadPhoto("The file is not a photo that can be read.") from exception
    image.thumbnail((MAX_SIDE, MAX_SIDE))
    output = io.BytesIO()
    image.save(output, "JPEG", quality=85)
    return ContentFile(output.getvalue(), name="photo.jpg")
