"""Controlled v5 synthetic leakage benchmark (never imports app inference)."""
from __future__ import annotations

import argparse
import json
import platform
import time
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import GradientBoostingClassifier, HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (accuracy_score, average_precision_score, balanced_accuracy_score,
                             confusion_matrix, f1_score, precision_score, recall_score, roc_auc_score)
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from ai.leakage.synthetic_scada_v5 import V5Config, generate_v5, v5_temporal_features, _baseline_features
from ai.leakage.synthetic_benchmark import window_features

SEED = 20261205
TARGET_FPR = 0.05


def metrics(y: np.ndarray, scores: np.ndarray, threshold: float) -> dict[str, Any]:
    pred = scores >= threshold
    tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0, 1]).ravel()
    return {"n_windows": int(len(y)), "positive_windows": int(y.sum()),
            "accuracy": float(accuracy_score(y, pred)),
            "precision": float(precision_score(y, pred, zero_division=0)),
            "recall": float(recall_score(y, pred, zero_division=0)),
            "f1": float(f1_score(y, pred, zero_division=0)),
            "roc_auc": float(roc_auc_score(y, scores)) if len(np.unique(y)) == 2 else None,
            "pr_auc_average_precision": float(average_precision_score(y, scores)) if y.sum() else None,
            "balanced_accuracy": float(balanced_accuracy_score(y, pred)),
            "confusion_matrix_tn_fp_fn_tp": [[int(tn), int(fp)], [int(fn), int(tp)]],
            "false_positive_rate": float(fp / (fp + tn)) if tn + fp else None,
            "threshold": float(threshold)}


def threshold_from_validation(scores: np.ndarray, y: np.ndarray) -> float:
    clean = scores[y == 0]
    if len(clean) < 20: raise ValueError("validation requires at least 20 clean windows")
    return float(np.quantile(clean, 1 - TARGET_FPR, method="higher"))


def _models() -> dict[str, Any]:
    return {
        "logistic_regression": LogisticRegression(class_weight="balanced", max_iter=600, C=0.2, random_state=SEED),
        "random_forest": RandomForestClassifier(n_estimators=240, max_depth=12, min_samples_leaf=4,
                                                  class_weight="balanced_subsample", n_jobs=-1, random_state=SEED),
        "gradient_boosting": GradientBoostingClassifier(n_estimators=160, learning_rate=0.04, max_depth=2,
                                                          min_samples_leaf=5, random_state=SEED),
        "hist_gradient_boosting": HistGradientBoostingClassifier(max_iter=160, learning_rate=0.06,
                                                                  max_leaf_nodes=15, l2_regularization=1.0,
                                                                  class_weight="balanced", random_state=SEED),
    }


def _fit_score(estimator: Any, x_train: np.ndarray, y_train: np.ndarray,
               x_val: np.ndarray, x_test: np.ndarray) -> tuple[Any, np.ndarray, np.ndarray]:
    model = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), estimator)
    fit_kwargs = {}
    if isinstance(estimator, GradientBoostingClassifier):
        counts = np.bincount(y_train.astype(int), minlength=2)
        weights = len(y_train) / (2 * np.maximum(counts, 1))
        fit_kwargs["gradientboostingclassifier__sample_weight"] = weights[y_train.astype(int)]
    model.fit(x_train, y_train, **fit_kwargs)
    return model, model.predict_proba(x_val)[:, 1], model.predict_proba(x_test)[:, 1]


def _threshold_rule(windows: np.ndarray, baselines: np.ndarray) -> np.ndarray:
    current = np.nanmedian(windows, axis=1)
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        reference = np.nanmedian(baselines, axis=1)
        mad = np.nanmedian(np.abs(baselines - reference[:, None, :]), axis=1)
    scale = np.maximum(mad * 1.4826, 1e-5)
    z = (current - reference) / scale
    z = np.nan_to_num(z, nan=0.0, posinf=0.0, neginf=0.0)
    pressure_drop = np.max(-z[:, :7], axis=1)
    flow_rise = np.max(z[:, 7:], axis=1)
    return np.maximum(pressure_drop, flow_rise)


