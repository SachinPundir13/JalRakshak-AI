"""Private research adapter for the original EPyT-Flow LeakDB scenario ZIP layout.

This module only reads local private-staging files. It does not make predictions,
alter source CSVs, contact a database, or register a model.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
from typing import Any, Iterable

import numpy as np
import pandas as pd


NETWORKS = {"Net1", "Hanoi"}
CHANNEL_DIRS = {"Pressures": "pressure", "Flows": "flow", "Demands": "demand"}
TIMESTEP_SECONDS = 1800


@dataclass
class LoadedScenario:
    network_id: str
    scenario_id: int
    frame: pd.DataFrame
    scenario_metadata: dict[str, str]
    leak_events: list[dict[str, Any]]
    audit: dict[str, Any]
    series_hashes: dict[str, str]
    input_fingerprint: str

    @property
    def group_id(self) -> str:
        return f"{self.network_id}:{self.scenario_id}"


def _read_description_value(path: Path) -> dict[str, str]:
    raw = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    if not {"Description", "Value"}.issubset(raw.columns):
        # LeakDB exports sometimes pad CSV header names with spaces.
        raw.columns = [str(c).strip() for c in raw.columns]
    if not {"Description", "Value"}.issubset(raw.columns):
        raise ValueError(f"Expected Description/Value columns in {path}")
    return {
        str(row["Description"]).strip(): str(row["Value"]).strip()
        for _, row in raw.iterrows()
        if str(row["Description"]).strip()
    }


def _metadata_int(value: str, field: str, path: Path) -> int:
    try:
        parsed = float(value)
        if not np.isfinite(parsed) or parsed != int(parsed):
            raise ValueError
        return int(parsed)
    except (TypeError, ValueError):
        raise ValueError(f"Invalid integer {field}={value!r} in {path}") from None


def _read_events(scenario_dir: Path) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for path in sorted((scenario_dir / "Leaks").glob("*_info.csv")):
        raw = _read_description_value(path)
        if not raw:
            continue
        event: dict[str, Any] = {
            "source_file": path.relative_to(scenario_dir).as_posix(),
            "node_id": raw.get("Leak Node"),
            "leak_type": raw.get("Leak Type", "unknown").strip().lower(),
        }
        for source, target in (
            ("Leak Diameter", "diameter_m"),
            ("Leak Area", "area_m2"),
        ):
            if source in raw:
                try:
                    event[target] = float(raw[source])
                except ValueError:
                    event[target] = None
        for source, target in (
            ("Leak Start", "start_step"),
            ("Leak End", "end_step"),
            ("Peak Time", "peak_step"),
        ):
            if source in raw:
                event[target] = _metadata_int(raw[source], source, path)
        event["raw_metadata"] = raw
        events.append(event)
    return events


def _expected_label_indices(events: list[dict[str, Any]]) -> set[int]:
    """Return one-based CSV Index values implied by EPyT-Flow's zero-based labels.

    The published loader uses y[floor(start):ceil(end)] = 1. Since the archived
    Index column begins at 1, the expected exported interval is start+1..end.
    """
    expected: set[int] = set()
    for event in events:
        if "start_step" not in event or "end_step" not in event:
            continue
        start = event["start_step"]
        end = event["end_step"]
        if end < start:
            raise ValueError(f"Leak end precedes start in {event['source_file']}")
        expected.update(range(start + 1, end + 1))
    return expected


def _hash_array(values: np.ndarray) -> str:
    normalized = np.asarray(values, dtype="<f8")
    return hashlib.sha256(normalized.tobytes(order="C")).hexdigest()


def load_scenario(scenario_dir: str | Path) -> LoadedScenario:
    """Load one extracted ``{network}/Scenario-{id}`` into a wide ML-ready frame."""
    scenario_dir = Path(scenario_dir)
    match = re.fullmatch(r"Scenario-(\d+)", scenario_dir.name)
    if not match:
        raise ValueError(f"Unexpected LeakDB scenario folder name: {scenario_dir}")
    network_id = scenario_dir.parent.name
    if network_id not in NETWORKS:
        raise ValueError(f"Unsupported LeakDB network folder: {network_id}")
    scenario_id = int(match.group(1))

    # Some official individual ZIPs have a single Scenario-ID wrapper folder,
    # while the initially acquired examples have files directly at the root.
    if not (scenario_dir / "Labels.csv").is_file() and (
        scenario_dir / scenario_dir.name / "Labels.csv"
    ).is_file():
        scenario_dir = scenario_dir / scenario_dir.name

    labels_path = scenario_dir / "Labels.csv"
    timestamps_path = scenario_dir / "Timestamps.csv"
    if not labels_path.is_file() or not timestamps_path.is_file():
        raise FileNotFoundError(f"Missing Labels.csv or Timestamps.csv in {scenario_dir}")
    labels_df = pd.read_csv(labels_path, encoding="utf-8-sig")
    timestamps_df = pd.read_csv(timestamps_path, dtype={"Timestamp": str}, encoding="utf-8-sig")
    required = {"Index", "Label"}
    if not required.issubset(labels_df.columns):
        raise ValueError(f"Unexpected Labels.csv columns in {scenario_dir}")
    if not {"Index", "Timestamp"}.issubset(timestamps_df.columns):
        raise ValueError(f"Unexpected Timestamps.csv columns in {scenario_dir}")

    index = pd.to_numeric(timestamps_df["Index"], errors="raise").astype("int64")
    if index.duplicated().any() or not index.is_monotonic_increasing:
        raise ValueError(f"Timestamp Index must be unique and increasing in {scenario_dir}")
    labels_index = pd.to_numeric(labels_df["Index"], errors="raise").astype("int64")
    labels_values = pd.to_numeric(labels_df["Label"], errors="raise")
    if not labels_index.equals(index):
        raise ValueError(f"Label Index does not align with timestamps in {scenario_dir}")
    unique_labels = set(labels_values.unique().tolist())
    if not unique_labels.issubset({0, 0.0, 1, 1.0}):
        raise ValueError(f"LeakDB labels must be binary in {scenario_dir}: {unique_labels}")
    timestamps = timestamps_df["Timestamp"].astype(str)
    parsed_timestamps = pd.to_datetime(timestamps, errors="raise")
    if parsed_timestamps.duplicated().any() or not parsed_timestamps.is_monotonic_increasing:
        raise ValueError(f"Timestamps must be unique and increasing in {scenario_dir}")

    frame = pd.DataFrame(
        {
            "timestamp": timestamps,
            "timestamp_dt": parsed_timestamps,
            "sample_index": index,
            "network_id": network_id,
            "scenario_id": scenario_id,
            "label": labels_values.astype("uint8"),
        }
    )
    channel_values: dict[str, np.ndarray] = {}
    series_hashes: dict[str, str] = {}
    channel_count: dict[str, int] = {"pressure": 0, "flow": 0, "demand": 0}
    missing_values = 0
    invalid_numeric_values = 0
    for source_dir, modality in CHANNEL_DIRS.items():
        directory = scenario_dir / source_dir
        if not directory.is_dir():
            raise FileNotFoundError(f"Missing {source_dir} in {scenario_dir}")
        for path in sorted(directory.glob("*.csv")):
            channel_df = pd.read_csv(path, encoding="utf-8-sig")
            if not {"Index", "Value"}.issubset(channel_df.columns):
                raise ValueError(f"Unexpected {source_dir} CSV columns in {path}")
            channel_index = pd.to_numeric(channel_df["Index"], errors="raise").astype("int64")
            if not channel_index.equals(index):
                raise ValueError(f"{path} Index does not align with timestamps")
            numeric = pd.to_numeric(channel_df["Value"], errors="coerce")
            invalid = numeric.isna() & channel_df["Value"].notna()
            invalid_numeric_values += int(invalid.sum())
            missing_values += int(channel_df["Value"].isna().sum())
            if numeric.isna().any() or not np.isfinite(numeric.to_numpy(dtype=float)).all():
                raise ValueError(f"Missing/non-finite measurement in {path}")
            feature_name = f"{modality}__{path.stem}"
            values = numeric.to_numpy(dtype=np.float64, copy=True)
            channel_values[feature_name] = values
            channel_count[modality] += 1
            series_hashes[feature_name] = _hash_array(values)

    # Build the wide channel matrix in one operation rather than inserting
    # hundreds of blocks one at a time (which fragments pandas frames).
    if channel_values:
        frame = pd.concat(
            [frame, pd.DataFrame(channel_values, index=frame.index)],
            axis=1,
        )

    scenario_info_path = next(iter(sorted(scenario_dir.glob("Scenario-*_info.csv"))), None)
    scenario_metadata = _read_description_value(scenario_info_path) if scenario_info_path else {}
    events = _read_events(scenario_dir)
    actual_positive = set(index[labels_values.to_numpy(dtype=int) == 1].tolist())
    expected_positive = _expected_label_indices(events)
    direct_metadata_indices: set[int] = set()
    for event in events:
        if "start_step" in event and "end_step" in event:
            direct_metadata_indices.update(range(event["start_step"], event["end_step"] + 1))
    missing_labels = sorted(expected_positive - actual_positive)
    unexpected_labels = sorted(actual_positive - expected_positive)
    if not events and actual_positive:
        unexpected_labels = sorted(actual_positive)

    input_hasher = hashlib.sha256()
    input_hasher.update(network_id.encode("utf-8"))
    for name in sorted(series_hashes):
        input_hasher.update(name.encode("utf-8"))
        input_hasher.update(bytes.fromhex(series_hashes[name]))
    fingerprint = input_hasher.hexdigest()
    counts = labels_values.value_counts().to_dict()
    audit = {
        "group_id": f"{network_id}:{scenario_id}",
        "row_count": int(len(frame)),
        "label_counts": {str(int(key)): int(value) for key, value in counts.items()},
        "label_positive_index_range": (
            [min(actual_positive), max(actual_positive)] if actual_positive else None
        ),
        "expected_positive_index_range": (
            [min(expected_positive), max(expected_positive)] if expected_positive else None
        ),
        "missing_expected_label_count": len(missing_labels),
        "unexpected_label_count": len(unexpected_labels),
        "direct_metadata_interval_mismatch_count": len(
            direct_metadata_indices.symmetric_difference(actual_positive)
        ),
        "metadata_to_label_start_delta": (
            min(actual_positive) - min(event["start_step"] for event in events if "start_step" in event)
            if actual_positive and any("start_step" in event for event in events)
            else None
        ),
        "missing_expected_label_indices_sample": missing_labels[:20],
        "unexpected_label_indices_sample": unexpected_labels[:20],
        "channel_count": channel_count,
        "missing_values": missing_values,
        "invalid_numeric_values": invalid_numeric_values,
        "timestamp_start": str(timestamps.iloc[0]),
        "timestamp_end": str(timestamps.iloc[-1]),
        "timestamp_interval_seconds_unique": sorted(
            parsed_timestamps.diff().dropna().dt.total_seconds().unique().tolist()
        ),
    }
    return LoadedScenario(
        network_id=network_id,
        scenario_id=scenario_id,
        frame=frame,
        scenario_metadata=scenario_metadata,
        leak_events=events,
        audit=audit,
        series_hashes=series_hashes,
        input_fingerprint=fingerprint,
    )


def scenario_directories(staging_root: str | Path) -> list[Path]:
    extracted = Path(staging_root) / "extracted"
    # A component-by-component traversal is portable across Windows and POSIX;
    # backslashes in a glob pattern are not portable path separators.
    result = [
        scenario
        for network in extracted.iterdir()
        if network.is_dir() and network.name in NETWORKS
        for scenario in network.glob("Scenario-*")
        if scenario.is_dir()
    ] if extracted.is_dir() else []
    return sorted(result, key=lambda p: (p.parent.name, int(p.name.split("-")[-1])))


def audit_scenarios(scenarios: Iterable[LoadedScenario]) -> dict[str, Any]:
    scenarios = list(scenarios)
    fingerprints: dict[str, list[str]] = {}
    trace_occurrences: dict[str, list[dict[str, str]]] = {}
    event_type_counts: dict[str, int] = {}
    for scenario in scenarios:
        fingerprints.setdefault(scenario.input_fingerprint, []).append(scenario.group_id)
        for channel, digest in scenario.series_hashes.items():
            trace_occurrences.setdefault(digest, []).append(
                {"channel": channel, "group_id": scenario.group_id}
            )
        event_types = {event.get("leak_type", "unknown") for event in scenario.leak_events}
        category = "normal" if not event_types else (next(iter(event_types)) if len(event_types) == 1 else "mixed")
        event_type_counts[category] = event_type_counts.get(category, 0) + 1
    exact_duplicates = [
        {"fingerprint": digest, "group_ids": sorted(group_ids)}
        for digest, group_ids in fingerprints.items()
        if len(group_ids) > 1
    ]
    repeated_channel_series = [
        {
            "sha256": digest,
            "channels": sorted({row["channel"] for row in occurrences}),
            "group_ids": sorted({row["group_id"] for row in occurrences}),
            "occurrences": sorted(occurrences, key=lambda row: (row["group_id"], row["channel"])),
        }
        for digest, occurrences in trace_occurrences.items()
        if len({(row["group_id"], row["channel"]) for row in occurrences}) > 1
    ]
    return {
        "scenario_count": len(scenarios),
        "group_ids": sorted(s.group_id for s in scenarios),
        "class_scenario_counts": event_type_counts,
        "exact_duplicate_scenario_groups": exact_duplicates,
        "repeated_channel_series": repeated_channel_series,
        "label_mismatch_scenarios": [
            s.group_id
            for s in scenarios
            if s.audit["missing_expected_label_count"] or s.audit["unexpected_label_count"]
        ],
        "scenario_audits": [s.audit for s in scenarios],
    }


def export_scenario_npz(scenario: LoadedScenario, target: str | Path) -> Path:
    """Write a non-destructive, compressed numeric bundle plus JSON metadata."""
    target = Path(target)
    if target.suffix != ".npz":
        raise ValueError("Processed LeakDB bundles must use the .npz suffix")
    metadata_path = target.with_suffix(".metadata.json")
    if target.exists() or metadata_path.exists():
        raise FileExistsError(f"Refusing to overwrite processed LeakDB data or metadata: {target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    columns = [c for c in scenario.frame.columns if c.startswith(("pressure__", "flow__", "demand__"))]
    modalities = {
        "pressure": [c for c in columns if c.startswith("pressure__")],
        "flow": [c for c in columns if c.startswith("flow__")],
        "demand": [c for c in columns if c.startswith("demand__")],
    }
    np.savez_compressed(
        target,
        timestamps=scenario.frame["timestamp"].to_numpy(dtype=str),
        sample_index=scenario.frame["sample_index"].to_numpy(dtype=np.int64),
        labels=scenario.frame["label"].to_numpy(dtype=np.uint8),
        measurements=scenario.frame[columns].to_numpy(dtype=np.float64),
        feature_names=np.asarray(columns, dtype=str),
        pressure_features=np.asarray(modalities["pressure"], dtype=str),
        flow_features=np.asarray(modalities["flow"], dtype=str),
        demand_features=np.asarray(modalities["demand"], dtype=str),
        network_id=np.asarray([scenario.network_id], dtype=str),
        scenario_id=np.asarray([scenario.scenario_id], dtype=np.int64),
    )
    metadata_path.write_text(
        json.dumps(
            {
                "group_id": scenario.group_id,
                "scenario_metadata": scenario.scenario_metadata,
                "leak_events": scenario.leak_events,
                "audit": scenario.audit,
                "source_measurement_fingerprint": scenario.input_fingerprint,
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    return target

