"""BattLeDIM new-leak detection: Random Forest + XGBoost against simple statistical baselines.

Task: for each day d, flag "a NEW leak started within the last 3 days" from SCADA pressure, flow, tank-level and AMR data.
Train on 2018 (14 leak onsets), test once on 2019 (19 new onsets; 4 leaks carried over from 2018 are not onsets).
Honest-evaluation rules built in:
  * features use only past data (weekly-lag baselines may reach back into late 2018 for early-2019 days);
  * hyperparameters and feature set are chosen by blocked, purged cross-validation on 2018 only;
  * alarm thresholds are fixed on 2018 and never tuned on 2019; the 2019 results file is single-use;
  * results are reported at event level (leaks caught, delay, false alarms per month) with confidence intervals,
    split by abrupt vs incipient leaks, next to unsupervised baselines.
BattLeDIM is a SIMULATED benchmark network (L-Town). Results do not establish performance on any real utility.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import warnings
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

STEPS_PER_DAY = 288
WEEK = 7 * STEPS_PER_DAY
NIGHT = ("01:00", "05:00")
ONSET_WINDOW_DAYS = 3      # label = 1 on the onset day and the next 2 days
TOLERANCE_DAYS = 14        # alarms this soon after a real onset are not counted as false alarms
FALSE_ALARM_QUANTILE = 0.95
CV_FOLDS = 5
PURGE_DAYS = 7
KINDS = ("Pressures", "Demands", "Flows", "Levels")
DATA_DIR = Path(__file__).resolve().parent / "data"
AGG = ["pn_mean", "pn_min", "pn_max", "pn_std", "pd_mean", "pn_mean_3d", "pn_mean_delta",
       "fn_dma", "fd_dma", "fn_pump", "fn_dma_3d", "fn_dma_delta", "ln", "ld", "an"]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


# ---------------------------------------------------------------- loading
def _numeric(frame: pd.DataFrame) -> pd.DataFrame:
    """Coerce every cell to a number; stray text becomes NaN and is handled (and reported) in join_years."""
    return frame.apply(pd.to_numeric, errors="coerce").astype("float64")


def read_2018(root: Path) -> dict[str, pd.DataFrame]:
    files = {"Pressures": "2018_SCADA_Pressures.csv", "Demands": "2018_SCADA_Demands.csv",
             "Flows": "2018_SCADA_Flows.csv", "Levels": "2018_SCADA_Levels.csv"}
    out = {}
    for kind, name in files.items():
        path = root / name
        if not path.is_file():
            raise SystemExit(f"Missing {path}")
        out[kind] = _numeric(pd.read_csv(path, sep=";", decimal=",", parse_dates=["Timestamp"]).set_index("Timestamp"))
    return out


def read_2019(root: Path, cache: Path) -> dict[str, pd.DataFrame]:
    if cache.is_file():
        return pd.read_pickle(cache)
    workbook = root / "2019_SCADA.xlsx"
    if not workbook.is_file():
        raise SystemExit(f"Missing {workbook}")
    print("Reading the 2019 workbook (one time only, a few minutes)...", flush=True)
    sheets = pd.read_excel(workbook, sheet_name=None, engine="openpyxl")
    out = {}
    for kind in KINDS:
        name = next((n for n in sheets if n.lower().startswith(kind.lower())), None)
        if name is None:
            raise SystemExit(f"Sheet starting with '{kind}' not found in {workbook.name}; sheets: {list(sheets)}")
        frame = sheets[name].copy()
        frame["Timestamp"] = pd.to_datetime(frame["Timestamp"])
        out[kind] = _numeric(frame.set_index("Timestamp"))
    cache.parent.mkdir(parents=True, exist_ok=True)
    pd.to_pickle(out, cache)
    return out


def join_years(y18: dict, y19: dict) -> tuple[dict[str, pd.DataFrame], list[str]]:
    frames, notes = {}, []
    for kind in KINDS:
        if set(y18[kind].columns) != set(y19[kind].columns):
            raise SystemExit(f"{kind}: sensor columns differ between 2018 and 2019")
        both = pd.concat([y18[kind], y19[kind][y18[kind].columns]]).sort_index()
        steps = both.index.to_series().diff().dropna()
        if both.index.has_duplicates or not (steps == pd.Timedelta(minutes=5)).all():
            raise SystemExit(f"{kind}: timeline is not a continuous 5-minute series (gaps or duplicates)")
        missing = int(both.isna().sum().sum())
        if missing:
            share = missing / both.size
            if share > 0.001:
                raise SystemExit(f"{kind}: {share:.2%} of values are missing; too many to repair safely")
            # Forward-fill is causal. Backfilling would copy future sensor
            # readings into earlier timestamps and leak information across a
            # prediction boundary; leading gaps are therefore rejected below.
            both = both.ffill(limit=12)
            if both.isna().any().any():
                raise SystemExit(f"{kind}: missing values remain after repairing short gaps")
            notes.append(f"{kind}: {missing} missing/non-numeric values repaired by short forward-fill (limit 1 hour)")
        frames[kind] = both
    return frames, notes


def load_leak_table(path: Path) -> pd.DataFrame:
    table = pd.read_csv(path, comment="#", parse_dates=["start", "end", "peak"])
    table["carried_over"] = table["carried_over"].astype(str).str.lower().eq("true")
    return table


def check_2018_labels(root: Path, leaks18: pd.DataFrame) -> dict:
    """Cross-check the downloaded 2018_Leakages.csv against the official configuration (recorded, not fatal)."""
    path = root / "2018_Leakages.csv"
    if not path.is_file():
        return {"checked": False}
    frame = pd.read_csv(path, sep=";", decimal=",", parse_dates=["Timestamp"]).set_index("Timestamp")
    result = {"checked": True, "pipes": {}}
    for row in leaks18.itertuples():
        if row.pipe not in frame.columns:
            result["pipes"][row.pipe] = {"in_file": False}
            continue
        series = pd.to_numeric(frame[row.pipe], errors="coerce").fillna(0)
        nonzero = series[series > 0]
        first = nonzero.index.min() if len(nonzero) else None
        result["pipes"][row.pipe] = {"in_file": True, "config_start": str(row.start),
                                     "first_nonzero_in_file": None if first is None else str(first),
                                     "start_difference_hours": None if first is None else round((first - row.start).total_seconds() / 3600, 1),
                                     "peak_outflow_in_file": float(series.max())}
    return result


# ---------------------------------------------------------------- features
def weekly_baseline(frame: pd.DataFrame) -> pd.DataFrame:
    """Median of the same time-of-week over up to the previous 4 weeks (past data only)."""
    values = frame.to_numpy(dtype="float32")
    lags = []
    for k in range(1, 5):
        shifted = np.full_like(values, np.nan)
        if k * WEEK < len(values):
            shifted[k * WEEK:] = values[:-k * WEEK]
        lags.append(shifted)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        base = np.nanmedian(np.stack(lags), axis=0)
    return pd.DataFrame(base, index=frame.index, columns=frame.columns)


def daily_features(frames: dict[str, pd.DataFrame]) -> pd.DataFrame:
    pressures, flows, levels = frames["Pressures"], frames["Flows"], frames["Levels"]
    amr = frames["Demands"].sum(axis=1).to_frame("amr")
    inflow = [c for c in flows.columns if not str(c).upper().startswith("PUMP")]
    pump = [c for c in flows.columns if str(c).upper().startswith("PUMP")]
    dma = flows[inflow].sum(axis=1).to_frame("dma")
    pump_total = flows[pump].sum(axis=1).to_frame("pump") if pump else flows[inflow].sum(axis=1).to_frame("pump") * 0.0
    residual = {name: frame - weekly_baseline(frame)
                for name, frame in (("p", pressures), ("dma", dma), ("pump", pump_total), ("lvl", levels), ("amr", amr))}
    night = lambda frame: frame.between_time(*NIGHT).resample("D").mean()
    day = lambda frame: frame.resample("D").mean()
    pn = night(residual["p"])
    out = pd.DataFrame(index=pn.index)
    out["pn_mean"], out["pn_min"], out["pn_max"], out["pn_std"] = pn.mean(axis=1), pn.min(axis=1), pn.max(axis=1), pn.std(axis=1)
    out["pd_mean"] = day(residual["p"]).mean(axis=1)
    out["fn_dma"], out["fd_dma"] = night(residual["dma"])["dma"], day(residual["dma"])["dma"]
    out["fn_pump"] = night(residual["pump"])["pump"]
    out["ln"], out["ld"] = night(residual["lvl"]).iloc[:, 0], day(residual["lvl"]).iloc[:, 0]
    out["an"] = night(residual["amr"])["amr"]
    for base in ("pn_mean", "fn_dma"):
        short = out[base].rolling(3, min_periods=2).mean()
        out[f"{base}_3d"] = short
        out[f"{base}_delta"] = short - out[base].shift(4).rolling(7, min_periods=4).mean()
    sensors = pn.add_prefix("pn_s_")
    out = pd.concat([out, sensors], axis=1)
    # Keep the original aggregate feature set for reproducibility and expose a
    # separate causal sensor-level feature block for 2018-only research runs.
    from ai.leakage.advanced_features import advanced_daily_features

    advanced = advanced_daily_features(frames)
    if not advanced.empty:
        out = pd.concat([out, advanced.reindex(out.index)], axis=1)
    return out.dropna(subset=AGG)


def onset_days(leaks: pd.DataFrame) -> list[pd.Timestamp]:
    return [pd.Timestamp(s).floor("D") for s in leaks.loc[~leaks["carried_over"], "start"]]


def window_mask(days: pd.DatetimeIndex, onsets, length: int) -> np.ndarray:
    mask = np.zeros(len(days), dtype=bool)
    for o in onsets:
        mask |= (days >= o) & (days <= o + pd.Timedelta(days=length - 1))
    return mask


# ---------------------------------------------------------------- evaluation helpers
def wilson(k: int, n: int, z: float = 1.96) -> list[float]:
    if n == 0:
        return [0.0, 1.0]
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return [round(float(max(0, centre - half)), 3), round(float(min(1, centre + half)), 3)]


def rank_metrics(y, score) -> dict:
    from sklearn.metrics import average_precision_score, roc_auc_score
    if len(set(y)) < 2:
        return {"auc": None, "ap": None}
    return {"auc": round(float(roc_auc_score(y, score)), 4), "ap": round(float(average_precision_score(y, score)), 4)}


def block_bootstrap(y, score, days, reps=300, seed=7) -> dict:
    from sklearn.metrics import average_precision_score, roc_auc_score
    rng = np.random.default_rng(seed)
    weeks = pd.PeriodIndex(days, freq="W").astype(str).to_numpy()
    uniq = np.unique(weeks)
    index = {w: np.where(weeks == w)[0] for w in uniq}
    aucs, aps = [], []
    for _ in range(reps):
        pick = np.concatenate([index[w] for w in rng.choice(uniq, len(uniq))])
        if len(set(y[pick])) < 2:
            continue
        aucs.append(roc_auc_score(y[pick], score[pick])); aps.append(average_precision_score(y[pick], score[pick]))
    ci = lambda v: None if not v else [round(float(np.percentile(v, 2.5)), 4), round(float(np.percentile(v, 97.5)), 4)]
    return {"auc_ci95": ci(aucs), "ap_ci95": ci(aps)}


def event_report(days, score, threshold, leaks: pd.DataFrame) -> dict:
    alarm = np.asarray(score) >= threshold
    new = leaks.loc[~leaks["carried_over"]]
    onsets = [pd.Timestamp(s).floor("D") for s in new["start"]]
    events = []
    for row, o in zip(new.itertuples(), onsets):
        hit = np.where(alarm & window_mask(days, [o], ONSET_WINDOW_DAYS))[0]
        events.append({"pipe": row.pipe, "type": row.type, "onset": str(o.date()), "diameter_m": round(float(row.diameter_m), 4),
                       "detected": bool(len(hit)), "delay_days": int((days[hit[0]] - o).days) if len(hit) else None})
    tolerance = window_mask(days, onsets, TOLERANCE_DAYS)
    false_alarm = alarm & ~tolerance
    episodes = int(np.sum(false_alarm & ~np.r_[False, false_alarm[:-1]]))
    detected = [e for e in events if e["detected"]]
    summary = {"leaks": len(events), "detected": len(detected), "detected_ci95": wilson(len(detected), len(events)),
               "mean_delay_days": None if not detected else round(float(np.mean([e["delay_days"] for e in detected])), 2),
               "false_alarm_episodes": episodes, "false_alarm_episodes_per_30_days": round(episodes / (len(days) / 30.4), 2),
               "alarm_days": int(alarm.sum()), "by_type": {}}
    for kind in sorted({e["type"] for e in events}):
        subset = [e for e in events if e["type"] == kind]
        k = sum(e["detected"] for e in subset)
        summary["by_type"][kind] = {"leaks": len(subset), "detected": k, "ci95": wilson(k, len(subset))}
    return {"summary": summary, "events": events}


# ---------------------------------------------------------------- models
def make_model(family: str, params: dict, seed: int, pos_weight: float):
    if family == "rf":
        from sklearn.ensemble import RandomForestClassifier
        return RandomForestClassifier(n_estimators=300, max_depth=params["max_depth"], min_samples_leaf=params["min_samples_leaf"],
                                      class_weight="balanced_subsample", n_jobs=-1, random_state=seed)
    from xgboost import XGBClassifier
    return XGBClassifier(n_estimators=params["n_estimators"], max_depth=params["max_depth"], learning_rate=0.05, subsample=0.8,
                         colsample_bytree=0.8, reg_lambda=5.0, scale_pos_weight=pos_weight, eval_metric="logloss",
                         tree_method="hist", random_state=seed, n_jobs=-1, verbosity=0)


def grid(family: str, quick: bool) -> list[dict]:
    if family == "rf":
        configs = [{"max_depth": d, "min_samples_leaf": m} for d in (4, 8) for m in (3, 10)]
    else:
        configs = [{"max_depth": d, "n_estimators": n} for d in (2, 3) for n in (100, 300)]
    return configs[:1] if quick else configs


def pos_weight_of(y) -> float:
    positives = int(np.sum(y))
    return float((len(y) - positives) / positives) if positives else 1.0


def blocked_folds(days: pd.DatetimeIndex):
    n = len(days)
    fold = np.minimum((np.arange(n) * CV_FOLDS) // n, CV_FOLDS - 1)
    for f in range(CV_FOLDS):
        test = fold == f
        lo, hi = days[test].min() - pd.Timedelta(days=PURGE_DAYS), days[test].max() + pd.Timedelta(days=PURGE_DAYS)
        train = ~test & ~((days >= lo) & (days <= hi))
        yield np.where(train)[0], np.where(test)[0]


def cross_validate(family, params, X: pd.DataFrame, y: np.ndarray, days, seed=0) -> np.ndarray:
    oof = np.full(len(y), np.nan)
    for train, test in blocked_folds(days):
        if y[train].sum() == 0:
            oof[test] = 0.0
            continue
        model = make_model(family, params, seed, pos_weight_of(y[train])).fit(X.iloc[train], y[train])
        oof[test] = model.predict_proba(X.iloc[test])[:, 1]
    return oof


# ---------------------------------------------------------------- run
def run(data_dir: Path, out: Path, quick: bool = False, leaks18: pd.DataFrame | None = None, leaks19: pd.DataFrame | None = None,
        seeds: int = 5) -> dict:
    import joblib
    out.mkdir(parents=True, exist_ok=True)
    leaks18 = leaks18 if leaks18 is not None else load_leak_table(DATA_DIR / "battledim_leaks_2018.csv")
    leaks19 = leaks19 if leaks19 is not None else load_leak_table(DATA_DIR / "battledim_leaks_2019.csv")
    frames, data_notes = join_years(read_2018(data_dir), read_2019(data_dir, out.parent / "cache_2019_scada.pkl"))
    features = daily_features(frames)
    days_all = features.index
    y_all = (window_mask(days_all, onset_days(leaks18) + onset_days(leaks19), ONSET_WINDOW_DAYS)).astype(int)
    train_mask, test_mask = days_all.year == 2018, days_all.year == 2019
    sensor_cols = [c for c in features.columns if c.startswith("pn_s_")]
    sets = {"agg": AGG, "full": AGG + sensor_cols}
    Xtr_days, Xte_days = days_all[train_mask], days_all[test_mask]
    ytr, yte = y_all[train_mask], y_all[test_mask]
    tol_tr = window_mask(Xtr_days, onset_days(leaks18), TOLERANCE_DAYS)

    results = {"generated_at": datetime.now(timezone.utc).isoformat(), "quick_mode": quick,
               "task": f"new leak started within the last {ONSET_WINDOW_DAYS} days (daily)",
               "data": {"train_days": int(train_mask.sum()), "test_days": int(test_mask.sum()), "train_positive_days": int(ytr.sum()),
                        "test_positive_days": int(yte.sum()), "train_onsets": len(onset_days(leaks18)), "test_onsets": len(onset_days(leaks19))},
               "data_notes": data_notes, "label_consistency_2018": check_2018_labels(data_dir, leaks18), "models": {}, "baselines": {}, "cv_selection": {}}

    # ---- unsupervised baselines (direction fixed in advance; threshold from clean 2018 days)
    # Two naive level detectors and two simple change (level-shift) detectors; direction fixed in advance, no training.
    for name, column, sign in (("baseline_pressure_drop_3d", "pn_mean_3d", -1.0), ("baseline_inflow_rise_3d", "fn_dma_3d", 1.0),
                               ("baseline_pressure_shift", "pn_mean_delta", -1.0), ("baseline_inflow_shift", "fn_dma_delta", 1.0)):
        s_tr, s_te = sign * features.loc[train_mask, column].to_numpy(), sign * features.loc[test_mask, column].to_numpy()
        thr = float(np.quantile(s_tr[~tol_tr], FALSE_ALARM_QUANTILE))
        results["baselines"][name] = {"test": rank_metrics(yte, s_te), "ci": block_bootstrap(yte, s_te, Xte_days),
                                      "event": event_report(Xte_days, s_te, thr, leaks19), "threshold": thr}

    # ---- supervised models: select on blocked CV over 2018 only
    chosen = {}
    for family in ("rf", "xgb"):
        for set_name, cols in sets.items():
            best = None
            for params in grid(family, quick):
                oof = cross_validate(family, params, features.loc[train_mask, cols], ytr, Xtr_days)
                ap = rank_metrics(ytr, oof)["ap"] or 0.0
                if best is None or ap > best[0]:
                    best = (ap, params, oof)
            chosen[(family, set_name)] = best
            results["cv_selection"][f"{family}_{set_name}"] = {"params": best[1], "cv_ap_2018": best[0], "cv_auc_2018": rank_metrics(ytr, best[2])["auc"]}
    selected = max(chosen, key=lambda k: chosen[k][0])
    results["selected_by_cv_before_test"] = f"{selected[0]}_{selected[1]}"

    # ---- fit on all of 2018, score 2019 once
    fitted = {}
    for (family, set_name), (ap, params, oof) in chosen.items():
        cols = sets[set_name]
        Xtr, Xte = features.loc[train_mask, cols], features.loc[test_mask, cols]
        scores, per_seed = [], []
        for seed in range(seeds):
            model = make_model(family, params, seed, pos_weight_of(ytr)).fit(Xtr, ytr)
            proba = model.predict_proba(Xte)[:, 1]
            scores.append(proba); per_seed.append(rank_metrics(yte, proba))
            if seed == 0:
                fitted[(family, set_name)] = model
        mean_score = np.mean(scores, axis=0)
        thr = float(np.quantile(oof[~tol_tr], FALSE_ALARM_QUANTILE))
        key = f"{family}_{set_name}"
        results["models"][key] = {
            "params": params, "test_mean_over_seeds": rank_metrics(yte, mean_score), "ci": block_bootstrap(yte, mean_score, Xte_days),
            "seed_auc_sd": round(float(np.std([m["auc"] for m in per_seed])), 4), "seed_ap_sd": round(float(np.std([m["ap"] for m in per_seed])), 4),
            "event": event_report(Xte_days, mean_score, thr, leaks19), "threshold_from_2018_oof": thr}
    results["data"]["test_base_rate"] = round(float(yte.mean()), 4)
    (out / "battledim_results.json").write_text(json.dumps(results, indent=2, sort_keys=True, default=str), encoding="utf-8")
    best_model = fitted[selected]
    joblib.dump(best_model, out / f"best_{selected[0]}_{selected[1]}.joblib")
    registry = {"model_version": out.name, "status": "UNAPPROVED_RESEARCH_CANDIDATE", "approved_for_runtime": False,
                "task": "BattLeDIM new-leak detection (simulated benchmark network)", "selected_by_cv": results["selected_by_cv_before_test"],
                "artifact_sha256": sha256_file(out / f"best_{selected[0]}_{selected[1]}.joblib"),
                "results_sha256": sha256_file(out / "battledim_results.json"), "registered_at": results["generated_at"],
                "data_files_sha256": {p.name: sha256_file(p) for p in sorted(data_dir.glob("*")) if p.suffix.lower() in {".csv", ".xlsx"}},
                "data_source": "BattLeDIM (Zenodo 4017659, KIOS/TU Delft/Technion/Tsinghua); attribution required; simulated network"}
    with (out.parent / "registry_battledim.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(registry, sort_keys=True) + "\n")
    (out / "battledim_results.md").write_text(render_markdown(results), encoding="utf-8")
    return results


def render_markdown(r: dict) -> str:
    d = r["data"]
    lines = [f"# BattLeDIM new-leak detection results", "",
             f"Task: {r['task']}. Train 2018 ({d['train_days']} days, {d['train_positive_days']} positive, {d['train_onsets']} onsets); "
             f"test 2019 ({d['test_days']} days, {d['test_positive_days']} positive = {d['test_base_rate']*100:.1f}%, {d['test_onsets']} new onsets).",
             f"Selected by cross-validation before seeing 2019: **{r['selected_by_cv_before_test']}**.", "",
             "| Method | Test AUC | AUC 95% CI | Test AP | Leaks caught | 95% CI | Abrupt | Incipient | Mean delay (d) | False-alarm episodes / 30 d |", "|---|---:|---|---:|---:|---|---|---|---:|---:|"]
    rows = [(k, v["test_mean_over_seeds"], v["ci"], v["event"]["summary"]) for k, v in r["models"].items()] + \
           [(k, v["test"], v["ci"], v["event"]["summary"]) for k, v in r["baselines"].items()]
    for name, m, ci, ev in rows:
        bt = ev["by_type"]
        cell = lambda t: f"{bt[t]['detected']}/{bt[t]['leaks']}" if t in bt else "-"
        lines.append(f"| {name} | {m['auc']} | {ci['auc_ci95']} | {m['ap']} | {ev['detected']}/{ev['leaks']} | {ev['detected_ci95']} | {cell('abrupt')} | {cell('incipient')} | "
                     f"{ev['mean_delay_days']} | {ev['false_alarm_episodes_per_30_days']} |")
    lines += ["", "Alarm thresholds were fixed on 2018 (95th percentile of clean-day scores) and never tuned on 2019. "
              "BattLeDIM is a simulated benchmark network; these numbers do not establish performance on a real utility."]
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    repo = Path(__file__).resolve().parents[3]
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--data", type=Path, required=True, help="folder with the downloaded BattLeDIM files")
    p.add_argument("--run-name", default="battledim-leak-001")
    p.add_argument("--out-root", type=Path, default=repo / "dataset/public/battledim_runs")
    p.add_argument("--quick", action="store_true", help="smoke test: one config per model, 2 seeds")
    args = p.parse_args(argv)
    out = args.out_root / args.run_name
    if (out / "battledim_results.json").exists():
        raise SystemExit("Results already exist for this run name (the 2019 test is single-use). Use a new --run-name.")
    results = run(args.data, out, quick=args.quick, seeds=2 if args.quick else 5)
    print((out / "battledim_results.md").read_text(encoding="utf-8"))
    print(f"Saved to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
