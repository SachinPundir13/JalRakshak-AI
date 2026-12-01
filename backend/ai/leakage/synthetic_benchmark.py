"""Train and evaluate the separate synthetic SCADA leakage research prototype.

All scenario splits are assigned before windowing/model fitting and are grouped by
the full simulated network scenario. The held-out set is used once by this runner;
model selection and nominal-FPR threshold calibration use validation scenarios.
"""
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
import torch
from sklearn.ensemble import GradientBoostingClassifier, HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.metrics import (accuracy_score, average_precision_score, balanced_accuracy_score,
                             confusion_matrix, f1_score, precision_score, recall_score,
                             roc_auc_score)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from ai.leakage.synthetic_scada import (DERIVED_NAMES, GeneratorConfig, PRESSURE_COUNT, SENSOR_NAMES,
                                        augment_network_signals, generate_dataset)

SEED = 20261130
TARGET_VALIDATION_FPR = 0.05
MODEL_CONFIG: dict[str, Any] = {
    "random_forest": {"n_estimators": 240, "max_depth": 12, "min_samples_leaf": 3,
                      "class_weight": "balanced_subsample", "n_jobs": -1, "random_state": SEED},
    "gradient_boosting": {"n_estimators": 160, "learning_rate": 0.04, "max_depth": 2,
                          "min_samples_leaf": 5, "random_state": SEED},
    "hist_gradient_boosting": {"max_iter": 160, "learning_rate": 0.06, "max_leaf_nodes": 15,
                               "l2_regularization": 1.0, "random_state": SEED},
    "xgboost": {"n_estimators": 220, "max_depth": 3, "learning_rate": 0.04, "subsample": 0.85,
                "colsample_bytree": 0.9, "reg_lambda": 5.0, "min_child_weight": 3,
                "eval_metric": "logloss", "tree_method": "hist", "n_jobs": 4,
                "random_state": SEED, "verbosity": 0},
    "cnn": {"epochs_max": 18, "patience": 4, "batch_size": 128, "learning_rate": 0.0007,
            "weight_decay": 0.0001, "channels": [32, 64], "dropout": 0.2},
    "lstm": {"epochs_max": 18, "patience": 4, "batch_size": 128, "learning_rate": 0.0007,
             "weight_decay": 0.0001, "hidden_size": 48, "dropout": 0.2},
}


def window_features(windows: np.ndarray) -> tuple[np.ndarray, list[str]]:
    """Summarize each window using only its own past/current observations."""
    values = np.asarray(windows, dtype=np.float64)
    if values.ndim == 2:
        values = values[None, ...]
    if values.ndim != 3 or values.shape[2] != len(SENSOR_NAMES):
        raise ValueError("windows must have shape (samples, timesteps, 12 sensors)")
    values = augment_network_signals(values)
    n, steps, channels = values.shape
    output: list[np.ndarray] = []
    names: list[str] = []
    quarter = max(1, steps // 4)
    x_axis = np.arange(steps, dtype=float)
    x_centered = x_axis - x_axis.mean()
    x_denom = float(np.square(x_centered).sum())

    def safe_mean(array: np.ndarray, axis: int) -> np.ndarray:
        count = np.isfinite(array).sum(axis=axis)
        total = np.nansum(array, axis=axis)
        return np.divide(total, count, out=np.full_like(total, np.nan, dtype=float), where=count > 0)

    all_names = SENSOR_NAMES + DERIVED_NAMES
    for channel, sensor in enumerate(all_names):
        signal = values[:, :, channel]
        with np.errstate(all="ignore"):
            stats = {
                "mean": np.nanmean(signal, axis=1),
                "median": np.nanmedian(signal, axis=1),
                "std": np.nanstd(signal, axis=1),
                "p10": np.nanpercentile(signal, 10, axis=1),
                "p90": np.nanpercentile(signal, 90, axis=1),
                "first_last_delta": signal[:, -1] - signal[:, 0],
                "first_last_quarter_delta": safe_mean(signal[:, -quarter:], axis=1) - safe_mean(signal[:, :quarter], axis=1),
                "slope": np.nansum((signal - np.nanmean(signal, axis=1)[:, None]) * x_centered, axis=1) / x_denom,
                "mean_abs_step": np.nanmean(np.abs(np.diff(signal, axis=1)), axis=1),
                "missing_fraction": np.mean(~np.isfinite(signal), axis=1),
            }
        if channel < PRESSURE_COUNT:
            stats["min"] = np.nanmin(signal, axis=1)
            stats["max"] = np.nanmax(signal, axis=1)
        else:
            stats["min"] = np.nanmin(signal, axis=1)
            stats["max"] = np.nanmax(signal, axis=1)
        for stat, vector in stats.items():
            names.append(f"{sensor}__{stat}")
            output.append(np.asarray(vector, dtype=np.float64))
    matrix = np.column_stack(output)
    matrix[~np.isfinite(matrix)] = np.nan
    return matrix, names


def _metrics(y: np.ndarray, scores: np.ndarray, threshold: float) -> dict[str, Any]:
    pred = scores >= threshold
    tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0, 1]).ravel()
    return {
        "n_windows": int(len(y)),
        "positive_windows": int(y.sum()),
        "accuracy": float(accuracy_score(y, pred)),
        "precision": float(precision_score(y, pred, zero_division=0)),
        "recall": float(recall_score(y, pred, zero_division=0)),
        "f1": float(f1_score(y, pred, zero_division=0)),
        "roc_auc": float(roc_auc_score(y, scores)) if np.unique(y).size == 2 else None,
        "pr_auc_average_precision": float(average_precision_score(y, scores)) if y.sum() else None,
        "balanced_accuracy": float(balanced_accuracy_score(y, pred)),
        "confusion_matrix_tn_fp_fn_tp": [[int(tn), int(fp)], [int(fn), int(tp)]],
        "false_positive_rate": float(fp / (fp + tn)) if tn + fp else None,
        "threshold": float(threshold),
    }


