from functools import lru_cache
from pathlib import Path
from urllib.parse import urlparse

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from ai.inspection.taxonomy import LEGACY_MODEL_LABELS, supported_category_ids


class Settings(BaseSettings):
    app_name: str = "JalRakshak AI API"
    environment: str = "development"
    api_v1_prefix: str = "/api/v1"
    database_url: str = "postgresql+psycopg://jalrakshak:change-me@localhost:5432/jalrakshak"
    jwt_secret_key: str = "development-only-change-this-secret-before-deploying"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7
    auth_login_ip_limit: int = 30
    auth_login_email_limit: int = 8
    auth_login_window_seconds: int = 900
    auth_registration_ip_limit: int = 30
    auth_registration_email_limit: int = 5
    auth_registration_window_seconds: int = 3600
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    upload_dir: str = "./uploads"
    dataset_storage_dir: str = "./dataset_storage"
    max_upload_size_bytes: int = 10 * 1024 * 1024
    dataset_import_max_archive_bytes: int = 100 * 1024 * 1024
    dataset_import_max_uncompressed_bytes: int = 500 * 1024 * 1024
    dataset_import_max_entries: int = 2001
    dataset_import_max_images: int = 1000
    dataset_import_max_file_bytes: int = 10 * 1024 * 1024
    dataset_import_max_metadata_bytes: int = 5 * 1024 * 1024
    dataset_import_max_compression_ratio: int = 100
    dataset_import_rate_limit: int = 10
    dataset_import_rate_window_seconds: int = 3600
    upload_image_max_dimension: int = 8000
    upload_image_max_pixels: int = 30_000_000
    default_jurisdiction: str = "Delhi"
    vision_model_path: str | None = None
    vision_model_labels: list[str] = supported_category_ids()
    vision_model_version: str | None = None
    vision_model_approved: bool = False
    vision_model_approved_sha256: str | None = None
    vision_model_approval_reference: str | None = None
    vision_model_registry_path: str | None = None
    vision_model_registry_id: str | None = None
    vision_confidence_threshold: float = 0.55
    vision_image_max_dimension: int = 8000
    vision_image_max_pixels: int = 30_000_000
    vision_quality_min_blur_score: float = 80.0
    vision_quality_min_brightness: float = 25.0
    vision_quality_max_brightness: float = 230.0
    vision_quality_min_contrast: float = 20.0
    vision_quality_min_dimension: int = 64

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @field_validator("cors_origins", mode="before")
    @classmethod
    def split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("vision_model_labels", mode="before")
    @classmethod
    def split_vision_labels(cls, value: object) -> object:
        if isinstance(value, str):
            import json
            try:
                parsed = json.loads(value)
                if isinstance(parsed, list):
                    return parsed
            except json.JSONDecodeError:
                pass
            return [label.strip() for label in value.split(",") if label.strip()]
        return value

    @field_validator("vision_model_labels")
    @classmethod
    def normalize_vision_labels(cls, value: list[str]) -> list[str]:
        normalized = [LEGACY_MODEL_LABELS.get(label, label) for label in value]
        if len(normalized) != len(set(normalized)):
            raise ValueError("VISION_MODEL_LABELS contains duplicate taxonomy categories")
        return normalized

    @field_validator("vision_confidence_threshold")
    @classmethod
    def valid_vision_threshold(cls, value: float) -> float:
        if not 0 <= value <= 1:
            raise ValueError("VISION_CONFIDENCE_THRESHOLD must be between 0 and 1")
        return value

    @model_validator(mode="after")
    def validate_production_secrets(self):
        if self.environment.strip().lower() in {"production", "prod", "staging", "stage"}:
            if len(self.jwt_secret_key) < 32 or len(set(self.jwt_secret_key)) < 16 or self.jwt_secret_key == "development-only-change-this-secret-before-deploying":
                raise ValueError("Set JWT_SECRET_KEY to a unique random value of at least 32 characters in production")
            parsed_origins = [urlparse(origin) for origin in self.cors_origins]
            if "*" in self.cors_origins or not self.cors_origins or any(origin.scheme != "https" or not origin.netloc or origin.path not in ("", "/") or origin.query or origin.fragment or origin.username or origin.password for origin in parsed_origins):
                raise ValueError("Production CORS_ORIGINS must contain explicit HTTPS origins; wildcard origins are not allowed")
            if not Path(self.upload_dir).is_absolute():
                raise ValueError("Production UPLOAD_DIR must be an absolute private storage path")
            if not Path(self.dataset_storage_dir).is_absolute():
                raise ValueError("Production DATASET_STORAGE_DIR must be an absolute private storage path")
            database_scheme = urlparse(self.database_url).scheme
            if not database_scheme.startswith("postgresql") or "change-me" in self.database_url.casefold():
                raise ValueError("Production DATABASE_URL must use PostgreSQL and must not contain the example password")
        if min(self.auth_login_ip_limit, self.auth_login_email_limit, self.auth_registration_ip_limit, self.auth_registration_email_limit) < 1:
            raise ValueError("Authentication rate limits must be positive")
        if min(self.auth_login_window_seconds, self.auth_registration_window_seconds) < 1:
            raise ValueError("Authentication rate-limit windows must be positive")
        if min(self.max_upload_size_bytes, self.dataset_import_max_archive_bytes,
               self.dataset_import_max_uncompressed_bytes, self.dataset_import_max_entries,
               self.dataset_import_max_images, self.dataset_import_max_file_bytes,
               self.dataset_import_max_metadata_bytes, self.dataset_import_max_compression_ratio,
               self.dataset_import_rate_limit, self.dataset_import_rate_window_seconds,
               self.upload_image_max_dimension, self.upload_image_max_pixels) < 1:
            raise ValueError("Upload size and image dimension limits must be positive")
        if not set(self.vision_model_labels).issubset(set(supported_category_ids())) or not self.vision_model_labels:
            raise ValueError("VISION_MODEL_LABELS must be non-empty registered taxonomy identifiers")
        if bool(self.vision_model_registry_path) != bool(self.vision_model_registry_id):
            raise ValueError("VISION_MODEL_REGISTRY_PATH and VISION_MODEL_REGISTRY_ID must be configured together")
        if self.vision_quality_min_blur_score <= 0 or self.vision_quality_min_contrast <= 0 or self.vision_quality_min_dimension < 1 or not 0 <= self.vision_quality_min_brightness < self.vision_quality_max_brightness <= 255:
            raise ValueError("Image quality thresholds are invalid")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
