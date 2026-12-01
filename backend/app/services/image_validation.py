"""Validate and normalize user-supplied raster images before private storage."""
from io import BytesIO
import warnings

from fastapi import HTTPException
from PIL import Image, UnidentifiedImageError

from app.core.config import settings

MIME_FORMATS = {"image/jpeg": ("JPEG", ".jpg"), "image/png": ("PNG", ".png"), "image/webp": ("WEBP", ".webp")}
SIGNATURES = {"image/jpeg": (b"\xff\xd8\xff",), "image/png": (b"\x89PNG\r\n\x1a\n",), "image/webp": (b"RIFF",)}


def validate_and_normalize_image(content: bytes, content_type: str | None) -> tuple[bytes, str, str]:
    if content_type not in MIME_FORMATS:
        raise HTTPException(status_code=415, detail="Only JPEG, PNG, and WebP images are accepted")
    if not content or not any(content.startswith(prefix) for prefix in SIGNATURES[content_type]):
        raise HTTPException(status_code=415, detail="File content does not match an accepted image format")
    if content_type == "image/webp" and content[8:12] != b"WEBP":
        raise HTTPException(status_code=415, detail="Invalid WebP image")
    expected_format, extension = MIME_FORMATS[content_type]
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(content)) as image:
                if image.format != expected_format:
                    raise HTTPException(status_code=415, detail="Declared image type does not match decoded image")
                width, height = image.size
                if width < 1 or height < 1:
                    raise HTTPException(status_code=422, detail="Image dimensions are invalid")
                if width > settings.upload_image_max_dimension or height > settings.upload_image_max_dimension or width * height > settings.upload_image_max_pixels:
                    raise HTTPException(status_code=413, detail="Image dimensions exceed the configured processing limits")
                image.verify()
            with Image.open(BytesIO(content)) as image:
                image.load()
                normalized = image.convert("RGBA" if "A" in image.getbands() and expected_format == "PNG" else "RGB")
                output = BytesIO()
                if expected_format == "JPEG":
                    normalized.save(output, format=expected_format, quality=90, optimize=True)
                elif expected_format == "WEBP":
                    normalized.save(output, format=expected_format, quality=90, method=4)
                else:
                    normalized.save(output, format=expected_format, optimize=True)
    except HTTPException:
        raise
    except (Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise HTTPException(status_code=413, detail="Image dimensions exceed the configured processing limits") from None
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError):
        raise HTTPException(status_code=415, detail="Image could not be decoded safely") from None
    return output.getvalue(), content_type, extension