def _threshold(scores: np.ndarray, y: np.ndarray) -> float:
    negatives = scores[y == 0]
    if len(negatives) < 20:
        raise ValueError("validation set needs at least 20 negative windows")
    return float(np.quantile(negatives, 1.0 - TARGET_VALIDATION_FPR, method="higher"))


def _classical_specs() -> dict[str, Any]:
    specs: dict[str, Any] = {
        "random_forest": RandomForestClassifier(**MODEL_CONFIG["random_forest"]),
        "gradient_boosting": GradientBoostingClassifier(**MODEL_CONFIG["gradient_boosting"]),
        "hist_gradient_boosting": HistGradientBoostingClassifier(**MODEL_CONFIG["hist_gradient_boosting"]),
    }
    try:
        from xgboost import XGBClassifier
        specs["xgboost"] = XGBClassifier(**MODEL_CONFIG["xgboost"])
    except ImportError:
        pass
    try:
        from lightgbm import LGBMClassifier
        specs["lightgbm"] = LGBMClassifier(n_estimators=220, max_depth=5, learning_rate=0.04,
                                            n_jobs=4, random_state=SEED, verbosity=-1)
    except ImportError:
        pass
    try:
        from catboost import CatBoostClassifier
        specs["catboost"] = CatBoostClassifier(iterations=220, depth=5, learning_rate=0.04,
                                                verbose=False,
                                                random_seed=SEED, thread_count=4)
    except ImportError:
        pass
    return specs


def _balanced_sample_weight(y: np.ndarray) -> np.ndarray:
    counts = np.bincount(y.astype(int), minlength=2)
    weights = len(y) / (2 * np.maximum(counts, 1))
    return weights[y.astype(int)]


def _fit_classical(name: str, estimator: Any, x_train: np.ndarray, y_train: np.ndarray) -> Pipeline:
    pipeline = Pipeline([("imputer", SimpleImputer(strategy="median")), ("scale", StandardScaler()), ("model", estimator)])
    fit_kwargs: dict[str, Any] = {}
    if name in {"gradient_boosting", "hist_gradient_boosting", "xgboost", "lightgbm", "catboost"}:
        fit_kwargs["model__sample_weight"] = _balanced_sample_weight(y_train)
    pipeline.fit(x_train, y_train, **fit_kwargs)
    return pipeline


def _classical_score(model: Pipeline, x: np.ndarray) -> np.ndarray:
    return np.asarray(model.predict_proba(x)[:, 1], dtype=float)


