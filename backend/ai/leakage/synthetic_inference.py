"""Offline inference adapter for synthetic-only sensor-window experiments.

Intentionally not imported by FastAPI. This research adapter must not be used on
real utility measurements or registered as an application inference engine.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import torch

from ai.leakage.synthetic_benchmark import _CNN, _LSTM, window_features
from ai.leakage.synthetic_scada import SENSOR_NAMES, augment_network_signals


class SyntheticLeakageDetector:
    """Load one research artifact and score a single two-hour sensor window."""

    def __init__(self, experiment_dir: Path) -> None:
        self.experiment_dir = experiment_dir
        self.metadata = json.loads((experiment_dir / "evaluation_results.json").read_text(encoding="utf-8"))
        if self.metadata.get("dataset_kind") != "synthetic_simulation_only" or not self.metadata.get("not_real_scada"):
            raise ValueError("Refusing to load an artifact without explicit synthetic-only metadata")
        artifact = self.metadata["model_artifact"]
        self.family = self.metadata["selected_model_by_validation_average_precision"]
        self.threshold: float
        self.normal_reference: dict[str, Any]
        self.model: Any
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        if artifact["format"] == "joblib-pipeline":
            loaded = joblib.load(experiment_dir / artifact["path"])
            if loaded.get("model_family") != self.family:
                raise ValueError("Artifact model family does not match the evaluation metadata")
            self.model = loaded["model"]
            self.feature_names = loaded["feature_names"]
            self.threshold = float(loaded["threshold"])
            self.normal_reference = loaded["normal_sensor_reference"]
            self.kind = "classical"
        elif artifact["format"] == "pytorch-state-dict":
            checkpoint = torch.load(experiment_dir / artifact["path"], map_location="cpu", weights_only=True)
            self.model = _CNN() if self.family == "cnn" else _LSTM()
            self.model.load_state_dict(checkpoint["state_dict"])
            self.model.to(self.device).eval()
            self.normalizer = checkpoint["normalizer"]
            self.threshold = float(checkpoint["threshold"])
            self.normal_reference = checkpoint["normal_sensor_reference"]
            self.kind = "deep"
        else:
            raise ValueError("Unsupported synthetic research artifact format")

    def predict_window(self, sensor_window: np.ndarray, *, window_end_at: str) -> dict[str, Any]:
        window = np.asarray(sensor_window, dtype=np.float32)
        if window.ndim != 2 or window.shape[1] != len(SENSOR_NAMES) or window.shape[0] != 24:
            raise ValueError("Expected 24 five-minute readings across the 12 named sensors")
        if not np.isfinite(window).any(axis=0).all():
            raise ValueError("Every sensor channel needs at least one finite reading in the window")
        try:
            observed = datetime.fromisoformat(window_end_at.replace("Z", "+00:00"))
        except (TypeError, ValueError) as exc:
            raise ValueError("window_end_at must be an ISO-8601 timestamp") from exc
        if observed.tzinfo is None:
            raise ValueError("window_end_at must include a timezone")

        if self.kind == "classical":
            features, _ = window_features(window[None, ...])
            score = float(self.model.predict_proba(features)[:, 1][0])
        else:
            means = np.asarray(self.normalizer["mean"], dtype=np.float32)
            stds = np.asarray(self.normalizer["std"], dtype=np.float32)
            augmented = augment_network_signals(window)
            missing = ~np.isfinite(augmented)
            filled = np.where(missing, means[None, :], augmented)
            normalized = np.clip((filled - means[None, :]) / stds[None, :], -10, 10)
            input_tensor = np.concatenate([normalized, missing.astype(np.float32)], axis=1)[None, ...]
            with torch.no_grad():
                score = float(torch.sigmoid(self.model(torch.from_numpy(input_tensor).to(self.device))).cpu().item())

        ref_median = np.asarray(self.normal_reference["median"], dtype=float)
        ref_mad = np.asarray(self.normal_reference["mad"], dtype=float)
        sensor_median = np.nanmedian(window, axis=0)
        robust_z = np.abs(sensor_median - ref_median) / (1.4826 * ref_mad)
        ranked = np.argsort(np.nan_to_num(robust_z, nan=0.0))[::-1][:3]
        contributors = [{
            "sensor": SENSOR_NAMES[int(i)],
            "window_median": float(sensor_median[i]),
            "training_normal_median": float(ref_median[i]),
            "absolute_robust_deviation": float(robust_z[i]),
        } for i in ranked if np.isfinite(sensor_median[i])]
        return {
            "status": "synthetic_research_only",
            "dataset_kind": "synthetic_simulation_only",
            "model_family": self.family,
            "leakage_detected": bool(score >= self.threshold),
            "anomaly_score": score,
            "score_is_calibrated_probability": False,
            "decision_threshold": self.threshold,
            "severity_estimate": None,
            "contributing_sensor_measurements": contributors,
            "explanation": "Top channels are ranked by absolute robust deviation from this model's synthetic clean-training-window reference; this is a diagnostic association, not causal evidence.",
            "window_end_at": observed.astimezone(timezone.utc).isoformat(),
            "model_activated_in_application": False,
        }
