"""Configurable physics-informed *synthetic* distribution-network SCADA generator.

This is a randomized hydraulic surrogate, not EPANET and not measured utility data.
The model uses a small tree, mass balance, Hazen-Williams head loss, and an
orifice-style leak discharge approximation. Its assumptions are exported with every
run so synthetic performance cannot be confused with real-world validation.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

import numpy as np


SENSOR_NAMES = (
    "P_A", "P_B", "P_C", "P_D", "P_E", "P_F", "P_G",
    "Q_TRUNK", "Q_NORTH", "Q_SOUTH", "Q_NORTH_WEST", "Q_SOUTH_EAST",
)
DERIVED_NAMES = (
    "DP_A_B", "DP_A_C", "DP_B_D", "DP_B_E", "DP_C_F", "DP_C_G",
    "FLOW_RESIDUAL_TRUNK", "FLOW_RESIDUAL_NORTH", "FLOW_RESIDUAL_SOUTH",
)
PRESSURE_COUNT = 7
EDGES = (
    ("trunk", None, "A", (0, 1, 2, 3)),
    ("north", "A", "B", (0, 1)),
    ("south", "A", "C", (2, 3)),
    ("north_west", "B", "D", (0,)),
    ("north_east", "B", "E", (1,)),
    ("south_west", "C", "F", (2,)),
    ("south_east", "C", "G", (3,)),
)
FLOW_SENSOR_EDGES = ("trunk", "north", "south", "north_west", "south_east")
SEVERITY_DIAMETER_MM = {
    "small": (1.2, 3.0),
    "medium": (3.2, 8.0),
    "large": (8.2, 18.0),
}


@dataclass(frozen=True)
class GeneratorConfig:
    seed: int = 20261130
    scenarios: int = 600
    steps_per_scenario: int = 576  # 48 hours at five-minute cadence
    sample_seconds: int = 300
    window_steps: int = 24  # two-hour observation window
    window_stride_steps: int = 12  # one-hour cadence
    event_step: int = 288  # event begins at hour 24
    normal_fraction: float = 0.60
    multiple_leak_probability: float = 0.20
    max_sensors_failed_per_scenario: int = 2
    sensor_failure_scenario_probability: float = 0.12  # independent per-channel chance before the per-scenario cap
    pump_disturbance_probability: float = 0.15
    train_fraction: float = 0.60
    validation_fraction: float = 0.20
    test_fraction: float = 0.20


ASSUMPTIONS: tuple[str, ...] = (
    "The network is a seven-edge tree with one supply node, two branches, and four demand terminals; topology is illustrative.",
    "Instantaneous demands are independently randomized per terminal around a diurnal profile with morning/evening peaks, smooth variation, and short demand pulses.",
    "Pressure head is propagated from a randomized reservoir/pump head using Hazen-Williams head loss with randomized length, diameter, and roughness.",
    "Leak discharge uses q = Cd * hole_area * sqrt(2*g*pressure_head), with Cd randomized around 0.62; a few scenarios contain two simultaneous leaks.",
    "Leak diameter bands are synthetic only: small 1.2-3.0 mm, medium 3.2-8.0 mm, large 8.2-18.0 mm. These are not operational severity standards.",
    "Events begin at 24 hours. Sudden events reach full discharge immediately; gradual events ramp linearly over a randomized 3-12 hours.",
    "Pressure/flow sensor channels are sampled every five minutes. Channel calibration offsets, Gaussian measurement noise, spikes, drift, dropouts, and stuck-at failures are randomly applied independently of leak class.",
    "Some scenarios, independent of leak class, include a pump-head disturbance. Demand/noise/network parameters are randomized independently for each scenario.",
    "This simplified steady-state surrogate omits water hammer, transient wave propagation, control-system logic, tank dynamics, complex loops, real calibration, and EPANET validation.",
    "Synthetic labels describe generator events exactly; they do not represent labels from a water utility or establish real-world detection accuracy.",
)


def generation_manifest(config: GeneratorConfig) -> dict[str, Any]:
    return {
        "dataset_kind": "synthetic_simulation_only",
        "generator": "JalRakshak randomized hydraulic tree surrogate",
        "configuration": asdict(config),
        "sensor_names": list(SENSOR_NAMES),
        "derived_topology_features": list(DERIVED_NAMES),
        "pressure_channels": list(SENSOR_NAMES[:PRESSURE_COUNT]),
        "flow_channels": list(SENSOR_NAMES[PRESSURE_COUNT:]),
        "severity_diameter_mm": SEVERITY_DIAMETER_MM,
        "assumptions": list(ASSUMPTIONS),
        "not_real_scada": True,
    }


def augment_network_signals(windows: np.ndarray) -> np.ndarray:
    """Append topology-aware pressure gradients and flow-balance residuals."""
    values = np.asarray(windows, dtype=np.float32)
    if values.shape[-1] != len(SENSOR_NAMES):
        raise ValueError("expected the 12 base SCADA channels")
    pressure = values[..., :PRESSURE_COUNT]
    flow = values[..., PRESSURE_COUNT:]
    pressure_drop = np.stack([
        pressure[..., 0] - pressure[..., 1], pressure[..., 0] - pressure[..., 2],
        pressure[..., 1] - pressure[..., 3], pressure[..., 1] - pressure[..., 4],
        pressure[..., 2] - pressure[..., 5], pressure[..., 2] - pressure[..., 6],
    ], axis=-1)
    flow_residual = np.stack([
        flow[..., 0] - flow[..., 1] - flow[..., 2],
        flow[..., 1] - flow[..., 3],
        flow[..., 2] - flow[..., 4],
    ], axis=-1)
    return np.concatenate([values, pressure_drop, flow_residual], axis=-1)


def _diurnal_demand(rng: np.random.Generator, n: int, step_seconds: int, base: np.ndarray) -> np.ndarray:
    hour = (np.arange(n) * step_seconds / 3600.0) % 24.0
    channels: list[np.ndarray] = []
    for level in base:
        shift = rng.uniform(-1.2, 1.2)
        morning = np.exp(-0.5 * (((hour - (7.2 + shift)) / 1.8) ** 2))
        evening = np.exp(-0.5 * (((hour - (19.3 + shift)) / 2.2) ** 2))
        profile = 0.38 + 0.70 * morning + 0.82 * evening
        noise = np.zeros(n, dtype=float)
        innovations = rng.normal(0.0, 0.035, size=n)
        for i in range(1, n):
            noise[i] = 0.94 * noise[i - 1] + innovations[i]
        demand = level * profile * np.maximum(0.55, 1.0 + noise)
        # A small number of short, non-leak demand pulses are useful confounders.
        for _ in range(rng.poisson(2.0)):
            start = int(rng.integers(0, n))
            width = int(rng.integers(2, 13))
            demand[start:min(n, start + width)] *= rng.uniform(1.15, 1.65)
        channels.append(demand)
    return np.column_stack(channels)


def _head_loss(flow_m3s: np.ndarray, length_m: float, diameter_m: float, roughness: float) -> np.ndarray:
    q = np.maximum(flow_m3s, 0.0)
    return 10.67 * length_m * np.power(q, 1.852) / (np.power(roughness, 1.852) * np.power(diameter_m, 4.87))


def _simulate_hydraulics(
    rng: np.random.Generator,
    config: GeneratorConfig,
    scenario: dict[str, Any],
) -> tuple[np.ndarray, int]:
    n = config.steps_per_scenario
    demand_base = rng.uniform(0.0010, 0.0031, size=4)  # m^3/s per terminal at profile scale
    demands = _diurnal_demand(rng, n, config.sample_seconds, demand_base)

    source_head = rng.uniform(36.0, 62.0)
    time_hours = np.arange(n) * config.sample_seconds / 3600.0
    daily_pump = 0.7 * np.sin(2 * np.pi * (time_hours - rng.uniform(0, 24)) / 24)
    source_noise = np.zeros(n, dtype=float)
    innovations = rng.normal(0.0, rng.uniform(0.08, 0.22), size=n)
    for i in range(1, n):
        source_noise[i] = 0.985 * source_noise[i - 1] + innovations[i]
    source = source_head + daily_pump + source_noise
    if rng.random() < config.pump_disturbance_probability:
        begin = int(rng.integers(config.steps_per_scenario // 5, config.steps_per_scenario * 4 // 5))
        duration = int(rng.integers(6, 36))
        source[begin:min(n, begin + duration)] += rng.choice([-1.0, 1.0]) * rng.uniform(2.0, 8.0)

    pipes: dict[str, tuple[float, float, float]] = {}
    for name, _parent, _child, _leaves in EDGES:
        pipes[name] = (float(rng.uniform(120, 900)), float(rng.uniform(0.12, 0.36)), float(rng.uniform(105, 145)))

    leaks = scenario["leaks"]
    leak_flows = np.zeros((len(leaks), n), dtype=float)
    for j, leak in enumerate(leaks):
        diameter_m = leak["hole_diameter_mm"] / 1000.0
        elapsed_h = np.maximum(0.0, time_hours - config.event_step * config.sample_seconds / 3600.0)
        if leak["mode"] == "sudden":
            ramp = (time_hours >= config.event_step).astype(float)
        else:
            ramp = np.clip(elapsed_h / leak["ramp_hours"], 0.0, 1.0)
        leak_flows[j] = 0.62 * (np.pi * (diameter_m / 2.0) ** 2) * np.sqrt(2 * 9.80665 * source) * ramp

    edge_flow: dict[str, np.ndarray] = {}
    node_head: dict[str, np.ndarray] = {}
    for _ in range(4):
        for name, _parent, _child, leaves in EDGES:
            q = demands[:, list(leaves)].sum(axis=1)
            for j, leak in enumerate(leaks):
                if name in leak["upstream_edges"]:
                    q = q + leak_flows[j]
            edge_flow[name] = q
        node_head = {}
        for name, parent, child, _leaves in EDGES:
            parent_pressure = source if parent is None else node_head[parent]
            length_m, diameter_m, roughness = pipes[name]
            node_head[child] = parent_pressure - _head_loss(edge_flow[name], length_m, diameter_m, roughness)
        for j, leak in enumerate(leaks):
            diameter_m = leak["hole_diameter_mm"] / 1000.0
            head = np.maximum(node_head[leak["node"]], 2.0)
            elapsed_h = np.maximum(0.0, time_hours - config.event_step * config.sample_seconds / 3600.0)
            ramp = ((time_hours >= config.event_step).astype(float) if leak["mode"] == "sudden"
                    else np.clip(elapsed_h / leak["ramp_hours"], 0.0, 1.0))
            leak_flows[j] = 0.62 * (np.pi * (diameter_m / 2.0) ** 2) * np.sqrt(2 * 9.80665 * head) * ramp

    pressure = np.column_stack([node_head[name] for name in ("A", "B", "C", "D", "E", "F", "G")])
    flow = np.column_stack([edge_flow[name] for name in FLOW_SENSOR_EDGES])
    physical = np.column_stack([pressure, flow])

    # Random calibration error and sensor faults are independent of labels.
    fault_count = min(
        config.max_sensors_failed_per_scenario,
        int(rng.binomial(physical.shape[1], config.sensor_failure_scenario_probability)),
    )
    failed_channels = set(rng.choice(physical.shape[1], size=fault_count, replace=False).tolist()) if fault_count else set()
    for channel in range(physical.shape[1]):
        signal = physical[:, channel]
        if channel < PRESSURE_COUNT:
            sigma = rng.uniform(0.035, 0.28)
            calibration = rng.normal(0.0, 0.25)
            drift = np.linspace(0.0, rng.normal(0.0, 0.15), n)
            signal = signal + calibration + drift + rng.normal(0.0, sigma, n)
            spike_sigma = sigma
        else:
            sigma = max(0.000015, float(np.nanmedian(np.abs(signal))) * rng.uniform(0.012, 0.055))
            calibration = rng.uniform(0.97, 1.03)
            signal = signal * calibration + rng.normal(0.0, sigma, n)
            spike_sigma = sigma
        for _ in range(rng.poisson(0.7)):
            at = int(rng.integers(0, n))
            signal[at] += rng.choice([-1.0, 1.0]) * rng.uniform(4, 10) * spike_sigma
        if channel in failed_channels:
            fail_start = int(rng.integers(0, n - 12))
            fail_length = int(rng.integers(2, 13))
            fail_kind = rng.choice(["dropout", "stuck", "drift"])
            if fail_kind == "dropout":
                signal[fail_start:fail_start + fail_length] = np.nan
            elif fail_kind == "stuck":
                signal[fail_start:fail_start + fail_length] = signal[fail_start]
            else:
                signal[fail_start:fail_start + fail_length] += np.linspace(0.0, 6 * spike_sigma, fail_length)
        physical[:, channel] = signal
    return physical.astype(np.float32), len(failed_channels)


def _scenario_specs(config: GeneratorConfig) -> list[dict[str, Any]]:
    normal_count = round(config.scenarios * config.normal_fraction)
    leak_count = config.scenarios - normal_count
    combinations = [(severity, mode) for severity in SEVERITY_DIAMETER_MM for mode in ("sudden", "gradual")]
    each = leak_count // len(combinations)
    remainder = leak_count % len(combinations)
    specs: list[dict[str, Any]] = [{"scenario_class": "normal", "severity": "none", "mode": "none"} for _ in range(normal_count)]
    for i, (severity, mode) in enumerate(combinations):
        count = each + int(i < remainder)
        specs.extend({"scenario_class": "leak", "severity": severity, "mode": mode} for _ in range(count))
    return specs


def generate_dataset(config: GeneratorConfig = GeneratorConfig()) -> dict[str, Any]:
    """Return grouped, overlapping windows; split by scenario before fitting any model."""
    if config.scenarios < 30 or config.steps_per_scenario <= config.event_step + config.window_steps:
        raise ValueError("configuration needs at least 30 scenarios and enough post-event samples")
    if not np.isclose(config.train_fraction + config.validation_fraction + config.test_fraction, 1.0):
        raise ValueError("split fractions must sum to one")
    seed_rng = np.random.default_rng(config.seed)
    specs = _scenario_specs(config)
    rng_order = seed_rng.permutation(len(specs))
    specs = [specs[int(i)] for i in rng_order]

    scenario_signals: list[np.ndarray] = []
    scenario_rows: list[dict[str, Any]] = []
    for scenario_index, spec in enumerate(specs):
        rng = np.random.default_rng(config.seed + 100_003 * (scenario_index + 1))
        spec = dict(spec)
        leak_rows: list[dict[str, Any]] = []
        if spec["scenario_class"] == "leak":
            count = 2 if rng.random() < config.multiple_leak_probability else 1
            edges = rng.choice(len(EDGES), size=count, replace=False)
            low, high = SEVERITY_DIAMETER_MM[spec["severity"]]
            for edge_index in edges:
                name, _parent, node, _leaves = EDGES[int(edge_index)]
                # A leak adds flow on itself and every upstream edge whose
                # downstream demand set contains the leaking edge's subtree.
                leak_leaves = set(next(edge[3] for edge in EDGES if edge[0] == name))
                ancestors = [edge[0] for edge in EDGES if set(edge[3]).issuperset(leak_leaves)]
                leak_rows.append({
                    "edge": name,
                    "node": node,
                    "upstream_edges": ancestors,
                    "hole_diameter_mm": float(rng.uniform(low, high)),
                    "mode": spec["mode"],
                    "ramp_hours": float(rng.uniform(3.0, 12.0)) if spec["mode"] == "gradual" else 0.0,
                })
        spec["leaks"] = leak_rows
        signals, sensor_failure_count = _simulate_hydraulics(rng, config, spec)
        scenario_signals.append(signals)
        scenario_rows.append({
            "scenario_id": f"sim-{scenario_index:05d}",
            "scenario_class": spec["scenario_class"],
            "severity": spec["severity"],
            "leak_mode": spec["mode"],
            "leak_count": len(leak_rows),
            "network_seed": config.seed + 100_003 * (scenario_index + 1),
            "sensor_failure_count": sensor_failure_count,
        })

    # Assign complete scenarios to one split, stratified by scenario class.
    split_by_id: dict[int, str] = {}
    for stratum in sorted({(r["scenario_class"], r["severity"], r["leak_mode"]) for r in scenario_rows}):
        indices = np.asarray([i for i, row in enumerate(scenario_rows)
                              if (row["scenario_class"], row["severity"], row["leak_mode"]) == stratum])
        indices = np.random.default_rng(config.seed + len(stratum) * 7 + sum(map(ord, stratum[1]))).permutation(indices)
        n = len(indices)
        n_train = int(n * config.train_fraction)
        n_val = int(n * config.validation_fraction)
        for index in indices[:n_train]:
            split_by_id[int(index)] = "train"
        for index in indices[n_train:n_train + n_val]:
            split_by_id[int(index)] = "validation"
        for index in indices[n_train + n_val:]:
            split_by_id[int(index)] = "test"

    sequences: list[np.ndarray] = []
    labels: list[int] = []
    groups: list[str] = []
    window_start_steps: list[int] = []
    for scenario_index, signals in enumerate(scenario_signals):
        row = scenario_rows[scenario_index]
        for start in range(0, config.steps_per_scenario - config.window_steps + 1, config.window_stride_steps):
            end = start + config.window_steps
            positive = int(row["scenario_class"] == "leak" and start >= config.event_step)
            sequences.append(signals[start:end])
            labels.append(positive)
            groups.append(row["scenario_id"])
            window_start_steps.append(start)
    return {
        "X_sequence": np.stack(sequences).astype(np.float32),
        "y": np.asarray(labels, dtype=np.int64),
        "groups": np.asarray(groups),
        "window_start_steps": np.asarray(window_start_steps, dtype=np.int32),
        "scenario_rows": scenario_rows,
        "scenario_splits": {scenario_rows[i]["scenario_id"]: split for i, split in split_by_id.items()},
        "config": generation_manifest(config),
    }
