"""V5 scenario generator: stochastic, conservation-based hydraulic surrogate.

This remains a reduced-order *steady-state* network model, not a transient
hydraulic solver, calibrated network, EPANET model, or measured SCADA source.
All assumptions and parameter ranges are serialized with the generated run.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

import numpy as np
import warnings

from ai.leakage.synthetic_scada import (
    DERIVED_NAMES, EDGES, FLOW_SENSOR_EDGES, SENSOR_NAMES, SEVERITY_DIAMETER_MM,
)


@dataclass(frozen=True)
class V5Config:
    seed: int = 20261205
    scenarios: int = 600
    steps_per_scenario: int = 576
    sample_seconds: int = 300
    window_steps: int = 24
    window_stride_steps: int = 12
    baseline_steps: int = 72  # causal 6-hour pre-window reference
    normal_fraction: float = 0.60
    multiple_leak_probability: float = 0.20
    pump_disturbance_probability: float = 0.15
    max_failed_sensors: int = 2
    train_fraction: float = 0.60
    validation_fraction: float = 0.20
    test_fraction: float = 0.20


V5_ASSUMPTIONS = [
    "Network is the same illustrative seven-edge, four-demand-terminal tree as v4; scenario topology is randomized only through pipe parameters and leak location.",
    "Water demand combines a randomized 24-hour diurnal profile, a shared autocorrelated demand factor, terminal-specific autocorrelated variation, and sparse short demand pulses.",
    "Each scenario has randomized pipe length 120-900 m, diameter 0.12-0.36 m, Hazen-Williams roughness 105-145, and source head 36-62 m.",
    "Pressures are obtained by applying Hazen-Williams steady head losses to mass-balanced edge flows. Leak discharge is an orifice approximation Cd*A*sqrt(2*g*head), with Cd fixed at 0.62.",
    "Leak diameters retain the v4 synthetic bands: small 1.2-3.0 mm, medium 3.2-8.0 mm, large 8.2-18.0 mm. These bands are not operational severity classifications.",
    "Leak onset is randomized between hours 16 and 24 (samples 192 through 287 at the default cadence); sudden events step to full opening and gradual events ramp over 3-12 hours. One or two leak locations are sampled without replacement.",
    "Pump disturbances are sampled independently from leak class and may raise or lower source head for 30-180 minutes.",
    "Pressure sensor noise is iid Gaussian 0.03-0.12 m plus fixed calibration offset and slow random-walk drift. Flow noise is 0.5-2.0% of scenario sensor scale plus fixed gain error and slow drift. These are assumed ranges, not a manufacturer specification.",
    "Each scenario may have up to two failed channels; dropout, stuck-at, and ramping bias faults are injected independently of leak class. Sparse spikes are measurement faults.",
    "No water-hammer or wave propagation, pipe-wall condition, valves, pumps as dynamic equipment, tanks, loops, customer pressure-dependent demand, control policy, or calibrated real topology is modeled.",
    "The 6-hour reference uses only observations strictly before the current window. The first six hours are excluded as operational warm-up so reference availability cannot encode event timing; subsequent missingness comes only from generated sensor faults.",
    "Labels identify injected events only. All performance is synthetic and does not establish real utility/network accuracy.",
]


def _ar1(rng: np.random.Generator, n: int, sigma: float, phi: float) -> np.ndarray:
    values = np.zeros(n, dtype=float)
    if n:
        values[0] = rng.normal(0, sigma)
    for i in range(1, n):
        values[i] = phi * values[i - 1] + rng.normal(0, sigma * np.sqrt(1 - phi**2))
    return values


def _demand(rng: np.random.Generator, config: V5Config, base: np.ndarray) -> np.ndarray:
    n = config.steps_per_scenario
    hours = np.arange(n) * config.sample_seconds / 3600
    phase = rng.uniform(-1.5, 1.5)
    hour = (hours + phase) % 24
    morning = np.exp(-0.5 * ((hour - rng.uniform(6.5, 8.0)) / rng.uniform(1.4, 2.2)) ** 2)
    evening = np.exp(-0.5 * ((hour - rng.uniform(18.5, 20.5)) / rng.uniform(1.8, 2.8)) ** 2)
    profile = 0.34 + 0.68 * morning + 0.83 * evening
    shared = _ar1(rng, n, sigma=0.035, phi=0.985)
    channels = []
    for level in base:
        local = _ar1(rng, n, sigma=0.035, phi=0.94)
        multiplier = np.maximum(0.70, 1 + shared + local)
        demand = level * profile * multiplier
        for _ in range(rng.poisson(1.5)):
            start = int(rng.integers(0, n))
            length = int(rng.integers(2, 13))
            demand[start:start + length] *= rng.uniform(1.10, 1.45)
        channels.append(demand)
    return np.column_stack(channels)


def _head_loss(q: np.ndarray, length: float, diameter: float, roughness: float) -> np.ndarray:
    q = np.maximum(q, 0)
    return 10.67 * length * q**1.852 / (roughness**1.852 * diameter**4.87)


def _build_specs(config: V5Config, rng: np.random.Generator) -> list[dict[str, Any]]:
    normal_count = round(config.scenarios * config.normal_fraction)
    leak_count = config.scenarios - normal_count
    combinations = [(severity, mode) for severity in SEVERITY_DIAMETER_MM for mode in ("sudden", "gradual")]
    specs: list[dict[str, Any]] = [{"kind": "normal", "severity": "none", "mode": "none"} for _ in range(normal_count)]
    each, extra = divmod(leak_count, len(combinations))
    for i, (severity, mode) in enumerate(combinations):
        specs.extend({"kind": "leak", "severity": severity, "mode": mode} for _ in range(each + (i < extra)))
    return [specs[int(i)] for i in rng.permutation(len(specs))]


def _simulate(config: V5Config, rng: np.random.Generator, spec: dict[str, Any]) -> tuple[np.ndarray, dict[str, Any]]:
    n = config.steps_per_scenario
    demand_base = rng.uniform(0.0011, 0.0028, size=4)
    demand = _demand(rng, config, demand_base)
    source = np.full(n, rng.uniform(38, 60), dtype=float)
    hours = np.arange(n) * config.sample_seconds / 3600
    source += 0.6 * np.sin(2 * np.pi * (hours - rng.uniform(0, 24)) / 24)
    source += _ar1(rng, n, sigma=0.13, phi=0.985)
    pump_disturbance_included = rng.random() < config.pump_disturbance_probability
    if pump_disturbance_included:
        start = int(rng.integers(n // 6, n * 5 // 6))
        end = min(n, start + int(rng.integers(6, 37)))
        source[start:end] += rng.choice([-1, 1]) * rng.uniform(1.5, 5.0)

    pipe = {name: (rng.uniform(120, 900), rng.uniform(0.12, 0.36), rng.uniform(105, 145))
            for name, *_ in EDGES}
    leak_count = 0 if spec["kind"] == "normal" else (2 if rng.random() < config.multiple_leak_probability else 1)
    edge_choices = rng.choice(len(EDGES), size=leak_count, replace=False) if leak_count else []
    event_step = int(rng.integers(n // 3, n // 2)) if leak_count else None
    leaks: list[dict[str, Any]] = []
    for edge_idx in edge_choices:
        name, _, node, leaves = EDGES[int(edge_idx)]
        low, high = SEVERITY_DIAMETER_MM[spec["severity"]]
        leak_leaves = set(leaves)
        upstream = [edge[0] for edge in EDGES if set(edge[3]).issuperset(leak_leaves)]
        leaks.append({"edge": name, "node": node, "leaves": tuple(leaves), "upstream": upstream,
                      "diameter_mm": rng.uniform(low, high),
                      "ramp_h": rng.uniform(3, 12) if spec["mode"] == "gradual" else 0.0})

    leak_q = np.zeros((leak_count, n), dtype=float)
    edge_q: dict[str, np.ndarray] = {}
    node_pressure: dict[str, np.ndarray] = {}
    # Iterate the demand/leak/head coupling to a bounded fixed-point approximation.
    for _ in range(20):
        for name, _, _, leaves in EDGES:
            q = demand[:, list(leaves)].sum(axis=1)
            for i, leak in enumerate(leaks):
                if name in leak["upstream"]:
                    q = q + leak_q[i]
            edge_q[name] = q
        node_pressure = {}
        for name, parent, child, _ in EDGES:
            upstream_pressure = source if parent is None else node_pressure[parent]
            length, diameter, roughness = pipe[name]
            node_pressure[child] = upstream_pressure - _head_loss(edge_q[name], length, diameter, roughness)
        previous = leak_q.copy()
        for i, leak in enumerate(leaks):
            elapsed = np.maximum(0, hours - event_step * config.sample_seconds / 3600)
            ramp = ((hours >= event_step).astype(float) if spec["mode"] == "sudden"
                    else np.clip(elapsed / leak["ramp_h"], 0, 1))
            head = np.maximum(node_pressure[leak["node"]], 1.0)
            d = leak["diameter_mm"] / 1000
            leak_q[i] = 0.62 * np.pi * (d / 2) ** 2 * np.sqrt(2 * 9.80665 * head) * ramp
        if np.max(np.abs(leak_q - previous), initial=0) < 1e-8:
            break

    pressures = np.column_stack([node_pressure[nm] for nm in "ABCDEFG"])
    flows = np.column_stack([edge_q[nm] for nm in FLOW_SENSOR_EDGES])
    clean = np.column_stack([pressures, flows])
    measured = clean.copy()
    fault_scales = np.zeros(clean.shape[1], dtype=float)
    for c in range(clean.shape[1]):
        if c < 7:
            offset = rng.normal(0, 0.18)
            noise = rng.uniform(0.03, 0.12)
            signal = clean[:, c] + offset + _ar1(rng, n, sigma=rng.uniform(0.0003, 0.0015), phi=0.999)
            signal += rng.normal(0, noise, n)
            scale = noise
        else:
            scale0 = max(float(np.median(np.abs(clean[:, c]))), 1e-5)
            gain = rng.uniform(0.985, 1.015)
            sigma = scale0 * rng.uniform(0.005, 0.02)
            signal = clean[:, c] * gain + _ar1(rng, n, sigma=scale0 * 0.0005, phi=0.999)
            signal += rng.normal(0, sigma, n)
            scale = sigma
        fault_scales[c] = scale
        for _ in range(rng.poisson(0.5)):
            at = int(rng.integers(n))
            signal[at] += rng.choice([-1, 1]) * rng.uniform(3, 7) * scale
        measured[:, c] = signal

    failed = min(config.max_failed_sensors, int(rng.binomial(clean.shape[1], 0.07)))
    if failed:
        for channel in rng.choice(clean.shape[1], size=failed, replace=False):
            start = int(rng.integers(0, n - 12))
            length = int(rng.integers(2, 13))
            kind = rng.choice(["dropout", "stuck", "drift"])
            if kind == "dropout":
                measured[start:start + length, channel] = np.nan
            elif kind == "stuck":
                measured[start:start + length, channel] = measured[start, channel]
            else:
                measured[start:start + length, channel] += np.linspace(0, 6 * fault_scales[channel], length)
    metadata = {"leak_count": leak_count, "event_step": event_step,
                "leak_edges": [x["edge"] for x in leaks], "sensor_failure_count": failed,
                "pump_disturbance_included": bool(pump_disturbance_included)}
    return measured.astype(np.float32), metadata


def _split(rows: list[dict[str, Any]], config: V5Config) -> dict[str, str]:
    result: dict[str, str] = {}
    strata = sorted({(r["scenario_class"], r["severity"], r["leak_mode"]) for r in rows})
    for stratum in strata:
        idx = np.array([i for i, row in enumerate(rows)
                        if (row["scenario_class"], row["severity"], row["leak_mode"]) == stratum])
        rng = np.random.default_rng(config.seed + sum(map(ord, "|".join(stratum))))
        idx = rng.permutation(idx)
        n_train = int(len(idx) * config.train_fraction)
        n_val = int(len(idx) * config.validation_fraction)
        for i in idx[:n_train]: result[rows[int(i)]["scenario_id"]] = "train"
        for i in idx[n_train:n_train + n_val]: result[rows[int(i)]["scenario_id"]] = "validation"
        for i in idx[n_train + n_val:]: result[rows[int(i)]["scenario_id"]] = "test"
    return result


def _baseline_features(values: np.ndarray) -> tuple[np.ndarray, list[str]]:
    """v4-style per-window summary, deliberately retained as controlled baseline."""
    from ai.leakage.synthetic_benchmark import window_features
    return window_features(values)


def v5_temporal_features(windows: np.ndarray, baselines: np.ndarray) -> tuple[np.ndarray, list[str]]:
    """Window summary plus causal deviation/trend features from prior 6h only."""
    from ai.leakage.synthetic_benchmark import window_features
    current, names = window_features(windows)
    baseline = np.asarray(baselines, dtype=float)
    if baseline.ndim != 3 or baseline.shape[0] != len(windows) or baseline.shape[2] != len(SENSOR_NAMES):
        raise ValueError("baselines must be samples x prior-timesteps x 12 channels")
    current_median = np.nanmedian(windows, axis=1)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        base_median = np.nanmedian(baseline, axis=1)
    delta = current_median - base_median
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        base_mad = np.nanmedian(np.abs(baseline - base_median[:, None, :]), axis=1)
        base_std = np.nanstd(baseline, axis=1)
    scale = np.maximum(base_mad * 1.4826, base_std * 0.25)
    scale = np.where(np.isfinite(scale) & (scale > 1e-6), scale, np.nan)
    z = delta / scale
    # Explicit pressure and flow aggregates are sensor-response hypotheses, not labels.
    pressure_delta = delta[:, :7]
    flow_delta = delta[:, 7:]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        aggregates = [np.nanmean(np.abs(z[:, :7]), axis=1), np.nanmin(z[:, :7], axis=1),
                      np.nanmean(z[:, 7:], axis=1), np.nanmax(z[:, 7:], axis=1),
                      np.nanmean(pressure_delta, axis=1), np.nanmean(flow_delta, axis=1)]
    additions = np.column_stack([delta, z, *aggregates, np.mean(~np.isfinite(baseline), axis=1)])
    extra_names = ([f"{s}__delta_vs_prior6h" for s in SENSOR_NAMES]
                   + [f"{s}__robust_z_vs_prior6h" for s in SENSOR_NAMES]
                   + ["pressure_abs_z_mean", "pressure_z_min", "flow_z_mean", "flow_z_max",
                      "pressure_delta_mean", "flow_delta_mean"]
                   + [f"{s}__prior6h_missing_fraction" for s in SENSOR_NAMES])
    result = np.column_stack([current, additions])
    result[~np.isfinite(result)] = np.nan
    return result, names + extra_names


def generate_v5(config: V5Config = V5Config()) -> dict[str, Any]:
    if config.scenarios < 60 or config.steps_per_scenario <= config.baseline_steps + config.window_steps:
        raise ValueError("need >=60 scenarios and enough steps for prior baseline and windows")
    if not np.isclose(config.train_fraction + config.validation_fraction + config.test_fraction, 1):
        raise ValueError("split fractions must sum to one")
    order_rng = np.random.default_rng(config.seed)
    specs = _build_specs(config, order_rng)
    signals: list[np.ndarray] = []
    rows = []
    for i, spec in enumerate(specs):
        scenario_id = f"v5-{i:05d}"
        rng = np.random.default_rng(config.seed + 100_003 * (i + 1))
        measured, meta = _simulate(config, rng, spec)
        signals.append(measured)
        event_step = meta["event_step"]
        rows.append({"scenario_id": scenario_id, "scenario_class": spec["kind"],
                     "severity": spec["severity"], "leak_mode": spec["mode"],
                     "event_step": event_step, "event_hour": None if event_step is None else event_step * config.sample_seconds / 3600,
                     **meta})
    splits = _split(rows, config)
    X, B, y, groups, starts = [], [], [], [], []
    for i, values in enumerate(signals):
        row = rows[i]
        for start in range(0, config.steps_per_scenario - config.window_steps + 1, config.window_stride_steps):
            # Enforce history warm-up so missing reference availability cannot
            # act as a proxy for the later synthetic event time.
            if start < config.baseline_steps:
                continue
            end = start + config.window_steps
            baseline_start = start - config.baseline_steps
            baseline = values[max(0, baseline_start):start]
            if len(baseline) < config.baseline_steps:
                padded = np.full((config.baseline_steps, values.shape[1]), np.nan, dtype=np.float32)
                if len(baseline): padded[-len(baseline):] = baseline
                baseline = padded
            X.append(values[start:end])
            B.append(baseline)
            y.append(int(row["event_step"] is not None and end > row["event_step"]))
            groups.append(row["scenario_id"])
            starts.append(start)
    return {
        "X_sequence": np.stack(X).astype(np.float32), "X_prior_baseline": np.stack(B).astype(np.float32),
        "y": np.asarray(y, dtype=np.int64), "groups": np.asarray(groups),
        "window_start_steps": np.asarray(starts, dtype=np.int32), "scenario_rows": rows,
        "scenario_splits": splits,
        "config": {"dataset_kind": "synthetic_simulation_only", "not_real_scada": True,
                   "generator": "JalRakshak v5 stochastic conservation-based steady-state surrogate",
                   "configuration": asdict(config), "sensor_names": list(SENSOR_NAMES),
                   "derived_topology_features": list(DERIVED_NAMES), "severity_diameter_mm": SEVERITY_DIAMETER_MM,
                   "assumptions": V5_ASSUMPTIONS},
    }