class _CNN(torch.nn.Module):
    def __init__(self, channels: int = (len(SENSOR_NAMES) + len(DERIVED_NAMES)) * 2, dropout: float = 0.2):
        super().__init__()
        self.net = torch.nn.Sequential(
            torch.nn.Conv1d(channels, 32, kernel_size=3, padding=1), torch.nn.GELU(),
            torch.nn.Conv1d(32, 64, kernel_size=3, padding=1), torch.nn.GELU(),
            torch.nn.AdaptiveAvgPool1d(1), torch.nn.Flatten(), torch.nn.Dropout(dropout), torch.nn.Linear(64, 1),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.net(x.transpose(1, 2)).squeeze(1)


class _LSTM(torch.nn.Module):
    def __init__(self, channels: int = (len(SENSOR_NAMES) + len(DERIVED_NAMES)) * 2, hidden: int = 48, dropout: float = 0.2):
        super().__init__()
        self.rnn = torch.nn.LSTM(channels, hidden, num_layers=1, batch_first=True)
        self.head = torch.nn.Sequential(torch.nn.Dropout(dropout), torch.nn.Linear(hidden, 1))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        output, _ = self.rnn(x)
        return self.head(output[:, -1]).squeeze(1)


def _prepare_sequences(x_train: np.ndarray, x_other: np.ndarray) -> tuple[np.ndarray, np.ndarray, dict[str, list[float]]]:
    x_train = augment_network_signals(x_train)
    x_other = augment_network_signals(x_other)
    means = np.nanmean(x_train, axis=(0, 1))
    stds = np.nanstd(x_train, axis=(0, 1))
    stds[~np.isfinite(stds) | (stds < 1e-8)] = 1.0
    means[~np.isfinite(means)] = 0.0

    def transform(x: np.ndarray) -> np.ndarray:
        missing = ~np.isfinite(x)
        filled = np.where(missing, means[None, None, :], x)
        normalized = np.clip((filled - means[None, None, :]) / stds[None, None, :], -10, 10)
        return np.concatenate([normalized, missing.astype(np.float32)], axis=2).astype(np.float32)

    return transform(x_train), transform(x_other), {"mean": means.tolist(), "std": stds.tolist()}


def _fit_deep(name: str, x_train: np.ndarray, y_train: np.ndarray, x_val: np.ndarray, y_val: np.ndarray,
              *, device: torch.device) -> tuple[torch.nn.Module, np.ndarray, dict[str, Any], dict[str, list[float]]]:
    config = MODEL_CONFIG[name]
    train_x, val_x, normalizer = _prepare_sequences(x_train, x_val)
    model = (_CNN(dropout=config["dropout"]) if name == "cnn"
             else _LSTM(hidden=config["hidden_size"], dropout=config["dropout"])).to(device)
    positive = max(int(y_train.sum()), 1)
    negative = max(len(y_train) - positive, 1)
    criterion = torch.nn.BCEWithLogitsLoss(pos_weight=torch.tensor(negative / positive, device=device))
    optimizer = torch.optim.AdamW(model.parameters(), lr=config["learning_rate"], weight_decay=config["weight_decay"])
    generator = torch.Generator().manual_seed(SEED)
    train_ds = torch.utils.data.TensorDataset(torch.from_numpy(train_x), torch.from_numpy(y_train.astype(np.float32)))
    loader = torch.utils.data.DataLoader(train_ds, batch_size=config["batch_size"], shuffle=True,
                                         generator=generator, num_workers=0)
    val_tensor = torch.from_numpy(val_x).to(device)
    best_ap, best_state, patience, history = -1.0, None, 0, []
    for epoch in range(config["epochs_max"]):
        model.train()
        for batch_x, batch_y in loader:
            batch_x, batch_y = batch_x.to(device), batch_y.to(device)
            optimizer.zero_grad(set_to_none=True)
            loss = criterion(model(batch_x), batch_y)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 2.0)
            optimizer.step()
        model.eval()
        with torch.no_grad():
            val_scores = torch.sigmoid(model(val_tensor)).detach().cpu().numpy()
        ap = float(average_precision_score(y_val, val_scores))
        history.append({"epoch": epoch + 1, "validation_average_precision": ap})
        if ap > best_ap + 1e-5:
            best_ap, best_state, patience = ap, {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}, 0
        else:
            patience += 1
        if patience >= config["patience"]:
            break
    assert best_state is not None
    model.load_state_dict(best_state)
    model.eval()
    with torch.no_grad():
        val_scores = torch.sigmoid(model(val_tensor)).detach().cpu().numpy()
    return model, val_scores, {"epochs_ran": len(history), "best_validation_ap": best_ap, "history": history}, normalizer


