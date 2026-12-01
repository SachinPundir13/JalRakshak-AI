"""BattLeDIM pipeline tests on synthetic data shaped like the real files (no downloads needed)."""
import json

import pytest

np = pytest.importorskip("numpy")
pd = pytest.importorskip("pandas")
pytest.importorskip("sklearn")
pytest.importorskip("xgboost")
pytest.importorskip("openpyxl")

from ai.leakage.battledim_experiment import (CV_FOLDS, PURGE_DAYS, blocked_folds, event_report, run, weekly_baseline, wilson, window_mask)


def _leaks(rows):
    return pd.DataFrame(rows, columns=["pipe", "start", "end", "diameter_m", "type", "peak", "carried_over"]).assign(
        start=lambda d: pd.to_datetime(d["start"]), end=lambda d: pd.to_datetime(d["end"]), peak=lambda d: pd.to_datetime(d["peak"]))


LEAKS_2018 = _leaks([("p1", "2018-09-10 08:00", "2018-12-31 23:55", 0.02, "abrupt", "2018-09-10 08:00", False),
                     ("p2", "2018-10-15 03:00", "2018-12-31 23:55", 0.02, "incipient", "2018-10-25 03:00", False),
                     ("p3", "2018-11-20 14:00", "2018-12-31 23:55", 0.02, "abrupt", "2018-11-20 14:00", False)])
LEAKS_2019 = _leaks([("p1", "2019-01-01 00:00", "2019-12-31 23:55", 0.02, "abrupt", "2019-01-01 00:00", True),
                     ("p4", "2019-02-12 09:00", "2019-12-31 23:55", 0.02, "abrupt", "2019-02-12 09:00", False),
                     ("p5", "2019-03-15 02:00", "2019-12-31 23:55", 0.02, "incipient", "2019-03-25 02:00", False)])


def _synthetic(start, end, leaks, seed):
    rng = np.random.default_rng(seed)
    idx = pd.date_range(start, end, freq="5min")
    hour = idx.hour.to_numpy() + idx.minute.to_numpy() / 60
    weekend = (idx.day_of_week.to_numpy() >= 5).astype(float)
    effect = np.zeros(len(idx))
    all_leaks = pd.concat([LEAKS_2018, LEAKS_2019[~LEAKS_2019["carried_over"]]])
    for row in all_leaks.itertuples():
        ramp = 1.0 if row.type == "abrupt" else np.clip((idx - row.start).total_seconds() / (10 * 86400), 0, 1)
        effect += np.where(idx >= row.start, ramp, 0.0)
    cycle = np.sin(2 * np.pi * hour / 24)
    pressures = pd.DataFrame({f"n{i}": 40 + i + 1.5 * cycle - 0.3 * weekend - (0.7 + 0.1 * i) * effect + rng.normal(0, 0.05, len(idx)) for i in range(4)}, index=idx)
    flows = pd.DataFrame({"p227": 100 + 15 * cycle + 6 * effect + rng.normal(0, 0.5, len(idx)),
                          "p235": 110 + 15 * cycle + 6 * effect + rng.normal(0, 0.5, len(idx)),
                          "PUMP_1": 44 + rng.normal(0, 0.05, len(idx))}, index=idx)
    levels = pd.DataFrame({"T1": 3 + 0.2 * cycle - 0.02 * effect + rng.normal(0, 0.01, len(idx))}, index=idx)
    demands = pd.DataFrame({f"n{i}": 100 + 40 * cycle + rng.normal(0, 5, len(idx)) for i in range(6)}, index=idx)
    return pressures, demands, flows, levels


