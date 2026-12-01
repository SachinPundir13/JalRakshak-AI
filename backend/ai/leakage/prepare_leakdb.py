"""Create private, scenario-grouped ML-ready LeakDB bundles and split manifest."""
from __future__ import annotations

import csv
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path
import sys
from typing import Any

from ai.leakage.leakdb_adapter import (
    LoadedScenario,
    audit_scenarios,
    export_scenario_npz,
    load_scenario,
    scenario_directories,
)


def _size_bin(diameter: float) -> str:
    if diameter < 0.06:
        return "small"
    if diameter < 0.12:
        return "medium"
    return "large"


def _validate_selected_metadata(scenario: LoadedScenario, expected: dict[str, Any]) -> None:
    actual = scenario.leak_events
    if expected["kind"] == "normal":
        if actual:
            raise ValueError(f"Official selection says normal but archive has events: {scenario.group_id}")
        positive = scenario.audit["label_counts"].get("1", 0)
        if positive:
            raise ValueError(f"No-event scenario has positive leak labels: {scenario.group_id}")
        return
    if len(actual) != 1:
        raise ValueError(f"Expected one independent event in {scenario.group_id}; archive has {len(actual)}")
    event = actual[0]
    if event.get("leak_type") != expected["leak_type"]:
        raise ValueError(f"Leak type differs between source metadata and archive: {scenario.group_id}")
    if not math.isclose(float(event.get("diameter_m", math.nan)), expected["leak_diameter_m"], rel_tol=0, abs_tol=1e-9):
        raise ValueError(f"Leak diameter differs between source metadata and archive: {scenario.group_id}")
    if event.get("node_id") != expected["leak_node_id"]:
        raise ValueError(f"Leak node differs between source metadata and archive: {scenario.group_id}")
    if event.get("start_step") != expected["event_start_step"] or event.get("end_step") != expected["event_end_step"]:
        raise ValueError(f"Leak event interval differs between source metadata and archive: {scenario.group_id}")
    if not scenario.audit["label_counts"].get("1", 0):
        raise ValueError(f"Leak event exists but Labels.csv contains no positives: {scenario.group_id}")


def _targets(stratum: str, n: int) -> dict[str, int]:
    if stratum.endswith(":normal"):
        if n == 25:
            return {"train": 16, "validation": 5, "test": 4}
        train = max(1, round(n * 0.64))
        validation = max(1, round(n * 0.2))
        test = n - train - validation
        if test < 1:
            test = 1
            train -= 1
        return {"train": train, "validation": validation, "test": test}
    if n >= 3:
        return {"train": n - 2, "validation": 1, "test": 1}
    raise ValueError(f"Stratum {stratum} has fewer than three independent scenario groups")


