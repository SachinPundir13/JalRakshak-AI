"""Causality and evaluation-safety tests; fixtures here are synthetic, not model data."""
import pytest

np = pytest.importorskip("numpy")
pd = pytest.importorskip("pandas")
pytest.importorskip("sklearn")
import numpy as np
import pandas as pd

from ai.leakage.advanced_features import advanced_daily_features
from ai.leakage.cv_benchmark import RULE_SCORES, _balanced_weights, _metrics, _rule_scores, forward_purged_splits


def _frames(days=56):
    idx = pd.date_range("2018-01-01", periods=days * 288, freq="5min")
    rng = np.random.default_rng(4)
    minute_of_day = idx.hour.to_numpy() * 60 + idx.minute.to_numpy()
    cycle = np.sin(2 * np.pi * minute_of_day / 1440)
    pressure = pd.DataFrame(
        {"p1": 50 + cycle + rng.normal(0, 0.2, len(idx)), "p2": 47 + 0.8 * cycle + rng.normal(0, 0.2, len(idx))},
        index=idx,
    )
    flow = pd.DataFrame(
        {"f1": 120 + 6 * cycle + rng.normal(0, 0.5, len(idx)), "f2": 115 + 5 * cycle + rng.normal(0, 0.5, len(idx))},
        index=idx,
    )
    return {"Pressures": pressure, "Flows": flow}


def test_advanced_features_are_past_only_and_include_requested_signals():
    frames = _frames()
    original = advanced_daily_features(frames)
    cutoff = pd.Timestamp("2018-02-10 23:59:59")
    altered = {key: value.copy() for key, value in frames.items()}
    altered_idx = altered["Pressures"].index > cutoff
    altered["Pressures"].loc[altered_idx, :] += 10_000
    altered_flow_idx = altered["Flows"].index > cutoff
    altered["Flows"].loc[altered_flow_idx, :] *= 50
    changed = advanced_daily_features(altered)
    pd.testing.assert_frame_equal(original.loc[:cutoff], changed.loc[:cutoff])
    assert any("pressure" in c and "historical_robust_z" in c for c in original)
    assert any("flow" in c and "historical_deviation" in c for c in original)
    assert any("cusum_positive" in c for c in original)
    assert any("rolling_std_7d" in c for c in original)
    assert any("change_3d_vs_previous_14d" in c for c in original)
    assert any(c.startswith("aggregate__flow__") for c in original)


def test_sensor_correlation_requires_explicit_neighbor_metadata():
    frames = _frames()
    without_topology = advanced_daily_features(frames)
    with_topology = advanced_daily_features(frames, sensor_neighbors={"p1": ["p2"], "f1": ["f2"]})
    assert not any(c.startswith("correlation__") for c in without_topology)
    assert "correlation__pressure__p1__p2__28d" in with_topology
    assert "correlation__flow__f1__f2__28d" in with_topology


def test_forward_folds_are_chronological_purged_and_leave_warmup_unscored():
    days = pd.date_range("2018-01-01", periods=240, freq="D")
    folds = forward_purged_splits(days, n_splits=4, purge_days=7)
    scored = []
    for train, valid in folds:
        assert days[train].max() < days[valid].min() - pd.Timedelta(days=7)
        scored.extend(valid.tolist())
    assert len(scored) == len(set(scored))
    assert min(scored) > 0
    assert max(scored) == len(days) - 1


def test_imbalance_weights_are_fold_local_and_metrics_include_false_alarm_detail():
    y = np.array([0] * 18 + [1] * 2)
    weights = _balanced_weights(y)
    assert np.isclose(weights[y == 0].sum(), weights[y == 1].sum())
    metrics = _metrics(
        np.array([0, 0, 0, 1, 1]),
        np.array([0.1, 0.8, 0.2, 0.7, 0.4]),
        np.array([0, 1, 0, 1, 0]),
    )
    assert metrics["confusion_matrix_tn_fp_fn_tp"] == [[2, 1], [1, 1]]
    assert metrics["false_positive_rate"] == 1 / 3
    assert metrics["recall_at_predefined_5pct_false_alarm_rate"] == 0.5


def test_historical_rule_baselines_have_explicit_expected_directions():
    features = pd.DataFrame({
        "pn_mean_3d": [1.0, 2.0],
        "fn_dma_3d": [1.0, 2.0],
        "pn_mean_delta": [1.0, 2.0],
        "fn_dma_delta": [1.0, 2.0],
    })
    assert set(RULE_SCORES) == {
        "baseline_pressure_drop_3d", "baseline_inflow_rise_3d",
        "baseline_pressure_shift", "baseline_inflow_shift",
    }
    assert _rule_scores("baseline_pressure_drop_3d", features).tolist() == [-1.0, -2.0]
    assert _rule_scores("baseline_inflow_rise_3d", features).tolist() == [1.0, 2.0]
    assert _rule_scores("baseline_pressure_shift", features).tolist() == [-1.0, -2.0]
    assert _rule_scores("baseline_inflow_shift", features).tolist() == [1.0, 2.0]
