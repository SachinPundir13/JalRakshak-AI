"""2018-only, forward-chaining BattLeDIM model comparison.

This runner never loads 2019. It is research-only and does not create a runtime
model artifact or register/approve a model. Thresholds are calibrated from
inner, forward-only OOF scores on each outer training partition.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.ensemble import (
    GradientBoostingClassifier,
    HistGradientBoostingClassifier,
    IsolationForest,
    RandomForestClassifier,
)
from sklearn.feature_selection import SelectKBest, f_classif
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    balanced_accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from ai.leakage.battledim_experiment import (
    AGG,
    DATA_DIR,
    daily_features,
    load_leak_table,
    onset_days,
    read_2018,
    window_mask,
)

FALSE_ALARM_RATE = 0.05
PURGE_DAYS = 7
OUTER_SPLITS = 4
INNER_SPLITS = 3
SEED = 71
RULE_SCORES = {
    "baseline_pressure_drop_3d": ("pn_mean_3d", -1.0),
    "baseline_inflow_rise_3d": ("fn_dma_3d", 1.0),
    "baseline_pressure_shift": ("pn_mean_delta", -1.0),
    "baseline_inflow_shift": ("fn_dma_delta", 1.0),
}


def _rule_scores(family: str, X: pd.DataFrame) -> np.ndarray:
    column, direction = RULE_SCORES[family]
    return direction * X[column].to_numpy(dtype=float)


def forward_purged_splits(
    days: pd.DatetimeIndex,
    *,
    n_splits: int,
    purge_days: int = PURGE_DAYS,
    warmup_fraction: float = 0.25,
) -> list[tuple[np.ndarray, np.ndarray]]:
    """Expanding-window splits; training is strictly earlier than each test."""
    if not isinstance(days, pd.DatetimeIndex) or not days.is_monotonic_increasing or days.has_duplicates:
        raise ValueError("days must be a unique increasing DatetimeIndex")
    n = len(days)
    first_test = max(int(np.ceil(n * warmup_fraction)), purge_days + 2)
    if n_splits < 1 or n - first_test < n_splits:
        raise ValueError("not enough rows for the requested forward CV folds")
    edges = np.linspace(first_test, n, n_splits + 1, dtype=int)
    folds: list[tuple[np.ndarray, np.ndarray]] = []
    for start, end in zip(edges[:-1], edges[1:]):
        test = np.arange(start, end, dtype=int)
        cutoff = days[start] - pd.Timedelta(days=purge_days)
        train = np.flatnonzero(days < cutoff)
        if len(train):
            assert days[train].max() < days[test].min() - pd.Timedelta(days=purge_days)
            folds.append((train, test))
    return folds


def _balanced_weights(y: np.ndarray) -> np.ndarray:
    counts = np.bincount(y.astype(int), minlength=2)
    if not counts.min():
        return np.ones(len(y), dtype=float)
    weights = len(y) / (2.0 * counts)
    return weights[y.astype(int)]


def _model_specs(seed: int) -> dict[str, tuple[object, str]]:
    """Return estimator and imbalance mode; optional libraries are capability-checked."""
    specs: dict[str, tuple[object, str]] = {
        "logistic": (
            LogisticRegression(C=0.3, class_weight="balanced", max_iter=3000, random_state=seed),
            "class_weight",
        ),
        "random_forest": (
            RandomForestClassifier(
                n_estimators=300,
                max_depth=4,
                min_samples_leaf=8,
                class_weight="balanced_subsample",
                n_jobs=-1,
                random_state=seed,
            ),
            "class_weight",
        ),
        "gradient_boosting": (
            GradientBoostingClassifier(
                n_estimators=100,
                learning_rate=0.03,
                max_depth=2,
                min_samples_leaf=8,
                random_state=seed,
            ),
            "sample_weight",
        ),
        "hist_gradient_boosting": (
            HistGradientBoostingClassifier(
                max_iter=100,
                learning_rate=0.04,
                max_leaf_nodes=7,
                l2_regularization=2.0,
                random_state=seed,
            ),
            "sample_weight",
        ),
    }
    if importlib.util.find_spec("xgboost"):
        from xgboost import XGBClassifier

        specs["xgboost"] = (
            XGBClassifier(
                n_estimators=120,
                max_depth=2,
                learning_rate=0.03,
                subsample=0.8,
                colsample_bytree=0.8,
                reg_lambda=8.0,
                eval_metric="logloss",
                tree_method="hist",
                n_jobs=-1,
                random_state=seed,
                verbosity=0,
            ),
            "scale_pos_weight",
        )
    if importlib.util.find_spec("lightgbm"):
        from lightgbm import LGBMClassifier

        specs["lightgbm"] = (
            LGBMClassifier(
                n_estimators=120,
                max_depth=2,
                learning_rate=0.03,
                class_weight="balanced",
                verbosity=-1,
                n_jobs=-1,
                random_state=seed,
            ),
            "class_weight",
        )
    if importlib.util.find_spec("catboost"):
        from catboost import CatBoostClassifier

        specs["catboost"] = (
            CatBoostClassifier(
                iterations=120,
                depth=2,
                learning_rate=0.03,
                auto_class_weights="Balanced",
                verbose=False,
                random_seed=seed,
                thread_count=-1,
            ),
            "class_weight",
        )
    return specs


def _pipeline(estimator: object, *, scale: bool, supervised_selection: bool, n_features: int) -> Pipeline:
    steps: list[tuple[str, object]] = [("impute", SimpleImputer(strategy="median", keep_empty_features=True))]
    if scale:
        steps.append(("scale", StandardScaler()))
    if supervised_selection:
        steps.append(("select", SelectKBest(score_func=f_classif, k=min(30, n_features))))
    steps.append(("model", clone(estimator)))
    return Pipeline(steps)


def _fit_score(
    family: str,
    estimator: object,
    imbalance: str,
    X_train: pd.DataFrame,
    y_train: np.ndarray,
    X_score: pd.DataFrame,
    *,
    seed: int,
) -> tuple[np.ndarray, Pipeline]:
    if np.unique(y_train).size < 2:
        raise ValueError("training fold must contain both classes")
    is_iforest = family == "isolation_forest"
    fit_rows = X_train.loc[y_train == 0] if is_iforest else X_train
    active_columns = [column for column in fit_rows if fit_rows[column].nunique(dropna=True) > 1]
    if not active_columns:
        raise ValueError("training fold contains no non-constant features")
    X_train = X_train.loc[:, active_columns]
    X_score = X_score.loc[:, active_columns]
    fold_estimator = clone(estimator)
    if imbalance == "scale_pos_weight":
        positives = max(int(y_train.sum()), 1)
        fold_estimator.set_params(scale_pos_weight=float((len(y_train) - positives) / positives))
    model = _pipeline(
        fold_estimator,
        scale=family == "logistic",
        supervised_selection=not is_iforest,
        n_features=X_train.shape[1],
    )
    if is_iforest:
        # One-class anomaly detector: learn only from clean training days.
        clean = y_train == 0
        model.fit(X_train.loc[clean])
        scores = -model.decision_function(X_score)
        return np.asarray(scores, dtype=float), model

    fit_kwargs = {}
    if imbalance == "sample_weight":
        fit_kwargs["model__sample_weight"] = _balanced_weights(y_train)
    model.fit(X_train, y_train, **fit_kwargs)
    return np.asarray(model.predict_proba(X_score)[:, 1], dtype=float), model


def _oof_scores(
    family: str,
    estimator: object,
    imbalance: str,
    X: pd.DataFrame,
    y: np.ndarray,
    days: pd.DatetimeIndex,
    *,
    n_splits: int,
) -> np.ndarray:
    if family in RULE_SCORES:
        return _rule_scores(family, X)
    scores = np.full(len(y), np.nan, dtype=float)
    for train_idx, valid_idx in forward_purged_splits(days, n_splits=n_splits):
        if np.unique(y[train_idx]).size < 2:
            continue
        fold_scores, _ = _fit_score(
            family,
            estimator,
            imbalance,
            X.iloc[train_idx],
            y[train_idx],
            X.iloc[valid_idx],
            seed=SEED,
        )
        scores[valid_idx] = fold_scores
    return scores


def _threshold(clean_oof_scores: np.ndarray) -> float:
    clean = clean_oof_scores[np.isfinite(clean_oof_scores)]
    if len(clean) < 20:
        raise ValueError("at least 20 inner out-of-fold clean days are required to calibrate the false-alarm threshold")
    # Higher scores indicate greater leak risk; empirical 95th percentile sets
    # a predefined nominal 5% false-alarm rate on inner, clean OOF observations.
    return float(np.quantile(clean, 1.0 - FALSE_ALARM_RATE, method="higher"))


def _metrics(y: np.ndarray, scores: np.ndarray, predicted: np.ndarray) -> dict[str, object]:
    tn, fp, fn, tp = confusion_matrix(y, predicted, labels=[0, 1]).ravel()
    return {
        "n": int(len(y)),
        "roc_auc": float(roc_auc_score(y, scores)) if np.unique(y).size == 2 else None,
        "pr_auc_average_precision": float(average_precision_score(y, scores)) if y.sum() else None,
        "accuracy": float(accuracy_score(y, predicted)),
        "balanced_accuracy": float(balanced_accuracy_score(y, predicted)),
        "precision": float(precision_score(y, predicted, zero_division=0)),
        "recall": float(recall_score(y, predicted, zero_division=0)),
        "f1": float(f1_score(y, predicted, zero_division=0)),
        "confusion_matrix_tn_fp_fn_tp": [[int(tn), int(fp)], [int(fn), int(tp)]],
        "false_positive_rate": float(fp / (fp + tn)) if fp + tn else None,
        "recall_at_predefined_5pct_false_alarm_rate": float(tp / (tp + fn)) if tp + fn else None,
    }


def _weekly_block_ci(y: np.ndarray, scores: np.ndarray, days: pd.DatetimeIndex, *, reps: int = 500) -> dict[str, object]:
    """Week-block bootstrap intervals for dependent daily OOF predictions."""
    weeks = days.to_period("W-SUN").astype(str).to_numpy()
    unique = np.unique(weeks)
    row_by_week = {week: np.flatnonzero(weeks == week) for week in unique}
    rng = np.random.default_rng(SEED)
    auc_values: list[float] = []
    ap_values: list[float] = []
    for _ in range(reps):
        sampled = np.concatenate([row_by_week[week] for week in rng.choice(unique, len(unique), replace=True)])
        ys, ss = y[sampled], scores[sampled]
        if np.unique(ys).size < 2:
            continue
        auc_values.append(float(roc_auc_score(ys, ss)))
        ap_values.append(float(average_precision_score(ys, ss)))
    interval = lambda values: None if not values else [float(np.quantile(values, .025)), float(np.quantile(values, .975))]
    return {"roc_auc_ci95_week_block": interval(auc_values), "pr_auc_ci95_week_block": interval(ap_values),
            "valid_replicates": len(auc_values), "requested_replicates": reps}


def _feature_importance(model: Pipeline, columns: list[str]) -> dict[str, float]:
    selector = model.named_steps.get("select")
    selected_columns = np.asarray(columns)[selector.get_support()] if selector is not None else np.asarray(columns)
    estimator = model.named_steps["model"]
    if hasattr(estimator, "feature_importances_"):
        weights = np.asarray(estimator.feature_importances_, dtype=float)
    elif hasattr(estimator, "coef_"):
        weights = np.mean(np.abs(np.asarray(estimator.coef_, dtype=float)), axis=0)
    else:
        return {}
    if len(weights) != len(selected_columns):
        return {}
    order = np.argsort(weights)[::-1][:20]
    return {str(selected_columns[idx]): float(weights[idx]) for idx in order}


def evaluate_feature_set(
    X: pd.DataFrame,
    y: np.ndarray,
    days: pd.DatetimeIndex,
    *,
    n_outer_splits: int = OUTER_SPLITS,
    n_inner_splits: int = INNER_SPLITS,
) -> dict[str, object]:
    """Nested forward CV; each outer threshold is fitted on its training period only."""
    folds = forward_purged_splits(days, n_splits=n_outer_splits)
    specs = _model_specs(SEED)
    specs["isolation_forest"] = (
        IsolationForest(n_estimators=200, max_samples="auto", contamination="auto", n_jobs=-1, random_state=SEED),
        "unsupervised_clean_only",
    )
    specs.update({name: (None, "fixed_rule") for name in RULE_SCORES})
    output: dict[str, object] = {
        "threshold_policy": "inner forward-CV 95th percentile of clean scores; fixed nominal 5% false-alarm rate",
        "outer_folds": len(folds),
        "models": {},
    }
    for family, (estimator, imbalance) in specs.items():
        all_y: list[int] = []
        all_scores: list[float] = []
        all_predictions: list[int] = []
        all_days: list[pd.Timestamp] = []
        thresholds: list[float] = []
        fold_summaries = []
        importance_rows: list[dict[str, float]] = []
        for fold_number, (train_idx, test_idx) in enumerate(folds, start=1):
            X_train, y_train, d_train = X.iloc[train_idx], y[train_idx], days.take(train_idx)
            if np.unique(y_train).size < 2:
                fold_summaries.append({"fold": fold_number, "scored": False, "reason": "training period has one class"})
                continue
            inner_scores = _oof_scores(
                family, estimator, imbalance, X_train, y_train, d_train, n_splits=n_inner_splits
            )
            clean_inner = inner_scores[(y_train == 0) & np.isfinite(inner_scores)]
            try:
                threshold = _threshold(clean_inner)
            except ValueError as exc:
                fold_summaries.append({"fold": fold_number, "scored": False, "reason": str(exc)})
                continue
            if family in RULE_SCORES:
                scores, model = _rule_scores(family, X.iloc[test_idx]), None
            else:
                scores, model = _fit_score(
                    family,
                    estimator,
                    imbalance,
                    X_train,
                    y_train,
                    X.iloc[test_idx],
                    seed=SEED + fold_number,
                )
            predictions = (scores >= threshold).astype(int)
            all_y.extend(y[test_idx].tolist())
            all_scores.extend(scores.tolist())
            all_predictions.extend(predictions.tolist())
            all_days.extend(days.take(test_idx).tolist())
            thresholds.append(threshold)
            importance_rows.append({} if model is None else _feature_importance(model, list(model.feature_names_in_)))
            fold_summaries.append({
                "fold": fold_number,
                "scored": True,
                "train_start": str(days[train_idx].min().date()),
                "train_end": str(days[train_idx].max().date()),
                "test_start": str(days[test_idx].min().date()),
                "test_end": str(days[test_idx].max().date()),
                "purge_days": PURGE_DAYS,
                "threshold": threshold,
                "inner_clean_oof_days": int(len(clean_inner)),
            })
        if not all_y:
            output["models"][family] = {"status": "insufficient_cv_events", "folds": fold_summaries}
            continue
        y_scored = np.asarray(all_y, dtype=int)
        scores_scored = np.asarray(all_scores, dtype=float)
        predicted_scored = np.asarray(all_predictions, dtype=int)
        scored_days = pd.DatetimeIndex(all_days)
        importance: dict[str, list[float]] = {}
        for row in importance_rows:
            for name, value in row.items():
                importance.setdefault(name, []).append(value)
        mean_importance = {
            name: float(np.mean(values)) for name, values in
            sorted(importance.items(), key=lambda pair: np.mean(pair[1]), reverse=True)[:20]
        }
        output["models"][family] = {
            "status": "evaluated",
            "metrics": _metrics(y_scored, scores_scored, predicted_scored),
            "confidence_intervals": _weekly_block_ci(y_scored, scores_scored, scored_days),
            "thresholds_by_outer_fold": thresholds,
            "mean_threshold": float(np.mean(thresholds)),
            "false_positive_days": int(np.sum((predicted_scored == 1) & (y_scored == 0))),
            "false_negative_days": int(np.sum((predicted_scored == 0) & (y_scored == 1))),
            "false_positive_days_by_month": dict(Counter(str(day)[:7] for day in scored_days[(predicted_scored == 1) & (y_scored == 0)].strftime("%Y-%m-%d"))),
            "false_negative_days_by_month": dict(Counter(str(day)[:7] for day in scored_days[(predicted_scored == 0) & (y_scored == 1)].strftime("%Y-%m-%d"))),
            "top_feature_importance_mean": mean_importance,
            "folds": fold_summaries,
        }
    return output


def run_2018_only(data_dir: Path, output_dir: Path) -> dict[str, object]:
    """Run model selection/evaluation on 2018 only; never reads 2019 files."""
    result_path = output_dir / "battledim_2018_forward_cv.json"
    if result_path.exists():
        raise FileExistsError(f"Refusing to overwrite existing result: {result_path}")
    frames = read_2018(data_dir)
    features = daily_features(frames)
    days = pd.DatetimeIndex(features.index)
    leak_path = DATA_DIR / "battledim_leaks_2018.csv"
    labels = load_leak_table(leak_path)
    y = window_mask(days, onset_days(labels), length=3).astype(int)
    base_columns = [column for column in AGG if column in features]
    aggregate_columns = base_columns + [c for c in features if c.startswith("aggregate__")]
    sensor_columns = base_columns + [c for c in features if c.startswith("sensor__")]
    # Invalid features remain explicit missing values and are imputed inside
    # each fold; no backfill or global imputation is performed.
    result: dict[str, object] = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "purpose": "2018 BattLeDIM feature/model development only; 2019 second-look test not loaded",
        "dataset": "BattLeDIM simulated L-Town network",
        "train_days": int(len(days)),
        "positive_days": int(y.sum()),
        "base_rate": float(y.mean()),
        "feature_sets": {},
        "available_optional_models": {
            name: bool(importlib.util.find_spec(name)) for name in ("xgboost", "lightgbm", "catboost")
        },
        "generalization_warning": "2018 CV is model-development evidence only; previously examined 2019 results remain a separate second-look evaluation.",
    }
    for name, columns in (("aggregate", aggregate_columns), ("sensor_level", sensor_columns)):
        X = features.loc[:, columns].replace([np.inf, -np.inf], np.nan)
        result["feature_sets"][name] = {
            "feature_count": len(columns),
            "features": evaluate_feature_set(X, y, days),
        }
    output_dir.mkdir(parents=True, exist_ok=True)
    result_path.write_text(json.dumps(result, indent=2, sort_keys=True), encoding="utf-8")
    return result


def main(argv: list[str] | None = None) -> int:
    repo = Path(__file__).resolve().parents[3]
    parser = argparse.ArgumentParser(description="BattLeDIM 2018-only nested forward-CV model benchmark")
    parser.add_argument("--data", type=Path, required=True, help="folder containing the original 2018 SCADA CSV files")
    parser.add_argument("--out", type=Path, default=repo / "dataset/public/battledim_runs/advanced-2018-cv-001")
    args = parser.parse_args(argv)
    result = run_2018_only(args.data, args.out)
    for feature_set, report in result["feature_sets"].items():
        print(f"{feature_set}: {report['features']['models']}")
    print(f"Saved 2018-only results to {args.out / 'battledim_2018_forward_cv.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
