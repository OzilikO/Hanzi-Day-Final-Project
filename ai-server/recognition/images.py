"""Read the uploaded photo into an upright RGB image."""

import io

from PIL import Image, ImageOps, UnidentifiedImageError

# Phone photos are large. The models shrink the photo to a few hundred pixels
# anyway, so a smaller copy makes the request faster without losing accuracy.
MAX_SIDE = 1280


class BadImage(ValueError):
    """The upload is not an image Pillow can read."""


def load_image(data: bytes) -> Image.Image:
    try:
        image = Image.open(io.BytesIO(data))
        image.load()
    except (UnidentifiedImageError, OSError) as error:
        raise BadImage("The file is not a readable image.") from error

    # Phones store photos sideways and add a rotation tag (EXIF). Apply it,
    # otherwise the model sees the object lying on its side.
    image = ImageOps.exif_transpose(image)
    image = image.convert("RGB")
    image.thumbnail((MAX_SIDE, MAX_SIDE))
    return image