def _write_files(tmp_path):
    p, d, f, l = _synthetic("2018-08-04 00:00", "2018-12-31 23:55", LEAKS_2018, 1)
    for name, frame in (("Pressures", p), ("Demands", d), ("Flows", f), ("Levels", l)):
        frame.to_csv(tmp_path / f"2018_SCADA_{name}.csv", sep=";", decimal=",", date_format="%Y-%m-%d %H:%M:%S", index_label="Timestamp")
    leak_flow = pd.DataFrame(0.0, index=p.index, columns=list(LEAKS_2018["pipe"]))
    for row in LEAKS_2018.itertuples():
        leak_flow.loc[leak_flow.index >= row.start, row.pipe] = 1.5
    leak_flow.to_csv(tmp_path / "2018_Leakages.csv", sep=";", decimal=",", date_format="%Y-%m-%d %H:%M:%S", index_label="Timestamp")
    p, d, f, l = _synthetic("2019-01-01 00:00", "2019-04-10 23:55", LEAKS_2019, 2)
    with pd.ExcelWriter(tmp_path / "2019_SCADA.xlsx", engine="openpyxl") as writer:
        for sheet, frame in (("Pressures (m)", p), ("Demands (L_h)", d), ("Flows (m3_h)", f), ("Levels (m)", l)):
            frame.reset_index(names="Timestamp").to_excel(writer, sheet_name=sheet, index=False)


def test_pipeline_end_to_end_on_synthetic_data(tmp_path):
    data = tmp_path / "data"; data.mkdir()
    _write_files(data)
    out = tmp_path / "runs" / "test-run"
    results = run(data, out, quick=True, leaks18=LEAKS_2018, leaks19=LEAKS_2019, seeds=2)
    assert results["data"]["train_onsets"] == 3 and results["data"]["test_onsets"] == 2      # carried-over leak is not an onset
    assert {"rf_agg", "rf_full", "xgb_agg", "xgb_full"} == set(results["models"])
    assert {"baseline_pressure_drop_3d", "baseline_inflow_rise_3d", "baseline_pressure_shift", "baseline_inflow_shift"} == set(results["baselines"])
    assert results["selected_by_cv_before_test"] in results["models"]
    check = results["label_consistency_2018"]
    assert check["checked"] and all(v["start_difference_hours"] == 0 for v in check["pipes"].values())
    best = results["models"][results["selected_by_cv_before_test"]]
    assert best["test_mean_over_seeds"]["auc"] > 0.6                                            # strong synthetic signal
    assert best["event"]["summary"]["leaks"] == 2 and "abrupt" in best["event"]["summary"]["by_type"]
    for file in ("battledim_results.json", "battledim_results.md"):
        assert (out / file).is_file()
    registry = json.loads((out.parent / "registry_battledim.jsonl").read_text().splitlines()[-1])
    assert registry["status"] == "UNAPPROVED_RESEARCH_CANDIDATE" and registry["approved_for_runtime"] is False
    assert (out.parent / "cache_2019_scada.pkl").is_file()                                      # slow workbook read is cached


def test_weekly_baseline_uses_only_the_past():
    idx = pd.date_range("2018-01-01", periods=288 * 35, freq="5min")
    frame = pd.DataFrame({"x": np.arange(len(idx), dtype=float)}, index=idx)
    base = weekly_baseline(frame)
    assert base["x"].iloc[:288 * 7].isna().all()                                                # nothing known in the first week
    step = 288 * 7
    assert base["x"].iloc[step + 5] == frame["x"].iloc[5]                                       # one lag available -> that lag
    assert base["x"].iloc[-1] < frame["x"].iloc[-1]                                             # never looks ahead


def test_blocked_folds_are_purged_and_cover_every_day_once():
    days = pd.date_range("2018-01-08", periods=350, freq="D")
    seen = []
    for train, test in blocked_folds(days):
        gap = days[test].min() - days[train][days[train] < days[test].min()].max() if (days[train] < days[test].min()).any() else None
        assert gap is None or gap > pd.Timedelta(days=PURGE_DAYS)
        seen += list(test)
    assert sorted(seen) == list(range(len(days))) and CV_FOLDS == 5