def _score_deep(model: torch.nn.Module, x: np.ndarray, *, device: torch.device) -> np.ndarray:
    model.eval()
    chunks: list[np.ndarray] = []
    with torch.no_grad():
        for start in range(0, len(x), 512):
            tensor = torch.from_numpy(x[start:start + 512]).to(device)
            chunks.append(torch.sigmoid(model(tensor)).cpu().numpy())
    return np.concatenate(chunks)


def _scenario_metrics(
    scores: np.ndarray, threshold: float, y: np.ndarray, groups: np.ndarray,
    starts: np.ndarray, scenarios: list[dict[str, Any]], config: GeneratorConfig,
) -> dict[str, Any]:
    pred = scores >= threshold
    rows_by_id = {row["scenario_id"]: row for row in scenarios}
    event_rows: list[dict[str, Any]] = []
    for group in np.unique(groups):
        row = rows_by_id[str(group)]
        if row["scenario_class"] != "leak":
            continue
        indices = np.flatnonzero((groups == group) & (starts >= config.event_step))
        positive_idx = indices[y[indices] == 1]
        detected = bool(np.any(pred[positive_idx]))
        delay = None
        if detected:
            first = int(positive_idx[np.flatnonzero(pred[positive_idx])[0]])
            delay = max(0.0, (starts[first] + config.window_steps - config.event_step) * config.sample_seconds / 3600.0)
        event_rows.append({"scenario_id": str(group), "severity": row["severity"], "leak_mode": row["leak_mode"],
                           "detected": detected, "detection_delay_hours": delay,
                           "leak_count": row["leak_count"]})
    normal_groups = [g for g in np.unique(groups) if rows_by_id[str(g)]["scenario_class"] == "normal"]
    false_alarm_scenarios = sum(bool(np.any(pred[groups == group])) for group in normal_groups)
    by_severity: dict[str, Any] = {}
    for severity in ("small", "medium", "large"):
        keep_groups = {row["scenario_id"] for row in scenarios
                       if row["scenario_class"] == "normal" or row["severity"] == severity}
        mask = np.asarray([str(group) in keep_groups for group in groups])
        by_severity[severity] = _metrics(y[mask], scores[mask], threshold)
        events = [event for event in event_rows if event["severity"] == severity]
        detected = [event["detection_delay_hours"] for event in events if event["detected"]]
        by_severity[severity]["event_recall"] = float(np.mean([event["detected"] for event in events])) if events else None
        by_severity[severity]["median_detection_delay_hours_detected_events"] = float(np.median(detected)) if detected else None
        by_severity[severity]["test_events"] = len(events)
    by_mode: dict[str, Any] = {}
    for mode in ("sudden", "gradual"):
        keep_groups = {row["scenario_id"] for row in scenarios
                       if row["scenario_class"] == "normal" or row["leak_mode"] == mode}
        mask = np.asarray([str(group) in keep_groups for group in groups])
        by_mode[mode] = _metrics(y[mask], scores[mask], threshold)
        events = [event for event in event_rows if event["leak_mode"] == mode]
        detected = [event["detection_delay_hours"] for event in events if event["detected"]]
        by_mode[mode]["event_recall"] = float(np.mean([event["detected"] for event in events])) if events else None
        by_mode[mode]["median_detection_delay_hours_detected_events"] = float(np.median(detected)) if detected else None
        by_mode[mode]["test_events"] = len(events)
    detected_delays = [event["detection_delay_hours"] for event in event_rows if event["detected"]]
    return {
        "event_recall": float(np.mean([event["detected"] for event in event_rows])) if event_rows else None,
        "detected_event_count": int(sum(event["detected"] for event in event_rows)),
        "test_event_count": len(event_rows),
        "median_detection_delay_hours_detected_events": float(np.median(detected_delays)) if detected_delays else None,
        "false_alarm_scenario_rate": float(false_alarm_scenarios / len(normal_groups)) if normal_groups else None,
        "false_alarm_scenarios": int(false_alarm_scenarios),
        "normal_test_scenarios": int(len(normal_groups)),
        "by_severity": by_severity,
        "by_leak_mode": by_mode,
        "event_results": event_rows,
    }


