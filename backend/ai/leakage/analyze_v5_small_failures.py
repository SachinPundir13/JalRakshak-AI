"""Descriptive-only v5 test small-leak error audit; never changes a model."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from ai.leakage.synthetic_scada_v5 import v5_temporal_features


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--experiment", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    root = args.experiment
    arrays = np.load(root / "synthetic_windows.npz")
    manifest = pd.read_csv(root / "scenario_split_manifest.csv").set_index("scenario_id")
    artifact = joblib.load(root / "selected_model.joblib")
    groups, split = arrays["groups"], arrays["sample_split"]
    test_ids = {str(g) for g, s in zip(groups, split) if s == "test"}
    small_ids = {str(sid) for sid, row in manifest.iterrows()
                 if sid in test_ids and row.scenario_class == "leak" and row.severity == "small"}
    ix = np.flatnonzero(np.isin(groups, list(small_ids)))
    features, names = v5_temporal_features(arrays["X_sequence"][ix], arrays["X_prior_baseline"][ix])
    scores = artifact["model"].predict_proba(features)[:, 1]
    threshold = float(artifact["threshold"])
    labels, starts = arrays["y"][ix], arrays["window_start_steps"][ix]
    rows = []
    for sid in sorted(small_ids):
        local = np.flatnonzero(groups[ix] == sid)
        positive_local = local[labels[local] == 1]
        hits = positive_local[scores[positive_local] >= threshold]
        row = manifest.loc[sid]
        signal = arrays["X_sequence"][ix[positive_local]]
        baseline = arrays["X_prior_baseline"][ix[positive_local]]
        current = np.nanmedian(signal, axis=(0, 1))
        prior = np.nanmedian(baseline, axis=(0, 1))
        delta = current - prior
        delay = None if not len(hits) else max(0.0, (starts[hits[0]] + 24 - row.event_step) * 300 / 3600)
        rows.append({"scenario_id": sid, "detected": bool(len(hits)), "edge": str(row.leak_edges),
                     "mode": str(row.leak_mode), "sensor_failure_count": int(row.sensor_failure_count),
                     "pump_disturbance": bool(row.pump_disturbance_included), "detection_delay_hours": delay,
                     "median_pressure_delta_m": float(np.nanmean(delta[:7])),
                     "largest_pressure_drop_m": float(np.nanmax(-delta[:7])),
                     "median_flow_delta_m3s": float(np.nanmean(delta[7:])),
                     "largest_flow_increase_m3s": float(np.nanmax(delta[7:]))})
    detected = [r for r in rows if r["detected"]]
    missed = [r for r in rows if not r["detected"]]
    def medians(items: list[dict]) -> dict[str, float | None]:
        return {key: (float(np.nanmedian([r[key] for r in items])) if items else None)
                for key in ("median_pressure_delta_m", "largest_pressure_drop_m",
                            "median_flow_delta_m3s", "largest_flow_increase_m3s")}
    location_summary = {}
    for edge in sorted({r["edge"] for r in rows}):
        subset = [r for r in rows if r["edge"] == edge]
        location_summary[edge] = {"events": len(subset), "detected": sum(r["detected"] for r in subset)}
    result = {"dataset_kind": "synthetic_simulation_only", "source_run": str(root),
              "analysis_split": "test; descriptive failure analysis only; no fitting or threshold selection",
              "model_threshold": threshold, "small_leak_test_events": len(rows),
              "detected": len(detected), "missed": len(missed),
              "detected_signal_medians": medians(detected), "missed_signal_medians": medians(missed),
              "by_location": location_summary,
              "by_mode": {mode: {"events": sum(r["mode"] == mode for r in rows),
                                 "detected": sum(r["mode"] == mode and r["detected"] for r in rows)}
                          for mode in ("sudden", "gradual")},
              "events": rows,
              "missing_v5_metadata": ["leak hole diameters", "pipe lengths/diameters/roughness", "terminal demand traces",
                                      "per-sensor noise realizations", "raw clean hydraulic channels"],
              "cannot_infer": ["whether a missed event had a smaller hole within its severity band",
                               "causal effect of leak location or pipe characteristics",
                               "real-world sensor detectability"],
              "feature_names_used_for_predictions": names}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf-8")
    print(json.dumps({k: result[k] for k in ("small_leak_test_events", "detected", "missed", "by_location", "by_mode", "detected_signal_medians", "missed_signal_medians")}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
