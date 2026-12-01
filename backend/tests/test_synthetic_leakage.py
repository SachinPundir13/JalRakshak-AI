"""Tests for the isolated, simulation-only SCADA research workflow."""
import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("pandas")
pytest.importorskip("sklearn")

import numpy as np

from ai.leakage.synthetic_benchmark import window_features
from ai.leakage.synthetic_scada import DERIVED_NAMES, GeneratorConfig, generate_dataset
from ai.leakage.synthetic_scada_v5 import V5Config, generate_v5, v5_temporal_features
from ai.leakage.synthetic_benchmark_v6 import _channel_summary, causal_12h_baselines, v6_features


def test_synthetic_generation_is_reproducible_and_splits_whole_scenarios():
    config = GeneratorConfig(scenarios=60, seed=711)
    first = generate_dataset(config)
    second = generate_dataset(config)
    np.testing.assert_array_equal(first["X_sequence"], second["X_sequence"])
    np.testing.assert_array_equal(first["y"], second["y"])

    split_groups = {
        split: {scenario_id for scenario_id, assigned in first["scenario_splits"].items() if assigned == split}
        for split in ("train", "validation", "test")
    }
    assert all(split_groups.values())
    assert not (split_groups["train"] & split_groups["validation"])
    assert not (split_groups["train"] & split_groups["test"])
    assert not (split_groups["validation"] & split_groups["test"])


def test_synthetic_labels_follow_event_time_and_keep_measurement_units_physical():
    config = GeneratorConfig(scenarios=60, seed=712)
    data = generate_dataset(config)
    rows = {row["scenario_id"]: row for row in data["scenario_rows"]}
    assert max(row["sensor_failure_count"] for row in rows.values()) <= config.max_sensors_failed_per_scenario
    for scenario_id in np.unique(data["groups"]):
        mask = data["groups"] == scenario_id
        starts = data["window_start_steps"][mask]
        labels = data["y"][mask]
        if rows[str(scenario_id)]["scenario_class"] == "normal":
            assert not labels.any()
        else:
            assert not labels[starts < config.event_step].any()
            assert labels[starts >= config.event_step].all()
    x = data["X_sequence"]
    pressure = x[:, :, :7]
    flow = x[:, :, 7:]
    observed_pressure = pressure[np.isfinite(pressure)]
    observed_flow = flow[np.isfinite(flow)]
    assert observed_pressure.min() > 0 and observed_pressure.max() < 100
    assert observed_flow.min() >= 0 and observed_flow.max() < 0.1


def test_window_features_have_stable_names_and_missingness_features():
    data = generate_dataset(GeneratorConfig(scenarios=30, seed=713))
    features, names = window_features(data["X_sequence"][:4])
    assert features.shape == (4, len(names))
    assert len(names) == (12 + len(DERIVED_NAMES)) * 12
    assert any(name.endswith("__missing_fraction") for name in names)
    assert any(name.startswith("P_A__") for name in names)
    assert any(name.startswith("Q_TRUNK__") for name in names)
    assert any(name.startswith("DP_A_B__") for name in names)
    assert any(name.startswith("FLOW_RESIDUAL_TRUNK__") for name in names)


def test_v5_generation_keeps_groups_separate_and_onset_times_randomized():
    data = generate_v5(V5Config(scenarios=120, seed=715))
    splits = data["scenario_splits"]
    by_split = [{g for g, s in splits.items() if s == name} for name in ("train", "validation", "test")]
    assert all(by_split)
    assert not (by_split[0] & by_split[1] or by_split[0] & by_split[2] or by_split[1] & by_split[2])
    events = [r["event_step"] for r in data["scenario_rows"] if r["scenario_class"] == "leak"]
    assert len(set(events)) > 1
    assert min(events) >= 192 and max(events) < 288
    assert data["X_prior_baseline"].shape[1:] == (72, 12)
    assert data["window_start_steps"].min() >= 72
    assert np.all(np.isfinite(data["X_prior_baseline"]).any(axis=(1, 2)))


def test_v5_temporal_features_use_prior_baseline_and_report_missingness():
    data = generate_v5(V5Config(scenarios=60, seed=716))
    x = data["X_sequence"][:8]
    baseline = data["X_prior_baseline"][:8]
    feature, names = v5_temporal_features(x, baseline)
    assert feature.shape == (8, len(names))
    assert any(name.endswith("__delta_vs_prior6h") for name in names)
    assert any(name.endswith("__robust_z_vs_prior6h") for name in names)
    assert any(name.endswith("__prior6h_missing_fraction") for name in names)
    # Baseline-missingness is based only on prior samples, not current values.
    changed = x.copy()
    changed[:] = 123.0
    changed_features, changed_names = v5_temporal_features(changed, baseline)
    assert changed_names == names
    missing_col = next(i for i, name in enumerate(names) if name.endswith("__prior6h_missing_fraction"))
    assert np.array_equal(feature[:, missing_col], changed_features[:, missing_col], equal_nan=True)


def test_v6_long_baseline_is_composed_only_from_prior_samples_and_group_windows():
    data = generate_v5(V5Config(scenarios=60, seed=718))
    all_prior12 = causal_12h_baselines(data["groups"], data["window_start_steps"], data["X_prior_baseline"])
    keep = data["window_start_steps"] >= 144
    x = data["X_sequence"][keep]
    prior6 = data["X_prior_baseline"][keep]
    groups = data["groups"][keep]
    starts = data["window_start_steps"][keep]
    prior12 = all_prior12[keep]
    assert np.isfinite(prior12).any(axis=(1, 2)).all()
    current_start = int(np.flatnonzero(starts == 144)[0])
    source_id = groups[current_start]
    current_global = np.flatnonzero((data["groups"] == source_id) & (data["window_start_steps"] == 144))[0]
    earlier_global = np.flatnonzero((data["groups"] == source_id) & (data["window_start_steps"] == 72))[0]
    np.testing.assert_array_equal(prior12[current_start], np.concatenate([
        data["X_prior_baseline"][earlier_global], data["X_prior_baseline"][current_global]]))
    features, families, names = v6_features(x[:8], prior6[:8], prior12[:8])
    assert features.shape == (8, len(names))
    assert all(0 <= start < end <= len(names) for start, end in families.values())
    assert any("cusum_expected" in name for name in names)
    assert any("p12_" in name for name in names)
    assert any("consistency_" in name for name in names)


def test_v6_directional_cusum_responds_to_pressure_drop_and_flow_rise():
    rng = np.random.default_rng(719)
    pressure_baseline = 10.0 + rng.normal(0, 0.02, size=(1, 72, 7))
    pressure_window = 9.5 + rng.normal(0, 0.02, size=(1, 24, 7))
    pressure_features, pressure_names = _channel_summary(pressure_window, pressure_baseline, "p6")
    pressure_cusum = pressure_names.index("p6_P_A__cusum_expected")
    assert pressure_features[0, pressure_cusum] > 10

    flow_baseline = 0.01 + rng.normal(0, 0.00005, size=(1, 72, 5))
    flow_window = 0.0105 + rng.normal(0, 0.00005, size=(1, 24, 5))
    flow_features, flow_names = _channel_summary(flow_window, flow_baseline, "q6")
    flow_cusum = flow_names.index("q6_Q_TRUNK__cusum_expected")
    assert flow_features[0, flow_cusum] > 10
