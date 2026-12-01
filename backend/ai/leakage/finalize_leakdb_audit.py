"""Recompute label-boundary audit and leakage-safe splits from private bundles."""
from __future__ import annotations

import csv
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import numpy as np

from ai.leakage.prepare_leakdb import _grouped_splits


def _hash_series(values: np.ndarray) -> str:
    return hashlib.sha256(np.asarray(values, dtype="<f8").tobytes(order="C")).hexdigest()


def finalize(staging: Path) -> dict:
    prior = json.loads((staging / "expanded_data_audit_v1.json").read_text(encoding="utf-8"))
    with (staging / "scenario_split_manifest_v1.csv").open(newline="", encoding="utf-8-sig") as handle:
        prior_rows = list(csv.DictReader(handle))
    rows_by_id = {row["group_id"]: row for row in prior_rows}
    label_counts = Counter()
    alignment = []
    fingerprints: dict[str, list[str]] = defaultdict(list)
    duplicate_traces: dict[str, list[tuple[str, str]]] = defaultdict(list)

    for group_id, row in sorted(rows_by_id.items()):
        network, scenario_text = group_id.split(":")
        scenario_id = int(scenario_text)
        folder = staging / "extracted" / network / f"Scenario-{scenario_id}"
        data_dir = folder / folder.name if not (folder / "Labels.csv").is_file() else folder
        bundle_path = staging / row["processed_bundle"]
        sidecar = json.loads(bundle_path.with_suffix(".metadata.json").read_text(encoding="utf-8"))
        events = sidecar.get("leak_events", [])
        labels: list[tuple[int, int]] = []
        with (data_dir / "Labels.csv").open(newline="", encoding="utf-8-sig") as handle:
            for record in csv.DictReader(handle):
                labels.append((int(record["Index"]), int(float(record["Label"]))))
        positive_indices = [index for index, label in labels if label == 1]
        label_counts.update(str(label) for _, label in labels)
        starts = []
        if events and positive_indices:
            start_step = int(events[0]["start_step"])
            end_step = int(events[0]["end_step"])
            starts = [positive_indices[0] - start_step]
            direct_expected = set(range(start_step, end_step + 1))
            zero_based_export_expected = set(range(start_step + 1, end_step + 1))
            actual = set(positive_indices)
            direct_mismatches = len(direct_expected.symmetric_difference(actual))
            exporter_mismatches = len(zero_based_export_expected.symmetric_difference(actual))
        else:
            start_step = end_step = None
            direct_mismatches = exporter_mismatches = len(positive_indices)
        # Count contiguous positive-label intervals to flag labels extending well
        # outside their single recorded event interval.
        run_starts = [value for pos, value in enumerate(positive_indices) if pos == 0 or value != positive_indices[pos - 1] + 1]
        start_delta = starts[0] if starts else None
        severe = bool(events and (abs(start_delta) > 5 or direct_mismatches > 20))
        row["metadata_start_step"] = start_step
        row["metadata_end_step"] = end_step
        row["label_first_positive_index"] = positive_indices[0] if positive_indices else None
        row["label_last_positive_index"] = positive_indices[-1] if positive_indices else None
        row["label_start_delta_from_metadata"] = start_delta
        row["label_contiguous_positive_runs"] = len(run_starts)
        row["direct_metadata_interval_mismatch_count"] = direct_mismatches
        row["exporter_zero_based_slice_mismatch_count"] = exporter_mismatches
        row["label_quality"] = "manual_review" if severe else "usable_with_boundary_convention_note"
        row["exclude_from_split"] = severe
        row["input_fingerprint"] = sidecar["source_measurement_fingerprint"]
        fingerprints[row["input_fingerprint"]].append(group_id)
        alignment.append({
            "group_id": group_id,
            "leak_type": row["leak_type"],
            "metadata_start_step": start_step,
            "label_first_positive_index": positive_indices[0] if positive_indices else None,
            "start_delta": start_delta,
            "metadata_end_step": end_step,
            "label_last_positive_index": positive_indices[-1] if positive_indices else None,
            "contiguous_positive_runs": len(run_starts),
            "direct_metadata_interval_mismatch_count": direct_mismatches,
            "exporter_zero_based_slice_mismatch_count": exporter_mismatches,
            "review_status": row["label_quality"],
        })

        with np.load(bundle_path, allow_pickle=False) as bundle:
            matrix = bundle["measurements"]
            names = bundle["feature_names"].tolist()
            for index, name in enumerate(names):
                duplicate_traces[_hash_series(matrix[:, index])].append((group_id, name))

    exact_measurement_duplicates = [
        {"fingerprint": fingerprint, "group_ids": sorted(group_ids)}
        for fingerprint, group_ids in fingerprints.items()
        if len(group_ids) > 1
    ]
    repeated_channels = [
        {
            "sha256": digest,
            "group_ids": sorted({group for group, _ in occurrences}),
            "channels": sorted({name for _, name in occurrences}),
            "occurrences": len(occurrences),
        }
        for digest, occurrences in duplicate_traces.items()
        if len(occurrences) > 1
    ]
    split_rows = _grouped_splits(list(rows_by_id.values()))
    split_path = staging / "scenario_split_manifest_v2.csv"
    if split_path.exists():
        raise FileExistsError(f"Refusing to overwrite {split_path}")
    fields = list(split_rows[0].keys())
    with split_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in sorted(split_rows, key=lambda item: item["group_id"]):
            writer.writerow(row)

    by_split = Counter(row["split"] for row in split_rows)
    by_network_split = {
        network: dict(Counter(row["split"] for row in split_rows if row["network_id"] == network))
        for network in sorted({row["network_id"] for row in split_rows})
    }
    partitions_by_fingerprint: dict[str, set[str]] = defaultdict(set)
    for row in split_rows:
        if row["split"] != "excluded_label_review":
            partitions_by_fingerprint[row["input_fingerprint"]].add(row["split"])
    if any(len(parts) > 1 for parts in partitions_by_fingerprint.values()):
        raise AssertionError("An identical measurement fingerprint crossed split partitions")
    if len({row["group_id"] for row in split_rows}) != len(split_rows):
        raise AssertionError("Duplicate group IDs in split manifest")

    report = {
        "dataset": prior["dataset"],
        "source_record": prior["source_record"],
        "metadata_sha256": prior["metadata_sha256"],
        "scenario_groups": len(rows_by_id),
        "network_counts": dict(Counter(row["network_id"] for row in rows_by_id.values())),
        "scenario_stratum_counts": dict(Counter(row["stratum"] for row in rows_by_id.values())),
        "sample_rows": sum(int(row["row_count"]) for row in rows_by_id.values()),
        "time_step_label_rows": {key: int(value) for key, value in sorted(label_counts.items())},
        "scenario_grouped_split_counts": dict(by_split),
        "network_split_counts": by_network_split,
        "excluded_for_label_metadata_review": sorted(row["group_id"] for row in split_rows if row["split"] == "excluded_label_review"),
        "event_start_alignment": {
            "scenario_count": len(alignment),
            "start_delta_counts": dict(Counter(str(row["start_delta"]) for row in alignment if row["start_delta"] is not None)),
            "large_mismatch_scenarios": [row for row in alignment if row["review_status"] == "manual_review"],
            "all_event_alignment_rows": alignment,
            "interpretation": (
                "The provided Labels.csv is retained as the time-step target. Event metadata start and exported label index "
                "differ by 0 or 1 in most event scenarios; EPyT-Flow's source creates labels using zero-based array slices, "
                "but its export does not establish a universal one-based Index conversion. Two Net1 scenarios have many "
                "positive labels well before the recorded event start and are excluded from the proposed ML split pending review."
            ),
        },
        "exact_measurement_matrix_duplicate_groups": exact_measurement_duplicates,
        "repeated_exact_sensor_series_group_count": len(repeated_channels),
        "repeated_exact_sensor_series": repeated_channels,
        "split_integrity": {
            "scenario_group_indivisible": True,
            "identical_measurement_fingerprints_cross_splits": False,
            "normalization_or_feature_selection_fit": False,
            "model_training_performed": False,
        },
        "processed_bundle_directory": "processed_npz_v2",
        "split_manifest": split_path.name,
        "supersedes_audit": "expanded_data_audit_v1.json (v1 split assignment was not network-stratified)",
    }
    output_path = staging / "expanded_data_audit_v2.json"
    if output_path.exists():
        raise FileExistsError(f"Refusing to overwrite {output_path}")
    output_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    import sys
    print(json.dumps(finalize(Path(sys.argv[1] if len(sys.argv) > 1 else "../dataset/private_staging/leakdb").resolve()), indent=2))
