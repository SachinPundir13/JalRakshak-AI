"""Group-preserving, validation-only sensor permutation analysis."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import torch
from sklearn.metrics import average_precision_score

from ai.leakage.synthetic_inference import SyntheticLeakageDetector
from ai.leakage.synthetic_scada import SENSOR_NAMES
from ai.leakage.synthetic_benchmark import _score_deep, window_features


def analyze(experiment_dir: Path) -> dict:
    result = json.loads((experiment_dir / "evaluation_results.json").read_text(encoding="utf-8"))
    arrays = np.load(experiment_dir / "synthetic_windows.npz")
    x, y, groups, starts, split = (arrays[name] for name in
                                    ("X_sequence", "y", "groups", "window_start_steps", "sample_split"))
    keep = split == "validation"
    x_val, y_val, groups_val, starts_val = x[keep], y[keep], groups[keep], starts[keep]
    detector = SyntheticLeakageDetector(experiment_dir)
    if detector.kind == "classical":
        score = lambda values: detector.model.predict_proba(window_features(values)[0])[:, 1]
    else:
        checkpoint = torch.load(experiment_dir / result["model_artifact"]["path"], map_location="cpu", weights_only=True)
        means = np.asarray(checkpoint["normalizer"]["mean"], dtype=np.float32)
        stds = np.asarray(checkpoint["normalizer"]["std"], dtype=np.float32)

        def score(values: np.ndarray) -> np.ndarray:
            from ai.leakage.synthetic_scada import augment_network_signals
            augmented = augment_network_signals(values)
            missing = ~np.isfinite(augmented)
            filled = np.where(missing, means[None, None, :], augmented)
            normalized = np.clip((filled - means[None, None, :]) / stds[None, None, :], -10, 10)
            inputs = np.concatenate([normalized, missing.astype(np.float32)], axis=2).astype(np.float32)
            return _score_deep(detector.model, inputs, device=detector.device)

    baseline_score = np.asarray(score(x_val), dtype=float)
    baseline_ap = float(average_precision_score(y_val, baseline_score))
    unique_groups = np.unique(groups_val)
    order = np.random.default_rng(3107).permutation(len(unique_groups))
    donor_for = {str(group): str(unique_groups[int(order[i])]) for i, group in enumerate(unique_groups)}
    indices_by_group = {
        str(group): np.flatnonzero(groups_val == group)[np.argsort(starts_val[groups_val == group])]
        for group in unique_groups
    }
    impacts = {}
    for channel, name in enumerate(SENSOR_NAMES):
        permuted = x_val.copy()
        for group in unique_groups:
            target_indices = indices_by_group[str(group)]
            donor_indices = indices_by_group[donor_for[str(group)]]
            permuted[target_indices, :, channel] = x_val[donor_indices, :, channel]
        ap = float(average_precision_score(y_val, score(permuted)))
        impacts[name] = {"permuted_validation_ap": ap, "ap_decrease": baseline_ap - ap}
    payload = {
        "dataset_kind": "synthetic_simulation_only",
        "model_family": detector.family,
        "split": "validation_only",
        "permutation_unit": "whole scenario; all windows move together for each sensor channel",
        "baseline_validation_ap": baseline_ap,
        "sensor_importance": dict(sorted(impacts.items(), key=lambda item: item[1]["ap_decrease"], reverse=True)),
        "not_causal": True,
    }
    (experiment_dir / "validation_sensor_importance.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--experiment", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(analyze(args.experiment), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