def _grouped_splits(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    included = [row for row in records if not row.get("exclude_from_split", False)]
    excluded = [row for row in records if row.get("exclude_from_split", False)]
    by_fingerprint: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in included:
        by_fingerprint[row["input_fingerprint"]].append(row)
    for fingerprint, members in by_fingerprint.items():
        strata = {row["stratum"] for row in members}
        if len(strata) > 1:
            groups = [row["group_id"] for row in members]
            raise ValueError(f"Identical measurement matrices cross labels/strata; manual leakage adjudication required: {groups}")

    by_stratum: dict[str, list[list[dict[str, Any]]]] = defaultdict(list)
    for members in by_fingerprint.values():
        scope = f"{members[0]['network_id']}:{members[0]['stratum']}"
        by_stratum[scope].append(members)

    assignments: dict[str, str] = {}
    for stratum, components in sorted(by_stratum.items()):
        count = sum(len(component) for component in components)
        targets = _targets(stratum, count)
        order = sorted(
            components,
            key=lambda component: hashlib.sha256(
                (stratum + "|" + "|".join(sorted(row["group_id"] for row in component))).encode()
            ).hexdigest(),
        )
        current = {split: 0 for split in targets}
        for component in order:
            split = max(targets, key=lambda candidate: (targets[candidate] - current[candidate], candidate == "train"))
            for row in component:
                assignments[row["group_id"]] = split
            current[split] += len(component)

    result = []
    for row in included:
        item = dict(row)
        item["split"] = assignments[row["group_id"]]
        item["duplicate_component_size"] = len(by_fingerprint[row["input_fingerprint"]])
        result.append(item)
    if len(assignments) != len(included):
        raise AssertionError("Every scenario group must be assigned exactly once")
    result.extend({**row, "split": "excluded_label_review", "duplicate_component_size": 1} for row in excluded)
    return result


def prepare(staging: Path) -> dict[str, Any]:
    plan_path = staging / "expansion_plan_v1.json"
    plan = json.loads(plan_path.read_text(encoding="utf-8-sig"))
    selected = {row["group_id"]: row for row in plan["scenario_selection"]}
    directories = scenario_directories(staging)
    observed = {f"{path.parent.name}:{int(path.name.split('-')[-1])}": path for path in directories}
    if len(selected) != len(plan["scenario_selection"]) or set(selected) != set(observed):
        raise ValueError(
            f"Selected/extracted scenario mismatch: expected={len(selected)} actual={len(observed)} "
            f"missing={sorted(set(selected)-set(observed))[:20]} extra={sorted(set(observed)-set(selected))[:20]}"
        )
    processed = staging / "processed_npz_v2"
    if processed.exists():
        raise FileExistsError(f"Processed output already exists; refusing overwrite: {processed}")
    processed.mkdir(parents=True)

    summaries: list[LoadedScenario] = []
    records: list[dict[str, Any]] = []
    scenario_label_counts = Counter()
    total_rows = 0
    for group_id, path in sorted(observed.items()):
        scenario = load_scenario(path)
        metadata = selected[group_id]
        _validate_selected_metadata(scenario, metadata)
        target = processed / f"{scenario.network_id}_Scenario-{scenario.scenario_id}.npz"
        export_scenario_npz(scenario, target)
        with __import__("numpy").load(target, allow_pickle=False) as bundle:
            if int(bundle["measurements"].shape[0]) != scenario.audit["row_count"]:
                raise ValueError(f"Processed bundle row count mismatch for {group_id}")
        scenario_label_counts.update(scenario.audit["label_counts"])
        total_rows += scenario.audit["row_count"]
        event = scenario.leak_events[0] if scenario.leak_events else {}
        stratum = "normal" if not event else f"{event['leak_type']}_{_size_bin(float(event['diameter_m']))}"
        records.append({
            "group_id": group_id,
            "network_id": scenario.network_id,
            "scenario_id": scenario.scenario_id,
            "stratum": stratum,
            "event_count": len(scenario.leak_events),
            "leak_type": event.get("leak_type"),
            "leak_node_id": event.get("node_id"),
            "leak_diameter_m": event.get("diameter_m"),
            "row_count": scenario.audit["row_count"],
            "normal_label_rows": scenario.audit["label_counts"].get("0", 0),
            "leak_label_rows": scenario.audit["label_counts"].get("1", 0),
            "label_start_mismatch_count": scenario.audit["unexpected_label_count"],
            "label_missing_count": scenario.audit["missing_expected_label_count"],
            "input_fingerprint": scenario.input_fingerprint,
            "processed_bundle": target.relative_to(staging).as_posix(),
            "channel_counts": scenario.audit["channel_count"],
        })
        # Keep only the compact audit/hash record; release the wide signal frame.
        scenario.frame = scenario.frame.iloc[0:0]
        summaries.append(scenario)

    duplicate_audit = audit_scenarios(summaries)
    split_records = _grouped_splits(records)
    split_manifest = staging / "scenario_split_manifest_v1.csv"
    fields = [
        "group_id", "network_id", "scenario_id", "split", "stratum", "event_count",
        "leak_type", "leak_node_id", "leak_diameter_m", "row_count", "normal_label_rows",
        "leak_label_rows", "label_start_mismatch_count", "label_missing_count",
        "input_fingerprint", "duplicate_component_size", "processed_bundle", "channel_counts",
    ]
    if split_manifest.exists():
        raise FileExistsError(f"Refusing to overwrite split manifest: {split_manifest}")
    with split_manifest.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in sorted(split_records, key=lambda item: item["group_id"]):
            output = {key: row.get(key) for key in fields}
            output["channel_counts"] = json.dumps(output["channel_counts"], sort_keys=True)
            writer.writerow(output)

    split_counts = Counter(row["split"] for row in split_records)
    split_strata = {
        split: dict(Counter(row["stratum"] for row in split_records if row["split"] == split))
        for split in ("train", "validation", "test")
    }
    report = {
        "dataset": "LeakDB original individual scenario archives (EPyT-Flow documented route)",
        "source_record": "https://zenodo.org/records/13985057",
        "metadata_sha256": plan["metadata_sha256"],
        "plan_group_count": len(selected),
        "actual_group_count": len(records),
        "total_rows": total_rows,
        "label_rows": {str(key): int(value) for key, value in sorted(scenario_label_counts.items())},
        "scenario_stratum_counts": dict(Counter(row["stratum"] for row in records)),
        "network_counts": dict(Counter(row["network_id"] for row in records)),
        "split_group_counts": dict(split_counts),
        "split_strata": split_strata,
        "scenario_group_is_indivisible": True,
        "duplicate_audit": duplicate_audit,
        "label_boundary_mismatch_groups": [
            row["group_id"] for row in records
            if row["label_start_mismatch_count"] or row["label_missing_count"]
        ],
        "bundle_format": "one compressed NPZ per scenario; timestamps/index/labels/features stored separately; JSON metadata sidecar",
        "processed_directory": processed.relative_to(staging).as_posix(),
        "split_manifest": split_manifest.name,
        "training_performed": False,
    }
    audit_path = staging / "expanded_data_audit_v1.json"
    if audit_path.exists():
        raise FileExistsError(f"Refusing to overwrite data audit: {audit_path}")
    audit_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


def main() -> None:
    staging = Path(sys.argv[1] if len(sys.argv) > 1 else "../dataset/private_staging/leakdb").resolve()
    print(json.dumps(prepare(staging), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
