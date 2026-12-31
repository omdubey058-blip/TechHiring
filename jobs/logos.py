"""Normalize small company logos before saving them in PostgreSQL."""

from base64 import b64encode
from io import BytesIO

from django.core.exceptions import ValidationError
from PIL import Image, ImageOps


def encode_logo(upload):
    if upload.size > 2 * 1024 * 1024:
        raise ValidationError("Choose a logo of 2 MB or less.")
    try:
        with Image.open(upload, formats=("PNG", "JPEG", "WEBP")) as image:
            if image.width * image.height > 8_000_000 or max(image.size) > 4096:
                raise ValidationError(
                    "Choose a smaller logo (up to 8 megapixels and 4096 px per side)."
                )
            if getattr(image, "is_animated", False):
                raise ValidationError("Please upload a still image.")
            image.thumbnail((128, 128), Image.Resampling.LANCZOS)
            icon = ImageOps.exif_transpose(image).convert("RGBA")
            icon.info.clear()
            output = BytesIO()
            icon.save(output, format="PNG", optimize=True)
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValidationError("Upload a valid PNG, JPEG or WebP logo.") from exc
    return b64encode(output.getvalue()).decode("ascii")
