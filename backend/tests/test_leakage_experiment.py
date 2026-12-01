"""Targeted tests for the leak-risk experiment helpers (synthetic data only; no dataset needed)."""
import pytest

np = pytest.importorskip("numpy")
pd = pytest.importorskip("pandas")  # research-only dependency; skipped in the API environment

from ai.leakage.experiment import HORIZON_DAYS, SPLITS, clean_flow, history_features


def test_clean_flow_masks_sensor_glitches_without_imputing():
    rng = np.random.default_rng(0)
    values = list(rng.uniform(20, 60, 5000)) + [-9e7, 0.0, 6e8]
    frame = pd.DataFrame({"result_time": pd.date_range("2024-01-01", periods=len(values), freq="5min").astype(str), "Flow": values})
    flow = clean_flow(frame)
    assert flow["flow"].isna().sum() == 3                      # negative, zero, huge spike masked
    assert flow["flow"].dropna().between(20, 60).all()         # real readings untouched


def test_history_features_never_look_ahead_and_label_is_next_days_only():
    idx = pd.date_range("2024-01-01", periods=30, freq="D")
    reports = pd.DataFrame({"day": [idx[10]], "severity": ["Med"]})
    out = history_features(reports, idx)
    assert out.loc[idx[8], "y"] == 1 and out.loc[idx[9], "y"] == 1   # report on day 10 labels days 8 and 9
    assert out.loc[idx[10], "y"] == 0 and out.loc[idx[7], "y"] == 0  # not the day itself, not 3 days earlier
    assert out.loc[idx[9], "mh_cnt3"] == 0                            # report not yet known on day 9
    assert out.loc[idx[10], "mh_cnt3"] == 1                           # known at the end of day 10
    low = pd.DataFrame({"day": [idx[10]], "severity": ["Low"]})
    assert history_features(low, idx)["y"].sum() == 0                  # Low severity never counts


def test_chronological_splits_are_ordered_and_purged():
    ends = {k: pd.Timestamp(v[1]) for k, v in SPLITS.items()}
    starts = {k: pd.Timestamp(v[0]) for k, v in SPLITS.items()}
    assert ends["train"] + pd.Timedelta(days=HORIZON_DAYS) < starts["val"]
    assert ends["val"] + pd.Timedelta(days=HORIZON_DAYS) < starts["test"]


def test_battledim_inspector_handles_semicolon_decimal_comma_and_reports_gaps(tmp_path):
    from ai.leakage.inspect_battledim import describe

    rows = ["Timestamp;n1;n2"]
    for i, minute in enumerate([0, 5, 10, 20, 25]):   # a gap between 10 and 20
        rows.append(f"01/01/2018 00:{minute:02d};{50 + i},5;{30 + i},25")
    file = tmp_path / "2018_SCADA_Pressures.csv"
    file.write_text("\n".join(rows), encoding="utf-8")
    text = "\n".join(describe(file))
    assert "5 rows x 3 columns" in text and "decimal ','" in text
    assert "median step 5.0 min" in text and "steps != median: 1" in text
    labels = tmp_path / "2018_Fixed_Leakages_Report.txt"
    labels.write_text("p257, 2018-01-08 13:30, fixed 2018-05-01\n", encoding="utf-8")
    assert "p257" in "\n".join(describe(labels))
    assert "could not parse" in "\n".join(describe(tmp_path / "missing.csv"))


def test_battledim_inspector_reads_excel_workbooks_lazily(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    from ai.leakage.inspect_battledim import describe

    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = "Pressures"
    sheet.append(["Timestamp", "n1", "n2"])
    for i in range(50):
        sheet.append([f"2019-01-01 00:{i:02d}", 50.0 + i, 30.0 + i])
    flows = workbook.create_sheet("Flows")
    flows.append(["Timestamp", "pump"]); flows.append(["2019-01-01 00:00", 120.5])
    file = tmp_path / "2019_SCADA.xlsx"
    workbook.save(file)
    text = "\n".join(describe(file))
    assert "sheet 'Pressures': 51 rows x 3 cols" in text and "sheet 'Flows': 2 rows x 2 cols" in text
    assert "Timestamp" in text