def _scenario_events(scores: np.ndarray, threshold: float, y: np.ndarray, groups: np.ndarray,
                     starts: np.ndarray, rows: list[dict[str, Any]], config: V5Config) -> dict[str, Any]:
    pred = scores >= threshold
    by_id = {r["scenario_id"]: r for r in rows}
    events = []
    normal = []
    for group in np.unique(groups):
        row = by_id[str(group)]
        mask = groups == group
        if row["scenario_class"] == "normal":
            normal.append(bool(np.any(pred[mask])))
            continue
        pos = np.flatnonzero(mask & (y == 1))
        hits = pos[pred[pos]]
        delay = None if not len(hits) else max(0.0, (starts[hits[0]] + config.window_steps - row["event_step"]) * config.sample_seconds / 3600)
        events.append({"scenario_id": str(group), "severity": row["severity"], "mode": row["leak_mode"],
                       "detected": bool(len(hits)), "delay_hours": delay})
    by_severity = {}
    for sev in ("small", "medium", "large"):
        subset = [e for e in events if e["severity"] == sev]
        delays = [e["delay_hours"] for e in subset if e["detected"]]
        by_severity[sev] = {"events": len(subset), "detected": sum(e["detected"] for e in subset),
                            "event_recall": float(np.mean([e["detected"] for e in subset])) if subset else None,
                            "median_detection_delay_hours_detected": float(np.median(delays)) if delays else None}
    return {"test_events": len(events), "detected_events": sum(e["detected"] for e in events),
            "event_recall": float(np.mean([e["detected"] for e in events])) if events else None,
            "median_detection_delay_hours_detected": float(np.median([e["delay_hours"] for e in events if e["detected"]])) if any(e["detected"] for e in events) else None,
            "normal_scenarios": len(normal), "false_alarm_scenarios": int(sum(normal)),
            "normal_scenario_false_alarm_rate": float(np.mean(normal)) if normal else None,
            "by_severity": by_severity, "events": events}


def _bootstrap_ci(y: np.ndarray, scores: np.ndarray, threshold: float, groups: np.ndarray,
                  replicates: int = 400) -> dict[str, Any]:
    """Cluster bootstrap whole test scenarios, retaining all their windows."""
    rng = np.random.default_rng(SEED + 11)
    unique = np.unique(groups)
    indices_by_group = {g: np.flatnonzero(groups == g) for g in unique}
    samples: dict[str, list[float]] = {k: [] for k in ("roc_auc", "pr_auc_average_precision", "precision", "recall", "f1", "false_positive_rate")}
    for _ in range(replicates):
        chosen = rng.choice(unique, size=len(unique), replace=True)
        ix = np.concatenate([indices_by_group[g] for g in chosen])
        yy, ss = y[ix], scores[ix]
        if np.unique(yy).size < 2: continue
        mm = metrics(yy, ss, threshold)
        for key in samples:
            if mm[key] is not None and np.isfinite(mm[key]): samples[key].append(mm[key])
    return {key: {"lower_95": float(np.quantile(values, .025)), "upper_95": float(np.quantile(values, .975)),
                  "valid_cluster_bootstraps": len(values)} for key, values in samples.items() if values}