def run_experiment(config: GeneratorConfig, output_dir: Path) -> dict[str, Any]:
    if output_dir.exists() and any(output_dir.iterdir()):
        raise FileExistsError(f"Refusing to overwrite non-empty experiment directory: {output_dir}")
    np.random.seed(SEED)
    torch.manual_seed(SEED)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(SEED)
        torch.backends.cudnn.benchmark = False
    started = time.time()
    dataset = generate_dataset(config)
    x_seq, y, groups, starts = dataset["X_sequence"], dataset["y"], dataset["groups"], dataset["window_start_steps"]
    splits = dataset["scenario_splits"]
    row_by_id = {row["scenario_id"]: row for row in dataset["scenario_rows"]}
    sample_split = np.asarray([splits[str(group)] for group in groups])
    group_sets = {name: set(groups[sample_split == name]) for name in ("train", "validation", "test")}
    assert not (group_sets["train"] & group_sets["validation"] or group_sets["train"] & group_sets["test"] or group_sets["validation"] & group_sets["test"])
    indices = {name: np.flatnonzero(sample_split == name) for name in ("train", "validation", "test")}
    x_features, feature_names = window_features(x_seq)
    x_train, x_val, x_test = (x_features[indices[name]] for name in ("train", "validation", "test"))
    y_train, y_val, y_test = (y[indices[name]] for name in ("train", "validation", "test"))
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    clean_train_windows = x_seq[indices["train"]][y_train == 0]
    normal_sensor_median = np.nanmedian(clean_train_windows, axis=(0, 1))
    normal_sensor_mad = np.nanmedian(np.abs(clean_train_windows - normal_sensor_median[None, None, :]), axis=(0, 1))
    normal_sensor_mad[~np.isfinite(normal_sensor_mad) | (normal_sensor_mad < 1e-7)] = 1e-7
    normal_reference = {"median": normal_sensor_median.tolist(), "mad": normal_sensor_mad.tolist()}

    fitted: dict[str, Any] = {}
    comparison: dict[str, Any] = {}
    for name, estimator in _classical_specs().items():
        model = _fit_classical(name, estimator, x_train, y_train)
        val_scores = _classical_score(model, x_val)
        threshold = _threshold(val_scores, y_val)
        test_scores = _classical_score(model, x_test)
        fitted[name] = {"kind": "classical", "model": model}
        comparison[name] = {
            "validation": _metrics(y_val, val_scores, threshold),
            "test": _metrics(y_test, test_scores, threshold),
            "threshold": threshold,
            "validation_threshold_target_fpr": TARGET_VALIDATION_FPR,
            "class_imbalance": "training-only balanced class weights or sample weights; no resampling",
        }

    for name in ("cnn", "lstm"):
        model, val_scores, training, normalizer = _fit_deep(
            name, x_seq[indices["train"]], y_train, x_seq[indices["validation"]], y_val, device=device
        )
        threshold = _threshold(val_scores, y_val)
        _, x_test_seq, _ = _prepare_sequences(x_seq[indices["train"]], x_seq[indices["test"]])
        test_scores = _score_deep(model, x_test_seq, device=device)
        fitted[name] = {"kind": "deep", "model": model, "normalizer": normalizer, "training": training}
        comparison[name] = {
            "validation": _metrics(y_val, val_scores, threshold),
            "test": _metrics(y_test, test_scores, threshold),
            "threshold": threshold,
            "validation_threshold_target_fpr": TARGET_VALIDATION_FPR,
            "training": training,
            "class_imbalance": "training-only positive weight in BCE; no resampling",
        }

    # Select using validation AP only; the held-out test set is not used to choose.
    selected_name = max(comparison, key=lambda name: comparison[name]["validation"]["pr_auc_average_precision"])
    selected = comparison[selected_name]
    model_entry = fitted[selected_name]
    test_scores = (_classical_score(model_entry["model"], x_test) if model_entry["kind"] == "classical"
                   else _score_deep(model_entry["model"], x_test_seq, device=device))
    selected["test_slices"] = _scenario_metrics(
        test_scores, selected["threshold"], y_test, groups[indices["test"]], starts[indices["test"]],
        [row_by_id[g] for g in sorted(group_sets["test"])], config,
    )

    output_dir.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(output_dir / "synthetic_windows.npz", X_sequence=x_seq, y=y, groups=groups,
                        window_start_steps=starts, sample_split=sample_split)
    pd.DataFrame([{**row, "split": splits[row["scenario_id"]]} for row in dataset["scenario_rows"]]).to_csv(
        output_dir / "scenario_split_manifest.csv", index=False
    )
    (output_dir / "generation_config.json").write_text(json.dumps(dataset["config"], indent=2), encoding="utf-8")
    if model_entry["kind"] == "classical":
        joblib.dump({"model": model_entry["model"], "feature_names": feature_names,
                     "model_family": selected_name, "threshold": selected["threshold"],
                     "normal_sensor_reference": normal_reference},
                    output_dir / "selected_model.joblib")
        artifact = {"format": "joblib-pipeline", "path": "selected_model.joblib"}
    else:
        torch.save({"model_family": selected_name, "state_dict": model_entry["model"].cpu().state_dict(),
                    "normalizer": model_entry["normalizer"], "threshold": selected["threshold"],
                    "normal_sensor_reference": normal_reference},
                   output_dir / "selected_model.pt")
        artifact = {"format": "pytorch-state-dict", "path": "selected_model.pt"}
    feature_importance: dict[str, float] = {}
    if model_entry["kind"] == "classical":
        estimator = model_entry["model"].named_steps["model"]
        if hasattr(estimator, "feature_importances_"):
            top = np.argsort(estimator.feature_importances_)[::-1][:20]
            feature_importance = {feature_names[i]: float(estimator.feature_importances_[i]) for i in top}
    model_comparison = {
        name: {key: value for key, value in result.items() if key != "test_slices"}
        for name, result in comparison.items()
    }
    result = {
        "dataset_kind": "synthetic_simulation_only",
        "not_real_scada": True,
        "seed": config.seed,
        "generated_scenarios": len(dataset["scenario_rows"]),
        "windows": int(len(y)),
        "positive_windows": int(y.sum()),
        "feature_count": len(feature_names),
        "feature_names": feature_names,
        "split_scenarios": {name: len(values) for name, values in group_sets.items()},
        "split_windows": {name: int(len(values)) for name, values in indices.items()},
        "split_scenario_overlap": False,
        "models": model_comparison,
        "selected_model_by_validation_average_precision": selected_name,
        "selected_test_metrics": selected["test"],
        "selected_test_stratified_and_event_metrics": selected["test_slices"],
        "selected_model_feature_importance": feature_importance,
        "model_artifact": artifact,
        "environment": {
            "python": platform.python_version(), "numpy": np.__version__, "pandas": pd.__version__,
            "scikit_learn": sklearn.__version__, "torch": torch.__version__,
            "cuda_available": torch.cuda.is_available(),
            "gpu": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
            "xgboost": _package_version("xgboost"), "lightgbm": _package_version("lightgbm"),
            "catboost": _package_version("catboost"),
        },
        "training_config": {"seed": SEED, "target_validation_false_positive_rate": TARGET_VALIDATION_FPR,
                            "model_config": MODEL_CONFIG, "selection_metric": "validation average precision",
                            "test_used_for_model_selection": False, "elapsed_seconds": round(time.time() - started, 2)},
    }
    (output_dir / "evaluation_results.json").write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf-8")
    return result


def _package_version(package: str) -> str | None:
    try:
        from importlib.metadata import version
        return version(package)
    except Exception:
        return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Train/evaluate the synthetic-only SCADA leakage prototype")
    parser.add_argument("--out", type=Path, required=True, help="new, empty experiment output directory")
    parser.add_argument("--scenarios", type=int, default=600)
    parser.add_argument("--seed", type=int, default=GeneratorConfig.seed)
    args = parser.parse_args(argv)
    config = GeneratorConfig(scenarios=args.scenarios, seed=args.seed)
    result = run_experiment(config, args.out)
    print(json.dumps({"selected": result["selected_model_by_validation_average_precision"],
                      "test": result["selected_test_metrics"], "output": str(args.out)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
