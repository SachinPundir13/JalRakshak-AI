from pydantic import BaseModel


class ImageQualityRead(BaseModel):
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
