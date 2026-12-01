"""Audit identical sensor traces across scenario groups without training."""
from __future__ import annotations

import csv
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import numpy as np


def _digest(values: np.ndarray) -> str:
    return hashlib.sha256(np.asarray(values, dtype="<f8").tobytes(order="C")).hexdigest()


def audit(staging: Path) -> dict:
    bundles = staging / "processed_npz_v2"
    manifest = staging / "scenario_split_manifest_v2.csv"
    with manifest.open(newline="", encoding="utf-8-sig") as handle:
        splits = {row["group_id"]: row["split"] for row in csv.DictReader(handle)}
    feature_groups: dict[tuple[str, str], dict[str, list[dict[str, str]]]] = defaultdict(lambda: defaultdict(list))
    present_groups: dict[tuple[str, str], set[str]] = defaultdict(set)
    constant_features: set[tuple[str, str]] = set()

    for bundle_path in sorted(bundles.glob("*.npz")):
        with np.load(bundle_path, allow_pickle=False) as bundle:
            network = str(bundle["network_id"][0])
            scenario = int(bundle["scenario_id"][0])
            group_id = f"{network}:{scenario}"
            if group_id not in splits:
                raise ValueError(f"Bundle has no split record: {group_id}")
            matrix = bundle["measurements"]
            for index, feature in enumerate(bundle["feature_names"].tolist()):
                values = matrix[:, index]
                key = (network, feature)
                present_groups[key].add(group_id)
                digest = _digest(values)
                feature_groups[key][digest].append({"group_id": group_id, "split": splits[group_id]})
                if float(values.min()) == float(values.max()):
                    constant_features.add(key)

    features = []
    candidates = []
    for (network, feature), hashes in sorted(feature_groups.items()):
        scenario_count = len(present_groups[(network, feature)])
        shared_hashes = [
            {"sha256": digest, "occurrences": occurrences}
            for digest, occurrences in hashes.items()
            if len({row["group_id"] for row in occurrences}) > 1
        ]
        repeated_all = scenario_count > 1 and len(hashes) == 1
        record = {
            "network": network,
            "feature": feature,
            "scenario_count": scenario_count,
            "unique_exact_series_count": len(hashes),
            "constant_series": (network, feature) in constant_features,
            "same_series_in_every_scenario": repeated_all,
            "cross_scenario_repeated_series_hash_count": len(shared_hashes),
            "repeated_series": shared_hashes,
        }
        features.append(record)
        if repeated_all:
            candidates.append({
                "network": network,
                "feature": feature,
                "scenario_count": scenario_count,
                "unique_exact_series_count": len(hashes),
                "constant_series": record["constant_series"],
                "recommendation": "Re-detect inside each training fold; exclude this channel from that fold's model inputs if the training scenarios share one identical full-series trace. Keep source bundle unchanged.",
            })

    output = {
        "scenario_group_count": len(splits),
        "feature_count_by_network": {
            network: len([row for row in features if row["network"] == network])
            for network in sorted({row["network"] for row in features})
        },
        "repeated_all_scenario_feature_count": len(candidates),
        "feature_candidates": candidates,
        "features": features,
        "training_performed": False,
        "note": "This is a descriptive full-staging overlap audit. A model's feature mask must be recomputed within each training fold; do not use this full-data list to tune against validation/test results.",
    }
    audit_path = staging / "feature_overlap_audit_v1.json"
    csv_path = staging / "feature_overlap_candidates_v1.csv"
    if audit_path.exists() or csv_path.exists():
        raise FileExistsError("Refusing to overwrite existing feature overlap audit")
    audit_path.write_text(json.dumps(output, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        columns = ["network", "feature", "scenario_count", "unique_exact_series_count", "constant_series", "recommendation"]
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerows(candidates)
    return output


if __name__ == "__main__":
    import sys
    print(json.dumps(audit(Path(sys.argv[1] if len(sys.argv) > 1 else "../dataset/private_staging/leakdb").resolve()), indent=2))
