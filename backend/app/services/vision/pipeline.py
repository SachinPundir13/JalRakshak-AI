from __future__ import annotations

import io
import hashlib
import hmac
import logging
import re
import threading
import uuid
import warnings
from dataclasses import dataclass
from pathlib import Path

from fastapi import HTTPException

from ai.inspection.inference.base import EnginePrediction, InspectionEngine, ModelMetadata
from ai.inspection.inference.demo import DemoInspectionEngine
from ai.inspection.inference.registry import load_approved_candidate
from ai.inspection.taxonomy import BY_ID, supported_category_ids
from app.core.config import settings
from app.schemas.vision import VisionResult

logger = logging.getLogger(__name__)

ALLOWED_MIME = {"image/jpeg", "image/png", "image/webp"}
SIGNATURES = {"image/jpeg": (b"\xff\xd8\xff",), "image/png": (b"\x89PNG\r\n\x1a\n",), "image/webp": (b"RIFF",)}
TARGET_CATEGORIES = set(supported_category_ids())


@dataclass(frozen=True)
class PreparedImage:
    tensor: object | None
    width: int
    height: int


class VisionPipeline(InspectionEngine):
    """Image classifier adapter. Expects a TorchScript model returning one logits row.

    The adapter never substitutes heuristic/mock labels for missing model inference.
    """

    def __init__(self) -> None:
        self._load_lock = threading.Lock()
        self._model = None
        self._torch = None
        self._model_error: str | None = None
        self._model_name: str | None = None

    @property
    def configured(self) -> bool:
        return bool(settings.vision_model_path)

    def get_model_info(self) -> ModelMetadata:
        available = self._load_model() if self.configured else False
        return ModelMetadata(
            model_type="torchscript_classifier" if available else "demo",
            model_name=self._model_name if available else None,
            model_version=settings.vision_model_version if available else None,
            trained_model_available=available,
        )

    def get_supported_categories(self) -> list[str]:
        return list(settings.vision_model_labels)

    def inspect(self, image: bytes, content_type: str | None) -> EnginePrediction:
        result = self.analyze(image, content_type)
        return EnginePrediction(
            status=result.status,
            model_type=result.model_type,
            model_name=result.model_name,
            model_version=result.model_version,
            predicted_category=result.predicted_category,
            confidence=result.confidence,
            alternative_categories=result.alternative_categories,
            explanation=result.explanation,
        )

    def _load_model(self) -> bool:
        if self._model is not None:
            return True
        if not self.configured:
            self._model_error = "VISION_MODEL_PATH is not configured."
            return False
        with self._load_lock:
            if self._model is not None:
                return True
            model_path = Path(settings.vision_model_path or "")
            if not model_path.is_file():
                self._model_error = "Configured model file is unavailable."
                return False
            if not settings.vision_model_approved or not settings.vision_model_approval_reference:
                self._model_error = "Configured model has no explicit review approval."
                return False
            if not settings.vision_model_registry_path or not settings.vision_model_registry_id:
                self._model_error = "Configured model is not linked to an evaluated model registry candidate."
                return False
            expected_digest = settings.vision_model_approved_sha256 or ""
            if not re.fullmatch(r"[a-fA-F0-9]{64}", expected_digest):
                self._model_error = "Approved model SHA-256 is missing or invalid."
                return False
            digest = hashlib.sha256()
            with model_path.open("rb") as model_file:
                for chunk in iter(lambda: model_file.read(1024 * 1024), b""):
                    digest.update(chunk)
            actual_digest = digest.hexdigest()
            if not hmac.compare_digest(actual_digest, expected_digest.lower()):
                self._model_error = "Configured model artifact does not match the approved SHA-256."
                return False
            if not settings.vision_model_labels or not set(settings.vision_model_labels).issubset(TARGET_CATEGORIES):
                self._model_error = "Configured model labels must match the supported infrastructure categories."
                return False
            try:
                candidate = load_approved_candidate(
                    registry_path=settings.vision_model_registry_path,
                    model_id=settings.vision_model_registry_id,
                    artifact_path=model_path,
                    artifact_sha256=actual_digest,
                    model_version=settings.vision_model_version,
                    labels=settings.vision_model_labels,
                    approval_reference=settings.vision_model_approval_reference or "",
                )
            except ValueError as exc:
                self._model_error = str(exc)
                return False
            try:
                import torch

                model = torch.jit.load(str(model_path), map_location="cpu")
                model.eval()
                self._torch = torch
                self._model = model
                self._model_name = str(candidate.get("name") or model_path.stem)
                self._model_error = None
                return True
            except ImportError:
                self._model_error = "PyTorch is not installed. Install backend/requirements-vision.txt to enable inference."
            except Exception as exc:  # model load errors must not crash API startup
                self._model_error = f"Configured TorchScript model could not be loaded ({type(exc).__name__})."
            return False

    def validate_and_preprocess(self, content: bytes, content_type: str | None) -> PreparedImage:
        if content_type not in ALLOWED_MIME:
            raise HTTPException(status_code=415, detail="Only JPEG, PNG, and WebP photographs are supported")
        if not content or not any(content.startswith(prefix) for prefix in SIGNATURES[content_type]):
            raise HTTPException(status_code=415, detail="File signature does not match the declared image type")
        if content_type == "image/webp" and content[8:12] != b"WEBP":
            raise HTTPException(status_code=415, detail="Invalid WebP image signature")
        validated_width = 0
        validated_height = 0
        try:
            from PIL import Image

            with warnings.catch_warnings():
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                with Image.open(io.BytesIO(content)) as header:
                    validated_width, validated_height = header.size
                    if validated_width < 32 or validated_height < 32:
                        raise HTTPException(status_code=422, detail="Image must be at least 32 by 32 pixels")
                    if validated_width > settings.vision_image_max_dimension or validated_height > settings.vision_image_max_dimension or validated_width * validated_height > settings.vision_image_max_pixels:
                        raise HTTPException(status_code=413, detail="Image dimensions exceed the configured processing limits")
                    header.verify()
        except HTTPException:
            raise
        except Image.DecompressionBombError:
            raise HTTPException(status_code=413, detail="Image dimensions exceed the configured processing limits") from None
        except Exception:
            raise HTTPException(status_code=422, detail="Image could not be validated") from None
        try:
            import cv2
            import numpy as np
        except ImportError:
            raise HTTPException(status_code=503, detail="OpenCV image processing is unavailable; install backend requirements") from None
        image = cv2.imdecode(np.frombuffer(content, dtype=np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            raise HTTPException(status_code=422, detail="Image could not be decoded")
        height, width = image.shape[:2]
        if width != validated_width or height != validated_height:
            # Keep the decoder result consistent with the preflight image header.
            raise HTTPException(status_code=422, detail="Decoded image dimensions do not match the validated image header")
        if width > settings.vision_image_max_dimension or height > settings.vision_image_max_dimension or width * height > settings.vision_image_max_pixels:
            raise HTTPException(status_code=413, detail="Image dimensions exceed the configured processing limits")
        # Model contract: 224x224 RGB, float [0, 1], ImageNet mean/std normalization.
        rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        resized = cv2.resize(rgb, (224, 224), interpolation=cv2.INTER_AREA)
        normalized = resized.astype(np.float32) / 255.0
        normalized = (normalized - np.array([0.485, 0.456, 0.406], dtype=np.float32)) / np.array([0.229, 0.224, 0.225], dtype=np.float32)
        tensor = None
        if self._load_model():
            tensor = self._torch.from_numpy(normalized.transpose(2, 0, 1)).unsqueeze(0).contiguous()
        return PreparedImage(tensor=tensor, width=width, height=height)

    def analyze(self, content: bytes, content_type: str | None) -> VisionResult:
        prepared = self.validate_and_preprocess(content, content_type)
        request_id = uuid.uuid4()
        if prepared.tensor is None:
            demo = DemoInspectionEngine().inspect(content, content_type)
            try:
                from ai.inspection.preprocessing.image_quality import assess_image_quality
                image_quality = assess_image_quality(content).as_dict()
            except Exception:
                image_quality = {"assessment_available": False, "is_usable": None, "quality_score": None,
                    "blur_score": None, "brightness_score": None, "contrast_score": None,
                    "image_width": prepared.width, "image_height": prepared.height,
                    "warnings": ["Image quality assessment is unavailable."], "suggested_action": None}
            return VisionResult(
                request_id=request_id,
                status="demo_mode", mode="demo", model_type=demo.model_type,
                model_name=demo.model_name, model_version=demo.model_version,
                predicted_category=demo.predicted_category, confidence=demo.confidence,
                alternative_categories=demo.alternative_categories,
                threshold=settings.vision_confidence_threshold,
                image_width=prepared.width,
                image_height=prepared.height,
                explanation=f"{demo.explanation} {self._model_error or 'No model is available.'}",
                image_quality=image_quality,
                human_review_required=False,
            )
        try:
            with self._torch.inference_mode():
                output = self._model(prepared.tensor)
            logits = output.get("logits") if isinstance(output, dict) else output
            if not self._torch.is_tensor(logits) or logits.ndim != 2 or logits.shape[0] != 1 or logits.shape[1] != len(settings.vision_model_labels):
                raise ValueError("model output must be a [1, number_of_labels] logits tensor")
            probabilities = self._torch.softmax(logits[0], dim=0)
            index = int(self._torch.argmax(probabilities).item())
            confidence = float(probabilities[index].item())
            category = settings.vision_model_labels[index]
            top_indices = self._torch.topk(probabilities, k=min(3, len(settings.vision_model_labels))).indices.tolist()
            alternatives = [{"category_id": settings.vision_model_labels[int(i)], "score": float(probabilities[int(i)].item())} for i in top_indices]
            try:
                from ai.inspection.preprocessing.image_quality import assess_image_quality
                image_quality = assess_image_quality(content).as_dict()
            except Exception:
                image_quality = {"assessment_available": False, "is_usable": None, "quality_score": None,
                    "blur_score": None, "brightness_score": None, "contrast_score": None,
                    "image_width": prepared.width, "image_height": prepared.height,
                    "warnings": ["Image quality assessment is unavailable."], "suggested_action": None}
            model_fields = {"model_type": "torchscript_classifier", "model_version": settings.vision_model_version, "alternative_categories": alternatives, "image_quality": image_quality}
            if confidence < settings.vision_confidence_threshold:
                return VisionResult(request_id=request_id, status="needs_review", mode="torchscript_classifier", model_name=self._model_name, predicted_category=None, confidence=confidence, threshold=settings.vision_confidence_threshold, image_width=prepared.width, image_height=prepared.height, human_review_required=True, explanation=f"The configured classifier's top category was {BY_ID[category].label}, but its score is below the review threshold. No category is asserted; a human should inspect this image.", **model_fields)
            return VisionResult(request_id=request_id, status="classified", mode="torchscript_classifier", model_name=self._model_name, predicted_category=category, confidence=confidence, threshold=settings.vision_confidence_threshold, image_width=prepared.width, image_height=prepared.height, human_review_required=True, explanation=f"The configured image classifier assigned the category {BY_ID[category].label}. Confidence is the model's softmax score and is not a calibrated probability.", **model_fields)
        except Exception as exc:
            logger.exception("Configured image-model inference failed")
            raise HTTPException(status_code=503, detail=f"Image model inference failed ({type(exc).__name__}); no prediction was returned") from None


vision_pipeline = VisionPipeline()