def test_event_report_counts_detection_delay_false_alarms_and_types():
    days = pd.date_range("2019-01-01", periods=120, freq="D")
    score = np.zeros(len(days))
    idx = {d: i for i, d in enumerate(days)}
    score[idx[pd.Timestamp("2019-02-13")]] = 1.0                                                # alarm 1 day after the abrupt onset (detected)
    score[idx[pd.Timestamp("2019-04-20")]] = 1.0                                                # alarm far from any onset (false)
    report = event_report(days, score, 0.5, LEAKS_2019)
    s = report["summary"]
    assert s["leaks"] == 2 and s["detected"] == 1 and s["by_type"]["abrupt"]["detected"] == 1 and s["by_type"]["incipient"]["detected"] == 0
    assert s["false_alarm_episodes"] == 1 and report["events"][0]["delay_days"] == 1
    assert window_mask(days, [pd.Timestamp("2019-02-12")], 3).sum() == 3


def test_wilson_interval_is_sane():
    low, high = wilson(12, 19)
    assert 0.38 < low < 0.42 and 0.80 < high < 0.85
    assert wilson(0, 0) == [0.0, 1.0]


def test_stray_text_and_tiny_gaps_are_repaired_and_reported(tmp_path):
    from ai.leakage.battledim_experiment import join_years, _numeric
    idx18 = pd.date_range("2018-12-30", "2018-12-31 23:55", freq="5min"); idx19 = pd.date_range("2019-01-01", "2019-01-02 23:55", freq="5min")
    def frame(idx, bad=None):
        f = pd.DataFrame({"a": np.arange(len(idx), dtype=object)}, index=idx)
        if bad is not None:
            f.iloc[bad, 0] = "n/a"
        return _numeric(f)
    y18 = {k: frame(idx18) for k in ("Pressures", "Demands", "Flows", "Levels")}
    y19 = {k: frame(idx19) for k in y18}; y19["Flows"] = frame(idx19, bad=10)
    frames, notes = join_years(y18, y19)
    assert not frames["Flows"].isna().any().any() and any("Flows" in n and "repaired" in n for n in notes)
    y19["Levels"] = frame(idx19.delete(5))                                                      # a missing timestamp must abort, not guess
    with pytest.raises(SystemExit):
        join_years(y18, y19)


def test_leading_missing_value_is_not_backfilled_from_the_future():
    from ai.leakage.battledim_experiment import join_years
    idx18 = pd.date_range("2018-12-27", periods=1200, freq="5min")
    idx19 = pd.date_range(idx18[-1] + pd.Timedelta(minutes=5), periods=1200, freq="5min")
    def frame(idx):
        return pd.DataFrame({"a": np.arange(len(idx), dtype=float)}, index=idx)
    y18 = {k: frame(idx18) for k in ("Pressures", "Demands", "Flows", "Levels")}
    y19 = {k: frame(idx19) for k in y18}
    y18["Pressures"].iloc[0, 0] = np.nan
    with pytest.raises(SystemExit, match="missing values remain"):
        join_years(y18, y19)


def test_diagnostics_reports_strong_snr_for_a_strong_abrupt_leak_and_rereads_results(tmp_path):
    from ai.leakage.battledim_diagnostics import diagnose, render, reread_results
    data = tmp_path / "data"; data.mkdir()
    _write_files(data)
    report = diagnose(data, LEAKS_2018)
    abrupt = next(e for e in report["leaks"] if e["pipe"] == "p1")
    assert abrupt["snr_pn_mean_week1"] > 5 and abrupt["snr_fn_dma_week1"] > 5                   # strong synthetic step is clearly visible
    assert len(report["event_aligned_mean"]["pn_mean"]) == len(report["offsets"]) == 29
    text = render(report, None)
    assert "p1" in text and "Per-leak signal-to-noise" in text
    fake = {"cv_selection": {"xgb_agg": {"cv_auc_2018": 0.61, "cv_ap_2018": 0.2}},
            "data": {"test_base_rate": 0.156, "test_days": 365, "test_onsets": 19},
            "models": {"xgb_agg": {"event": {"summary": {"alarm_days": 73, "detected": 5, "leaks": 19}}}}, "baselines": {}}
    lines = "\n".join(reread_results(fake))
    assert "( 20.0%)" in lines or "(20.0%)" in lines                                          # 73 / 365 alarm days
    assert " 9.3" in lines                                                                      # 19 * (1 - 0.8**3) caught by luck alone
