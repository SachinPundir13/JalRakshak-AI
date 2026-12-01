"""Random Forest vs XGBoost vs gradient boosting on the REAL KIOS Cyprus leak-repair data (same split as the first run).

Added AFTER the first KIOS test result was known, so it is reported as a secondary comparison: every model uses the same
rows and chronological split; family, hyperparameters and alarm threshold are chosen on validation only; ALL rows are reported
(none dropped). The original single-model report remains the official result.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from ai.leakage.experiment import AREAS, FLOW_FEATURES, HISTORY_FEATURES, _block_bootstrap, _metrics, build_table


def make(family: str, params: dict, seed: int):
    if family == "hgb":
        from sklearn.ensemble import HistGradientBoostingClassifier
        return HistGradientBoostingClassifier(max_depth=params["max_depth"], learning_rate=0.05, max_iter=params["n"], l2_regularization=1.0, random_state=seed)
    if family == "rf":
        from sklearn.ensemble import RandomForestClassifier
        return RandomForestClassifier(n_estimators=300, max_depth=params["max_depth"], min_samples_leaf=params["leaf"], n_jobs=-1, random_state=seed)
    from xgboost import XGBClassifier
    return XGBClassifier(n_estimators=params["n"], max_depth=params["max_depth"], learning_rate=0.05, subsample=0.8, colsample_bytree=0.8,
                         reg_lambda=5.0, eval_metric="logloss", tree_method="hist", random_state=seed, n_jobs=-1, verbosity=0)


GRIDS = {"hgb": [{"max_depth": d, "n": n} for d in (2, 3) for n in (100, 200, 300)],
         "rf": [{"max_depth": d, "leaf": m} for d in (4, 8) for m in (5, 20)],
         "xgb": [{"max_depth": d, "n": n} for d in (2, 3) for n in (100, 300)]}


def run(root: Path, out: Path, seeds: int = 5) -> dict:
    table = build_table(root)
    area_cols = [f"area_{a}" for a in AREAS]
    table = pd.concat([table, pd.get_dummies(table["area"], prefix="area").astype(float).reindex(columns=area_cols, fill_value=0.0)], axis=1)
    tr, va, te = (table[table["split"] == s].reset_index(drop=True) for s in ("train", "val", "test"))
    sets = {"history_area": area_cols + HISTORY_FEATURES, "flow_only": FLOW_FEATURES, "flow_history_area": area_cols + HISTORY_FEATURES + FLOW_FEATURES}
    rows = {}
    for family, configs in GRIDS.items():
        for set_name, cols in sets.items():
            best = None
            for params in configs:
                model = make(family, params, 0).fit(tr[cols], tr["y"])
                ap = _metrics(va["y"], model.predict_proba(va[cols])[:, 1])["ap"]
                if best is None or ap > best[0]:
                    best = (ap, params)
            _, params = best
            val_scores, test_scores, per_seed = [], [], []
            for seed in range(seeds):
                model = make(family, params, seed).fit(tr[cols], tr["y"])
                val_scores.append(model.predict_proba(va[cols])[:, 1]); test_scores.append(model.predict_proba(te[cols])[:, 1])
                per_seed.append(_metrics(te["y"], test_scores[-1]))
            pv, pt = np.mean(val_scores, axis=0), np.mean(test_scores, axis=0)
            cut = float(np.quantile(pv, 0.80))
            alert = pt >= cut
            tp = int((alert & (te["y"].to_numpy() == 1)).sum())
            within = [_metrics(te.loc[te["area"] == a, "y"], pt[(te["area"] == a).to_numpy()])["auc"] for a in AREAS]
            rows[f"{family}__{set_name}"] = {
                "params": params, "val_ap": best[0], "test": _metrics(te["y"], pt), "seed_auc_sd": round(float(np.std([m["auc"] for m in per_seed])), 4),
                "ci": _block_bootstrap(te, pt), "within_area_auc": [round(w, 3) for w in within], "within_area_auc_mean": round(float(np.mean(within)), 3),
                "alert_rate": round(float(alert.mean()), 3), "alert_precision": round(tp / max(int(alert.sum()), 1), 3),
                "alert_recall": round(tp / max(int(te["y"].sum()), 1), 3)}
    prior = tr.groupby("area_id")["y"].mean()
    area_prior = te["area_id"].map(prior).to_numpy()
    rows["reference__area_prior_only"] = {"test": _metrics(te["y"], area_prior), "within_area_auc_mean": 0.5}
    result = {"note": "Secondary comparison added after the first KIOS test result was known; all rows reported; selection on validation only.",
              "test_rows": len(te), "test_base_rate": round(float(te["y"].mean()), 3), "rows": rows}
    out.mkdir(parents=True, exist_ok=True)
    (out / "kios_model_comparison.json").write_text(json.dumps(result, indent=2, sort_keys=True), encoding="utf-8")
    lines = ["| Family / features | Test AUC (pooled) | 95% CI | Within-area AUC (mean of 6) | Test AP | Alert precision / recall |", "|---|---:|---|---:|---:|---|"]
    for name, r in rows.items():
        ci = r.get("ci", {}).get("auc_a"); alert = "-" if "alert_rate" not in r else f"{r['alert_precision']:.2f} / {r['alert_recall']:.2f} (alerts {r['alert_rate']*100:.0f}%)"
        lines.append(f"| {name.replace('__', ' / ')} | {r['test']['auc']:.3f} | {ci if ci else '-'} | {r['within_area_auc_mean']:.3f} | {r['test']['ap']:.3f} | {alert} |")
    (out / "kios_model_comparison.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return result


def main(argv=None) -> int:
    repo = Path(__file__).resolve().parents[3]
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--data", type=Path, default=repo / "dataset/public/kios_leakage_repairs")
    p.add_argument("--out", type=Path, default=repo / "dataset/public/kios_leakage_repairs_runs/model-comparison-001")
    args = p.parse_args(argv)
    if (args.out / "kios_model_comparison.json").exists():
        raise SystemExit("Comparison already exists; use a new --out.")
    run(args.data, args.out)
    print((args.out / "kios_model_comparison.md").read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
