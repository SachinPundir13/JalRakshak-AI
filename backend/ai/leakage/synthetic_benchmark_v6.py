"""Focused v6 experiment on the frozen v5 scenario/window split.

The v5 test scenarios are reused only for the predeclared paired comparison.
Candidates and thresholds are selected/calibrated using train/validation only.
"""
from __future__ import annotations

import argparse
import json
import math
import platform
import time
import warnings
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import (GradientBoostingClassifier, HistGradientBoostingClassifier,
                              RandomForestClassifier)
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (accuracy_score, average_precision_score, balanced_accuracy_score,
                             confusion_matrix, f1_score, precision_score, recall_score, roc_auc_score)
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from ai.leakage.synthetic_scada import DERIVED_NAMES, SENSOR_NAMES
from ai.leakage.synthetic_scada_v5 import v5_temporal_features

SEED = 20261206
V5_HGB_SEED = 20261205
TARGET_WINDOW_FPR = 0.05


def causal_12h_baselines(groups: np.ndarray, starts: np.ndarray, prior6: np.ndarray) -> np.ndarray:
    """Concatenate the two earlier six-hour blocks; both end before current window."""
    n, _, channels = prior6.shape
    lookup = {(str(g), int(s)): i for i, (g, s) in enumerate(zip(groups, starts))}
    output = np.full((n, 144, channels), np.nan, dtype=np.float32)
    for i, (group, start) in enumerate(zip(groups, starts)):
        previous = lookup.get((str(group), int(start) - 72))
        if previous is None:
            continue
        output[i] = np.concatenate([prior6[previous], prior6[i]], axis=0)
    return output


