"""Configurable image readability checks; these scores are not damage predictions."""
from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class ImageQualityResult:
    assessment_available: bool
    is_usable: bool | None
    quality_score: float | None
    blur_score: float | None
    brightness_score: float | None
    contrast_score: float | None
    image_width: int | None
    image_height: int | None
    warnings: list[str]
    suggested_action: str | None

    def as_dict(self) -> dict:
        return asdict(self)


def assess_image_quality(
    content: bytes,
    *,
    min_blur_score: float | None = None,
    min_brightness: float | None = None,
    max_brightness: float | None = None,
    min_contrast: float | None = None,
    min_dimension: int | None = None,
) -> ImageQualityResult:
    """Return normalized readability indicators, never infrastructure labels."""
    from app.core.config import settings
    min_blur_score = settings.vision_quality_min_blur_score if min_blur_score is None else min_blur_score
    min_brightness = settings.vision_quality_min_brightness if min_brightness is None else min_brightness
    max_brightness = settings.vision_quality_max_brightness if max_brightness is None else max_brightness
    min_contrast = settings.vision_quality_min_contrast if min_contrast is None else min_contrast
    min_dimension = settings.vision_quality_min_dimension if min_dimension is None else min_dimension
    if not content:
        return ImageQualityResult(True, False, 0.0, 0.0, 0.0, 0.0, None, None, ["The image file is empty."], "Upload a valid JPEG, PNG, or WebP photograph.")
    try:
        import cv2
        import numpy as np
        image = cv2.imdecode(np.frombuffer(content, dtype=np.uint8), cv2.IMREAD_COLOR)
    except ImportError:
        return ImageQualityResult(False, None, None, None, None, None, None, None, ["Image quality assessment is unavailable because OpenCV is not installed."], "The image upload is accepted; retry assessment after OpenCV is available.")
    except Exception:
        image = None
    if image is None:
        return ImageQualityResult(True, False, 0.0, 0.0, 0.0, 0.0, None, None, ["The image could not be decoded for quality checks."], "Upload a valid, uncorrupted image file.")

    height, width = image.shape[:2]
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    blur_raw = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    brightness = float(gray.mean())
    contrast_raw = float(gray.std())
    blur_score = min(1.0, blur_raw / max(min_blur_score * 2.0, 1.0))
    brightness_score = max(0.0, 1.0 - abs(brightness - 127.5) / 127.5)
    contrast_score = min(1.0, contrast_raw / max(min_contrast * 2.0, 1.0))
    warnings: list[str] = []
    if width < min_dimension or height < min_dimension:
        warnings.append(f"Image dimensions are below the recommended {min_dimension} pixel minimum.")
    if blur_raw < min_blur_score:
        warnings.append("The image appears soft or out of focus.")
    if brightness < min_brightness:
        warnings.append("The image is very dark.")
    elif brightness > max_brightness:
        warnings.append("The image is very bright or overexposed.")
    if contrast_raw < min_contrast:
        warnings.append("The image has low contrast and limited visible detail.")
    usable = not warnings
    quality = max(0.0, min(1.0, 0.40 * blur_score + 0.30 * brightness_score + 0.30 * contrast_score))
    action = "Retake the photograph with steady focus and even daylight, keeping the infrastructure close and unobstructed." if warnings else None
    return ImageQualityResult(True, usable, round(quality, 4), round(blur_score, 4), round(brightness_score, 4), round(contrast_score, 4), width, height, warnings, action)