def run(config: V5Config, output: Path) -> dict[str, Any]:
    if output.exists() and any(output.iterdir()): raise FileExistsError(f"Refusing to overwrite non-empty: {output}")
    started = time.time()
    data = generate_v5(config)
    x, b, y = data["X_sequence"], data["X_prior_baseline"], data["y"]
    groups, starts = data["groups"], data["window_start_steps"]
    split_for = data["scenario_splits"]
    split = np.asarray([split_for[g] for g in groups])
    groupsets = {s: set(groups[split == s]) for s in ("train", "validation", "test")}
    assert not (groupsets["train"] & groupsets["validation"] or groupsets["train"] & groupsets["test"] or groupsets["validation"] & groupsets["test"])
    ix = {s: np.flatnonzero(split == s) for s in ("train", "validation", "test")}
    # Paired ablation: same v5 samples/splits, same model family/hyperparameters;
    # only causal baseline-delta features differ between feature sets.
    x_v4_style, names_legacy = _baseline_features(x)
    x_v5, names_v5 = v5_temporal_features(x, b)
    comparisons: dict[str, Any] = {}
    fitted: dict[str, Any] = {}
    ytr, yv, yt = y[ix["train"]], y[ix["validation"]], y[ix["test"]]
    for feature_name, matrix, feature_names in (("v4_window_features", x_v4_style, names_legacy),
                                                  ("v5_causal_baseline_features", x_v5, names_v5)):
        train, val, test = matrix[ix["train"]], matrix[ix["validation"]], matrix[ix["test"]]
        for model_name, estimator in _models().items():
            model, sv, st = _fit_score(estimator, train, ytr, val, test)
            threshold = threshold_from_validation(sv, yv)
            key = f"{feature_name}__{model_name}"
            comparisons[key] = {"feature_set": feature_name, "model": model_name,
                                "feature_count": len(feature_names), "validation": metrics(yv, sv, threshold),
                                "test": metrics(yt, st, threshold), "threshold": threshold,
                                "threshold_calibration": "validation clean windows at empirical 95th percentile",
                                "test_slices": _scenario_events(st, threshold, yt, groups[ix["test"]], starts[ix["test"]],
                                    [r for r in data["scenario_rows"] if r["scenario_id"] in groupsets["test"]], config),
                                "test_cluster_bootstrap_95ci": _bootstrap_ci(yt, st, threshold, groups[ix["test"]])}
            fitted[key] = model
    # Validation-only physics rule, calibrated with the exact same false-alarm policy.
    rule = _threshold_rule(x[ix["validation"]], b[ix["validation"]])
    rule_threshold = threshold_from_validation(rule, yv)
    rule_test = _threshold_rule(x[ix["test"]], b[ix["test"]])
    comparisons["v5_pressure_flow_rule"] = {"feature_set": "causal baseline sensor deltas", "model": "max standardized pressure drop or flow rise",
        "validation": metrics(yv, rule, rule_threshold), "test": metrics(yt, rule_test, rule_threshold), "threshold": rule_threshold,
        "threshold_calibration": "validation clean windows at empirical 95th percentile",
        "test_slices": _scenario_events(rule_test, rule_threshold, yt, groups[ix["test"]], starts[ix["test"]],
            [r for r in data["scenario_rows"] if r["scenario_id"] in groupsets["test"]], config),
        "test_cluster_bootstrap_95ci": _bootstrap_ci(yt, rule_test, rule_threshold, groups[ix["test"]])}
    # Selection on validation AP only, among learned candidates and the physical rule.
    selected_key = max(comparisons, key=lambda k: comparisons[k]["validation"]["pr_auc_average_precision"])
    selected = comparisons[selected_key]
    output.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([{**r, "split": split_for[r["scenario_id"]]} for r in data["scenario_rows"]]).to_csv(output / "scenario_split_manifest.csv", index=False)
    np.savez_compressed(output / "synthetic_windows.npz", X_sequence=x, X_prior_baseline=b, y=y, groups=groups,
                        window_start_steps=starts, sample_split=split)
    (output / "generation_config.json").write_text(json.dumps(data["config"], indent=2), encoding="utf-8")
    selected_model = fitted.get(selected_key)
    if selected_model is not None:
        joblib.dump({"model": selected_model, "selected_key": selected_key,
                     "feature_names": names_v5 if "v5_causal" in selected_key else names_legacy,
                     "threshold": selected["threshold"], "synthetic_only": True}, output / "selected_model.joblib")
    else:
        (output / "selected_rule.json").write_text(json.dumps({"name": selected_key,
            "definition": "maximum of robust pressure-drop and flow-rise z scores versus prior six hours",
            "threshold": selected["threshold"], "synthetic_only": True}, indent=2), encoding="utf-8")
    result = {"dataset_kind": "synthetic_simulation_only", "not_real_scada": True,
              "seed": config.seed, "generated_scenarios": len(data["scenario_rows"]), "windows": len(y),
              "positive_windows": int(y.sum()), "split_scenarios": {k: len(v) for k, v in groupsets.items()},
              "split_scenario_overlap": False, "feature_ablation_is_paired_on_same_scenarios": True,
              "models": comparisons, "selected_by_validation_average_precision": selected_key,
              "selected_test_metrics": selected["test"], "selected_event_metrics": selected["test_slices"],
              "selected_test_cluster_bootstrap_95ci": selected["test_cluster_bootstrap_95ci"],
              "legacy_v4_frozen_reference": {"run": "synthetic-leakage-004", "selected": "gradient_boosting",
                    "roc_auc": 0.5259, "pr_auc": 0.2840, "recall": 0.1413,
                    "comparison_note": "Context only: different generator/test sample, so not a controlled comparison."},
              "training_config": {"seed": SEED, "threshold_target_fpr": TARGET_FPR,
                    "selection_metric": "validation average precision", "test_used_for_selection": False,
                    "bootstrap_unit": "whole test scenario clusters", "bootstrap_replicates": 400,
                    "elapsed_seconds": round(time.time() - started, 2)},
              "environment": {"python": platform.python_version(), "scikit_learn": sklearn.__version__,
                    "numpy": np.__version__, "pandas": pd.__version__}}
    (output / "evaluation_results.json").write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf-8")
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--scenarios", type=int, default=600)
    parser.add_argument("--seed", type=int, default=V5Config.seed)
    args = parser.parse_args()
    result = run(V5Config(scenarios=args.scenarios, seed=args.seed), args.out)
    print(json.dumps({"selected": result["selected_by_validation_average_precision"],
                      "test": result["selected_test_metrics"], "output": str(args.out)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