def _channel_summary(current: np.ndarray, baseline: np.ndarray, prefix: str) -> tuple[np.ndarray, list[str]]:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        now = np.nanmedian(current, axis=1)
        ref = np.nanmedian(baseline, axis=1)
        mad = np.nanmedian(np.abs(baseline - ref[:, None, :]), axis=1)
        std = np.nanstd(baseline, axis=1)
        first_half = np.nanmean(current[:, :current.shape[1] // 2], axis=1)
        second_half = np.nanmean(current[:, current.shape[1] // 2:], axis=1)
    scale = np.maximum(mad * 1.4826, std * 0.25)
    scale = np.where(np.isfinite(scale) & (scale > 1e-6), scale, np.nan)
    z = (now - ref) / scale
    delta = now - ref
    first_z = (first_half - ref) / scale
    second_z = (second_half - ref) / scale
    # One-sided cumulative sums in both physically meaningful directions.
    point_z = (current - ref[:, None, :]) / scale[:, None, :]
    pressure = current.shape[2] == 7
    drift = -point_z if pressure else point_z
    def cusum(increment: np.ndarray) -> np.ndarray:
        cumulative = np.cumsum(increment, axis=1)
        prior = np.concatenate([np.zeros_like(cumulative[:, :1]), cumulative[:, :-1]], axis=1)
        floor = np.minimum.accumulate(prior, axis=1)
        return np.maximum(cumulative - floor, 0)
    positive_cusum = cusum(drift - 0.5)
    negative_cusum = cusum(-drift - 0.5)
    cp = np.abs(first_z - second_z)
    columns = [delta, z, first_z, second_z, second_z - first_z,
               np.nanmax(positive_cusum, axis=1), np.nanmax(negative_cusum, axis=1), cp]
    names = []
    for suffix, _ in zip(("delta", "robust_z", "first_half_z", "second_half_z", "half_change",
                           "cusum_expected", "cusum_opposite", "change_point"), columns):
        names.extend([f"{prefix}_{s}__{suffix}" for s in (SENSOR_NAMES[:7] if pressure else SENSOR_NAMES[7:])])
    return np.column_stack(columns), names


def v6_features(x: np.ndarray, base6: np.ndarray, base12: np.ndarray) -> tuple[np.ndarray, dict[str, list[int]], list[str]]:
    """V5 features plus 12h, directional CUSUM, temporal and sensor-consistency features."""
    base, base_names = v5_temporal_features(x, base6)
    p, pn = _channel_summary(x[:, :, :7], base6[:, :, :7], "p6")
    q, qn = _channel_summary(x[:, :, 7:], base6[:, :, 7:], "q6")
    p12, pn12 = _channel_summary(x[:, :, :7], base12[:, :, :7], "p12")
    q12, qn12 = _channel_summary(x[:, :, 7:], base12[:, :, 7:], "q12")
    # Expected leak response: increased upstream flow and decreased pressure.
    # These summarize independent sensors; no unobserved demand is fabricated.
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        now = np.nanmedian(x, axis=1)
        ref6 = np.nanmedian(base6, axis=1)
        mad6 = np.nanmedian(np.abs(base6 - ref6[:, None, :]), axis=1)
    scale6 = np.maximum(mad6 * 1.4826, np.nanstd(base6, axis=1) * 0.25)
    scale6 = np.where(np.isfinite(scale6) & (scale6 > 1e-6), scale6, np.nan)
    z = (now - ref6) / scale6
    pressure_negative = -z[:, :7]
    flow_positive = z[:, 7:]
    consistency = np.column_stack([
        np.nanmean(pressure_negative, axis=1), np.nanmax(pressure_negative, axis=1),
        np.sum(pressure_negative > 1.0, axis=1), np.sum(pressure_negative > 2.0, axis=1),
        np.nanmean(flow_positive, axis=1), np.nanmax(flow_positive, axis=1),
        np.sum(flow_positive > 1.0, axis=1), np.sum(flow_positive > 2.0, axis=1),
        np.nanmean(pressure_negative, axis=1) + np.nanmean(flow_positive, axis=1),
    ])
    consistency_names = ["consistency_pressure_drop_z_mean", "consistency_pressure_drop_z_max",
                         "consistency_pressure_sensors_over_1z", "consistency_pressure_sensors_over_2z",
                         "consistency_flow_rise_z_mean", "consistency_flow_rise_z_max",
                         "consistency_flow_sensors_over_1z", "consistency_flow_sensors_over_2z",
                         "consistency_joint_response"]
    extras = np.column_stack([p, q, p12, q12, consistency])
    names = base_names + pn + qn + pn12 + qn12 + consistency_names
    matrices = {"v5_features": (0, base.shape[1]),
                "six_hour_cusum_and_change": (base.shape[1], base.shape[1] + p.shape[1] + q.shape[1]),
                "twelve_hour_cusum_and_change": (base.shape[1] + p.shape[1] + q.shape[1],
                    base.shape[1] + p.shape[1] + q.shape[1] + p12.shape[1] + q12.shape[1]),
                "cross_sensor_consistency": (base.shape[1] + p.shape[1] + q.shape[1] + p12.shape[1] + q12.shape[1],
                    base.shape[1] + extras.shape[1])}
    result = np.column_stack([base, extras])
    result[~np.isfinite(result)] = np.nan
    return result, matrices, names


def _metrics(y: np.ndarray, scores: np.ndarray, threshold: float) -> dict[str, Any]:
    pred = scores >= threshold
    tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0, 1]).ravel()
    return {"n_windows": int(len(y)), "positive_windows": int(y.sum()),
            "accuracy": float(accuracy_score(y, pred)),
            "precision": float(precision_score(y, pred, zero_division=0)),
            "recall": float(recall_score(y, pred, zero_division=0)),
            "f1": float(f1_score(y, pred, zero_division=0)),
            "roc_auc": float(roc_auc_score(y, scores)),
            "pr_auc_average_precision": float(average_precision_score(y, scores)),
            "balanced_accuracy": float(balanced_accuracy_score(y, pred)),
            "confusion_matrix_tn_fp_fn_tp": [[int(tn), int(fp)], [int(fn), int(tp)]],
            "false_positive_rate": float(fp / (fp + tn)), "threshold": float(threshold)}


def _threshold_window(scores: np.ndarray, y: np.ndarray) -> float:
    return float(np.quantile(scores[y == 0], 1 - TARGET_WINDOW_FPR, method="higher"))


def _scenario_table(scores: np.ndarray, threshold: float, y: np.ndarray, groups: np.ndarray,
                    starts: np.ndarray, manifest: pd.DataFrame, window_steps: int,
                    sample_seconds: int) -> dict[str, Any]:
    pred = scores >= threshold
    events, normal_alarm = [], []
    for sid in np.unique(groups):
        ix = np.flatnonzero(groups == sid)
        row = manifest.loc[sid]
        if row.scenario_class == "normal":
            normal_alarm.append(bool(np.any(pred[ix])))
            continue
        pos = ix[y[ix] == 1]
        hit = pos[pred[pos]]
        delay = None if not len(hit) else max(0.0, (starts[hit[0]] + window_steps - int(row.event_step)) * sample_seconds / 3600)
        events.append({"scenario_id": str(sid), "severity": row.severity, "mode": row.leak_mode,
                       "detected": bool(len(hit)), "delay_hours": delay})
    by = {}
    for sev in ("small", "medium", "large"):
        rows = [e for e in events if e["severity"] == sev]
        delays = [e["delay_hours"] for e in rows if e["detected"]]
        by[sev] = {"events": len(rows), "detected": sum(e["detected"] for e in rows),
                   "event_recall": float(np.mean([e["detected"] for e in rows])),
                   "event_recall_wilson95": _wilson(sum(e["detected"] for e in rows), len(rows)),
                   "median_detection_delay_hours_detected": float(np.median(delays)) if delays else None}
    modes = {}
    for mode in ("sudden", "gradual"):
        rows = [e for e in events if e["mode"] == mode]
        delays = [e["delay_hours"] for e in rows if e["detected"]]
        modes[mode] = {"events": len(rows), "detected": sum(e["detected"] for e in rows),
                       "event_recall": float(np.mean([e["detected"] for e in rows])),
                       "median_detection_delay_hours_detected": float(np.median(delays)) if delays else None}
    return {"events": len(events), "detected_events": sum(e["detected"] for e in events),
            "event_recall": float(np.mean([e["detected"] for e in events])),
            "event_recall_wilson95": _wilson(sum(e["detected"] for e in events), len(events)),
            "median_detection_delay_hours_detected": float(np.median([e["delay_hours"] for e in events if e["detected"]])) if any(e["detected"] for e in events) else None,
            "normal_scenarios": len(normal_alarm), "false_alarm_scenarios": sum(normal_alarm),
            "false_alarm_rate_per_normal_scenario": float(np.mean(normal_alarm)),
            "false_alarm_rate_wilson95": _wilson(sum(normal_alarm), len(normal_alarm)),
            "by_severity": by, "by_mode": modes, "event_rows": events}


def _cluster_ci(y: np.ndarray, scores: np.ndarray, threshold: float, groups: np.ndarray,
                replicates: int = 500) -> dict[str, Any]:
    rng = np.random.default_rng(SEED + 91)
    unique = np.unique(groups)
    ix_by = {g: np.flatnonzero(groups == g) for g in unique}
    fields = ("roc_auc", "pr_auc_average_precision", "precision", "recall", "f1", "false_positive_rate")
    out = {k: [] for k in fields}
    for _ in range(replicates):
        chosen = rng.choice(unique, len(unique), replace=True)
        ix = np.concatenate([ix_by[g] for g in chosen])
        if np.unique(y[ix]).size < 2: continue
        m = _metrics(y[ix], scores[ix], threshold)
        for key in fields: out[key].append(m[key])
    return {k: {"lower_95": float(np.quantile(v, .025)), "upper_95": float(np.quantile(v, .975)),
                "valid_replicates": len(v)} for k, v in out.items()}


def _wilson(success: int, total: int) -> list[float] | None:
    if not total: return None
    z = 1.96
    p = success / total
    den = 1 + z*z/total
    center = (p + z*z/(2*total))/den
    half = z * math.sqrt(p*(1-p)/total + z*z/(4*total*total))/den
    return [max(0., center-half), min(1., center+half)]


def _models() -> dict[str, Any]:
    models: dict[str, Any] = {
        "hist_gradient_boosting": HistGradientBoostingClassifier(max_iter=160, learning_rate=.06,
            max_leaf_nodes=15, l2_regularization=1.0, class_weight="balanced", random_state=V5_HGB_SEED),
        "random_forest": RandomForestClassifier(n_estimators=120, max_depth=10, min_samples_leaf=4,
            class_weight="balanced_subsample", n_jobs=-1, random_state=SEED),
        "gradient_boosting": GradientBoostingClassifier(n_estimators=140, learning_rate=.04, max_depth=2,
            min_samples_leaf=5, random_state=SEED),
        "logistic_regression": LogisticRegression(class_weight="balanced", max_iter=600, C=.2, random_state=SEED),
    }
    try:
        from xgboost import XGBClassifier
        models["xgboost"] = XGBClassifier(n_estimators=150, max_depth=3, learning_rate=.04, subsample=.85,
            colsample_bytree=.9, reg_lambda=5, min_child_weight=3, eval_metric="logloss", tree_method="hist",
            n_jobs=4, random_state=SEED, verbosity=0)
    except ImportError:
        pass
    return models


def _fit(estimator: Any, x: np.ndarray, y: np.ndarray) -> Any:
    steps = [SimpleImputer(strategy="median")]
    if isinstance(estimator, LogisticRegression): steps.append(StandardScaler())
    model = make_pipeline(*steps, estimator)
    kwargs = {}
    if isinstance(estimator, GradientBoostingClassifier):
        counts = np.bincount(y, minlength=2)
        w = len(y)/(2*np.maximum(counts, 1))
        kwargs[f"{estimator.__class__.__name__.lower()}__sample_weight"] = w[y]
    if estimator.__class__.__name__ == "XGBClassifier":
        counts=np.bincount(y,minlength=2)
        estimator.set_params(scale_pos_weight=float(counts[0]/max(counts[1],1)))
    model.fit(x, y, **kwargs)
    return model


def _group_permutation(model: Any, x: np.ndarray, y: np.ndarray, groups: np.ndarray,
                       family_ranges: dict[str, list[int]]) -> dict[str, float]:
    base = average_precision_score(y, model.predict_proba(x)[:, 1])
    unique = np.unique(groups)
    group_pos = {g: np.flatnonzero(groups == g) for g in unique}
    rng = np.random.default_rng(SEED + 55)
    result = {}
    for name, (start, end) in family_ranges.items():
        permuted = x.copy()
        sources = rng.permutation(unique)
        for dest, src in zip(unique, sources):
            di, si = group_pos[dest], group_pos[src]
            if len(di) != len(si): continue
            permuted[np.ix_(di, np.arange(start,end))] = x[np.ix_(si, np.arange(start,end))]
        score = average_precision_score(y, model.predict_proba(permuted)[:,1])
        result[name] = float(base-score)
    return result


def run(v5_dir: Path, out: Path) -> dict[str, Any]:
    if out.exists() and any(out.iterdir()): raise FileExistsError(f"Refusing to overwrite non-empty output: {out}")
    started=time.time()
    arrays=np.load(v5_dir/"synthetic_windows.npz")
    manifest=pd.read_csv(v5_dir/"scenario_split_manifest.csv").set_index("scenario_id")
    old_config=json.loads((v5_dir/"generation_config.json").read_text(encoding="utf-8-sig"))
    x,b6,y,groups,starts=(arrays[k] for k in ("X_sequence","X_prior_baseline","y","groups","window_start_steps"))
    b12_all=causal_12h_baselines(groups,starts,b6)
    split_file=arrays["sample_split"]
    split_map=dict(zip(manifest.index.astype(str),manifest["split"].astype(str)))
    split=np.asarray([split_map[str(g)] for g in groups])
    # Common comparison population: all models have complete 6h and 12h history.
    eligible=starts>=144
    ix=np.flatnonzero(eligible)
    x,b6,b12,y,groups,starts,split=(a[ix] for a in (x,b6,b12_all,y,groups,starts,split))
    assert np.isfinite(b12).any(axis=(1,2)).all()
    x_v5,n5=v5_temporal_features(x,b6)
    x6,ranges,names=v6_features(x,b6,b12)
    # All candidates use same eligible windows and scenario assignments.
    gi={s:np.flatnonzero(split==s) for s in ("train","validation","test")}
    gsets={s:set(groups[idx]) for s,idx in gi.items()}
    assert not(gsets["train"]&gsets["validation"] or gsets["train"]&gsets["test"] or gsets["validation"]&gsets["test"])
    ytr,yv,yt=(y[gi[s]] for s in ("train","validation","test"))
    candidate_rows={}
    fitted={}
    # Same-model paired ablation: identical HGB configuration/random seed on v5 and v6 features.
    candidates=[("v5_hgb_paired",x_v5,n5,HistGradientBoostingClassifier(max_iter=160,learning_rate=.06,max_leaf_nodes=15,l2_regularization=1.0,class_weight="balanced",random_state=V5_HGB_SEED))]
    candidates.extend((name,x6,names,est) for name,est in _models().items())
    for name,features,feature_names,est in candidates:
        model=_fit(est,features[gi["train"]],ytr)
        val=model.predict_proba(features[gi["validation"]])[:,1]
        test=model.predict_proba(features[gi["test"]])[:,1]
        threshold=_threshold_window(val,yv)
        val_event=_scenario_table(val,threshold,yv,groups[gi["validation"]],starts[gi["validation"]],manifest,24,300)
        event=_scenario_table(test,threshold,yt,groups[gi["test"]],starts[gi["test"]],manifest,24,300)
        candidate_rows[name]={"feature_count":len(feature_names),"validation":_metrics(yv,val,threshold),
            "validation_event_metrics":val_event,
            "test":_metrics(yt,test,threshold),"threshold":threshold,"test_event_metrics":event}
        fitted[name]={"model":model,"features":features,"feature_names":feature_names,"scores_test":test,"scores_val":val}
    # Frozen v5 model is evaluated on exactly the same eligible test windows.
    frozen=joblib.load(v5_dir/"selected_model.joblib")
    frozen_test=frozen["model"].predict_proba(x_v5[gi["test"]])[:,1]
    frozen_event=_scenario_table(frozen_test,float(frozen["threshold"]),yt,groups[gi["test"]],starts[gi["test"]],manifest,24,300)
    frozen_metrics=_metrics(yt,frozen_test,float(frozen["threshold"]))
    frozen_metrics["test_event_metrics"]=frozen_event
    # Small-leak-first selection at the fixed validation window-FPR policy; AP breaks ties.
    v6_names=[n for n in fitted if n!="v5_hgb_paired"]
    selected=max(v6_names,key=lambda n:(candidate_rows[n]["validation_event_metrics"]["by_severity"]["small"]["event_recall"],
                                        candidate_rows[n]["validation"]["pr_auc_average_precision"]))
    chosen=fitted[selected]
    candidate_rows[selected]["test_cluster_bootstrap_95ci"]=_cluster_ci(
        yt,chosen["scores_test"],candidate_rows[selected]["threshold"],groups[gi["test"]])
    candidate_rows["v5_hgb_paired"]["test_cluster_bootstrap_95ci"]=_cluster_ci(
        yt,candidate_rows["v5_hgb_paired"]["test"]["_scores"] if "_scores" in candidate_rows["v5_hgb_paired"]["test"] else fitted["v5_hgb_paired"]["scores_test"],
        candidate_rows["v5_hgb_paired"]["threshold"],groups[gi["test"]])
    # A second operating point calibrated on validation normal-scenario maximum scores.
    val_event_scores=chosen["scores_val"]
    val_scenario= _scenario_table(val_event_scores, _threshold_window(val_event_scores,yv), yv,
        groups[gi["validation"]], starts[gi["validation"]], manifest,24,300)
    val_norm_scores=[]
    for sid in gsets["validation"]:
        if manifest.loc[sid].scenario_class=="normal":
            ixg=np.flatnonzero(groups[gi["validation"]]==sid)
            val_norm_scores.append(float(np.max(val_event_scores[ixg])))
    event_threshold=float(np.quantile(val_norm_scores,.95,method="higher"))
    test_selected=chosen["scores_test"]
    event_operating_metrics=_metrics(yt,test_selected,event_threshold)
    event_operating_scenarios=_scenario_table(test_selected,event_threshold,yt,groups[gi["test"]],starts[gi["test"]],manifest,24,300)
    # Validation-only block permutation groups related engineered features.
    ranges_v6={k:list(v) for k,v in ranges.items()}
    importance=_group_permutation(chosen["model"],x6[gi["validation"]],yv,groups[gi["validation"]],ranges_v6)
    out.mkdir(parents=True,exist_ok=True)
    artifact={"model":chosen["model"],"selected_name":selected,"feature_names":chosen["feature_names"],
              "feature_ranges":ranges_v6,"window_fpr_threshold":candidate_rows[selected]["threshold"],
              "event_fpr_threshold":event_threshold,"synthetic_only":True,
              "source_scenarios":"v5 frozen scenario set; train/validation/test assignments unchanged"}
    joblib.dump(artifact,out/"selected_model.joblib")
    eval_data={"dataset_kind":"synthetic_simulation_only","not_real_scada":True,"source_v5_run":"synthetic-leakage-v5-003",
      "source_v5_seed":old_config["configuration"]["seed"],"new_generation":False,
      "eligible_window_rule":"window start >=144 steps (12 hours); complete 12h pre-window history required",
      "windows":len(y),"positive_windows":int(y.sum()),
      "split_windows":{s:int(len(i)) for s,i in gi.items()},"split_scenarios":{s:len(gsets[s]) for s in gi},
      "scenario_overlap":False,"feature_ablation_paired_same_scenarios_windows":True,
      "frozen_v5_model_same_eligible_test_windows":{"metrics":frozen_metrics,"threshold":float(frozen["threshold"])},
      "candidates":candidate_rows,"selected_by_validation_small_event_recall_then_average_precision":selected,
      "selected_test_metrics":candidate_rows[selected]["test"],
      "selected_event_metrics":candidate_rows[selected]["test_event_metrics"],
      "selected_event_level_operating_point":{"validation_normal_scenario_fpr_target":0.05,"threshold":event_threshold,
          "test_window_metrics":event_operating_metrics,"test_scenario_metrics":event_operating_scenarios},
      "validation_feature_family_permutation_ap_drop":importance,
      "caveat":"v5 test outcomes were previously reported. This is a requested paired reuse, not a new independent test. Do not use this test to make further feature/model decisions.",
      "training_config":{"seed":SEED,"validation_window_fpr_target":TARGET_WINDOW_FPR,"selection_metric":"validation small-leak event recall, AP tie-break",
        "test_used_for_selection":False,"cluster_bootstrap_replicates":500,
        "selection_rule":"highest validation small-leak event recall at 5% validation window FPR, AP tie-break; test excluded",
        "model_families":list(_models().keys()),
        "elapsed_seconds":round(time.time()-started,2)},
      "environment":{"python":platform.python_version(),"numpy":np.__version__,"pandas":pd.__version__,"scikit_learn":sklearn.__version__}}
    (out/"evaluation_results.json").write_text(json.dumps(eval_data,indent=2,allow_nan=False),encoding="utf-8")
    (out/"feature_config.json").write_text(json.dumps({"feature_family_ranges":ranges_v6,"feature_names":chosen["feature_names"],
        "causal_baselines":{"short_hours":6,"long_hours":12,"warmup_exclusion_hours":12},
        "cusum":{"expected_pressure_direction":"decrease","expected_flow_direction":"increase","reference_k_sigma":0.5},
        "change_point":"absolute standardized difference between first and second one-hour halves of current two-hour window",
        "all_features_use_current_window_and_strictly_prior_baseline":True},indent=2),encoding="utf-8")
    (out/"training_config.json").write_text(json.dumps(eval_data["training_config"],indent=2),encoding="utf-8")
    return eval_data


def main() -> int:
    parser=argparse.ArgumentParser()
    parser.add_argument("--v5-dir",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    result=run(args.v5_dir,args.out)
    name=result["selected_by_validation_small_event_recall_then_average_precision"]
    print(json.dumps({"selected":name,"metrics":result["selected_test_metrics"],"output":str(args.out)},indent=2))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
