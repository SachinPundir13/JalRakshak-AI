"""Why did the BattLeDIM detector score near chance? A 2018-only diagnostic (never touches the 2019 test year).

1. Per-leak signal-to-noise at daily night-aggregate resolution (pressure, inflow, tank level).
2. Event-aligned mean residuals from 7 days before to 21 days after onset.
3. Optional: re-read a results JSON against chance-level detection and the cross-validation scores.
Usage (from backend/):  python -m ai.leakage.battledim_diagnostics --data "C:\\path\\to\\BattLeDIM" [--results ...\\battledim_results.json]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from ai.leakage.battledim_experiment import DATA_DIR, daily_features, load_leak_table, read_2018

CHANNELS = {"pn_mean": ("pressure (night, m)", -1.0), "fn_dma": ("DMA inflow (night, m3/h)", 1.0), "ln": ("tank level (night, m)", -1.0)}
OFFSETS = range(-7, 22)


def _robust_sd(values: pd.Series) -> float:
    values = values.dropna()
    return float(1.4826 * np.median(np.abs(values - np.median(values)))) if len(values) else float("nan")


def diagnose(data_dir: Path, leaks18: pd.DataFrame) -> dict:
    frames = read_2018(data_dir)
    feats = daily_features(frames)
    path = data_dir / "2018_Leakages.csv"
    outflow = pd.read_csv(path, sep=";", decimal=",", parse_dates=["Timestamp"]).set_index("Timestamp") if path.is_file() else None
    onsets = {row.pipe: pd.Timestamp(row.start).floor("D") for row in leaks18.itertuples()}
    near = np.zeros(len(feats), dtype=bool)
    for o in onsets.values():
        near |= (feats.index >= o - pd.Timedelta(days=14)) & (feats.index <= o + pd.Timedelta(days=21))
    noise = {c: _robust_sd(feats.loc[~near, c]) for c in CHANNELS}
    dma_median = float(frames["Flows"][[c for c in frames["Flows"].columns if not str(c).upper().startswith("PUMP")]].sum(axis=1).median())
    leaks, aligned = [], {c: [] for c in CHANNELS}
    for row in leaks18.itertuples():
        o = onsets[row.pipe]
        entry = {"pipe": row.pipe, "type": row.type, "diameter_m": round(float(row.diameter_m), 4), "onset": str(o.date())}
        if outflow is not None and row.pipe in outflow.columns:
            entry["peak_outflow_file_units"] = round(float(pd.to_numeric(outflow[row.pipe], errors="coerce").max()), 4)
        for c, (_, sign) in CHANNELS.items():
            series = feats[c]
            before = series.loc[o - pd.Timedelta(days=7): o - pd.Timedelta(days=1)].mean()
            week1 = series.loc[o + pd.Timedelta(days=1): o + pd.Timedelta(days=7)].mean()
            week3 = series.loc[o + pd.Timedelta(days=15): o + pd.Timedelta(days=21)].mean()
            entry[f"snr_{c}_week1"] = round(float(sign * (week1 - before) / noise[c]), 2)
            entry[f"snr_{c}_week3"] = round(float(sign * (week3 - before) / noise[c]), 2)
            aligned[c].append([series.get(o + pd.Timedelta(days=k), np.nan) for k in OFFSETS])
        leaks.append(entry)
    mean_aligned = {c: [round(float(v), 3) for v in np.nanmean(np.array(a, dtype=float), axis=0)] for c, a in aligned.items()}
    return {"noise_sd": {c: round(v, 4) for c, v in noise.items()}, "median_dma_inflow_m3h": round(dma_median, 1), "leaks": leaks,
            "event_aligned_mean": mean_aligned, "offsets": list(OFFSETS)}


def reread_results(results: dict) -> list[str]:
    lines = ["", "== Cross-validation on 2018 (did the models learn anything inside the training year?)"]
    for name, v in results.get("cv_selection", {}).items():
        lines.append(f"  {name:10s} CV AUC {v['cv_auc_2018']}  CV AP {round(v['cv_ap_2018'], 3)}")
    d = results["data"]
    lines += ["", f"== Alarm rate vs luck (test base rate {d['test_base_rate']*100:.1f}%, {d['test_days']} test days, {d['test_onsets']} onsets)",
              "  method                       alarm days   caught   caught by luck alone (3-day window)"]
    for name, v in {**results["models"], **results["baselines"]}.items():
        s = v["event"]["summary"]
        q = s["alarm_days"] / d["test_days"]
        lines.append(f"  {name:28s} {s['alarm_days']:4d} ({q*100:4.1f}%)   {s['detected']:2d}/{s['leaks']}     {s['leaks'] * (1 - (1 - q) ** 3):.1f}")
    return lines


def render(report: dict, results: dict | None) -> str:
    lines = ["BattLeDIM 2018-only diagnostic (the 2019 test year is not used)", "",
             f"Median DMA inflow: {report['median_dma_inflow_m3h']} m3/h | normal day-to-day noise (robust sd): {report['noise_sd']}", "",
             "== Per-leak signal-to-noise (positive = shift in the expected direction; >2 would be visible)",
             "  pipe  type       diam_m  peak_outflow  | pressure wk1 wk3 | inflow wk1 wk3 | level wk1 wk3"]
    for e in report["leaks"]:
        lines.append(f"  {e['pipe']:5s} {e['type']:10s} {e['diameter_m']:<7} {str(e.get('peak_outflow_file_units','-')):<13} | "
                     f"{e['snr_pn_mean_week1']:>6} {e['snr_pn_mean_week3']:>5}      | {e['snr_fn_dma_week1']:>6} {e['snr_fn_dma_week3']:>5}     | {e['snr_ln_week1']:>5} {e['snr_ln_week3']:>5}")
    for kind in ("abrupt", "incipient"):
        sub = [e for e in report["leaks"] if e["type"] == kind]
        if sub:
            for c, label in (("pn_mean", "pressure"), ("fn_dma", "inflow")):
                w1 = np.nanmedian([e[f"snr_{c}_week1"] for e in sub]); w3 = np.nanmedian([e[f"snr_{c}_week3"] for e in sub])
                visible = sum(max(e[f"snr_{c}_week1"], e[f"snr_{c}_week3"]) >= 2 for e in sub)
                lines.append(f"  {kind:9s} n={len(sub):2d} {label:8s}: median SNR wk1 {w1:.2f}, wk3 {w3:.2f}; leaks with SNR>=2 in either window: {visible}/{len(sub)}")
    lines += ["", f"== Event-aligned mean residual, offsets {report['offsets'][0]}..{report['offsets'][-1]} days from onset (onset = 0)"]
    for c, (label, _) in CHANNELS.items():
        lines.append(f"  {label}: {report['event_aligned_mean'][c]}")
    if results is not None:
        lines += reread_results(results)
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--data", type=Path, required=True)
    p.add_argument("--results", type=Path, default=None, help="battledim_results.json from a finished run")
    p.add_argument("--out", type=Path, default=Path("battledim_diagnostics.txt"))
    args = p.parse_args(argv)
    report = diagnose(args.data, load_leak_table(DATA_DIR / "battledim_leaks_2018.csv"))
    results = json.loads(args.results.read_text(encoding="utf-8")) if args.results else None
    text = render(report, results)
    args.out.write_text(text, encoding="utf-8")
    print(text)
    print(f"Saved to {args.out.resolve()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
