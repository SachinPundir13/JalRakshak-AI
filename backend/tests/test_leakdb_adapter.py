from __future__ import annotations

import json
import math
import shutil
from pathlib import Path
import tempfile
import unittest

import numpy as np
import pandas as pd

from ai.leakage.leakdb_adapter import (
    audit_scenarios,
    export_scenario_npz,
    load_scenario,
    scenario_directories,
)
from ai.leakage.prepare_leakdb import _grouped_splits


def _write_scenario(root: Path, network: str, scenario_id: int, values: list[float]) -> Path:
    scenario = root / "extracted" / network / f"Scenario-{scenario_id}"
    for folder in ("Pressures", "Flows", "Demands", "Leaks"):
        (scenario / folder).mkdir(parents=True, exist_ok=True)
    # Use valid consecutive half-hour timestamps.
    timestamps = [
        "2017-01-01 00:00:00",
        "2017-01-01 00:30:00",
        "2017-01-01 01:00:00",
    ]
    pd.DataFrame({"Index": [1, 2, 3], "Timestamp": timestamps}).to_csv(
        scenario / "Timestamps.csv", index=False
    )
    pd.DataFrame({"Index": [1, 2, 3], "Label": [0, 1, 1]}).to_csv(
        scenario / "Labels.csv", index=False
    )
    for folder, filename in (
        ("Pressures", "Node_1.csv"),
        ("Flows", "Link_1.csv"),
        ("Demands", "Node_1.csv"),
    ):
        pd.DataFrame({"Index": [1, 2, 3], "Value": values}).to_csv(
            scenario / folder / filename, index=False
        )
    (scenario / "Scenario-1_info.csv").write_text(
        "Description,Value\nNetwork,synthetic fixture\n", encoding="utf-8"
    )
    (scenario / "Leaks" / "Leak_1_info.csv").write_text(
        "Description,Value\nLeak Node,1\nLeak Type,abrupt\nLeak Diameter,0.04\nLeak Start,1\nLeak End,3\n",
        encoding="utf-8",
    )
    return scenario


class LeakDBAdapterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_adapter_preserves_measurements_labels_metadata_and_event_boundary(self) -> None:
        scenario_dir = _write_scenario(self.root, "Net1", 7, [10.0, 9.0, 8.0])
        loaded = load_scenario(scenario_dir)

        self.assertEqual(loaded.group_id, "Net1:7")
        self.assertEqual(loaded.frame["timestamp"].tolist(), [
            "2017-01-01 00:00:00",
            "2017-01-01 00:30:00",
            "2017-01-01 01:00:00",
        ])
        self.assertEqual(loaded.frame["sample_index"].tolist(), [1, 2, 3])
        self.assertEqual(loaded.frame["label"].tolist(), [0, 1, 1])
        self.assertEqual(loaded.frame["pressure__Node_1"].tolist(), [10.0, 9.0, 8.0])
        self.assertTrue(math.isclose(loaded.leak_events[0]["diameter_m"], 0.04))
        # EPyT-Flow's zero-based [start:end] interval maps to CSV Index start+1..end.
        self.assertEqual(loaded.audit["missing_expected_label_count"], 0)
        self.assertEqual(loaded.audit["unexpected_label_count"], 0)

    def test_exact_duplicate_scenario_fingerprints_and_repeated_channels_are_reported(self) -> None:
        first = load_scenario(_write_scenario(self.root, "Net1", 1, [10.0, 9.0, 8.0]))
        second = load_scenario(_write_scenario(self.root, "Net1", 2, [10.0, 9.0, 8.0]))
        result = audit_scenarios([first, second])

        self.assertEqual(result["scenario_count"], 2)
        self.assertEqual(len(result["exact_duplicate_scenario_groups"]), 1)
        repeated = {
            channel
            for entry in result["repeated_channel_series"]
            for channel in entry["channels"]
        }
        self.assertTrue({"pressure__Node_1", "flow__Link_1", "demand__Node_1"}.issubset(repeated))

    def test_scenario_discovery_and_npz_export_are_non_overwriting(self) -> None:
        scenario_dir = _write_scenario(self.root, "Hanoi", 4, [1.0, 2.0, 3.0])
        self.assertEqual(scenario_directories(self.root), [scenario_dir])
        loaded = load_scenario(scenario_dir)
        bundle = self.root / "processed" / "Hanoi_Scenario-4.npz"
        export_scenario_npz(loaded, bundle)

        with np.load(bundle, allow_pickle=False) as saved:
            self.assertEqual(saved["network_id"].tolist(), ["Hanoi"])
            self.assertEqual(saved["scenario_id"].tolist(), [4])
            self.assertEqual(saved["labels"].tolist(), [0, 1, 1])
            self.assertEqual(saved["timestamps"].shape, (3,))
        metadata = json.loads(bundle.with_suffix(".metadata.json").read_text(encoding="utf-8"))
        self.assertEqual(metadata["group_id"], "Hanoi:4")
        with self.assertRaises(FileExistsError):
            export_scenario_npz(loaded, bundle)

    def test_official_nested_scenario_directory_wrapper_is_supported(self) -> None:
        outer = _write_scenario(self.root, "Hanoi", 10, [1.0, 2.0, 3.0])
        children = list(outer.iterdir())
        inner = outer / outer.name
        inner.mkdir()
        for child in children:
            shutil.move(str(child), inner / child.name)
        loaded = load_scenario(outer)
        self.assertEqual(loaded.group_id, "Hanoi:10")
        self.assertEqual(loaded.frame["flow__Link_1"].tolist(), [1.0, 2.0, 3.0])

    def test_alignment_errors_fail_closed(self) -> None:
        scenario_dir = _write_scenario(self.root, "Net1", 9, [1.0, 2.0, 3.0])
        pd.DataFrame({"Index": [1, 3, 2], "Timestamp": [
            "2017-01-01 00:00:00", "2017-01-01 00:30:00", "2017-01-01 01:00:00"
        ]}).to_csv(scenario_dir / "Timestamps.csv", index=False)
        with self.assertRaisesRegex(ValueError, "unique and increasing"):
            load_scenario(scenario_dir)

    def test_splits_keep_network_scenario_groups_and_duplicates_together(self) -> None:
        records = []
        for network in ("Net1", "Hanoi"):
            for index in range(25):
                records.append({
                    "group_id": f"{network}:N{index}",
                    "network_id": network,
                    "stratum": "normal",
                    "input_fingerprint": f"{network}-normal-{index}",
                })
            for stratum in (
                "abrupt_small", "abrupt_medium", "abrupt_large",
                "incipient_small", "incipient_medium", "incipient_large",
            ):
                count = 5 if stratum == "incipient_medium" else 4
                for index in range(count):
                    fingerprint = f"{network}-{stratum}-{index}"
                    records.append({
                        "group_id": f"{network}:{stratum}:{index}",
                        "network_id": network,
                        "stratum": stratum,
                        "input_fingerprint": fingerprint,
                    })

        # This is an identical input-matrix cluster and must remain in one partition.
        records.append({
            "group_id": "Net1:duplicate-normal",
            "network_id": "Net1",
            "stratum": "normal",
            "input_fingerprint": "Net1-normal-0",
        })
        splits = _grouped_splits(records)
        counts = {name: sum(row["split"] == name for row in splits) for name in ("train", "validation", "test")}
        self.assertEqual(counts, {"train": 59, "validation": 22, "test": 20})
        duplicate_splits = {
            row["split"] for row in splits if row["input_fingerprint"] == "Net1-normal-0"
        }
        self.assertEqual(len(duplicate_splits), 1)
        for network in ("Net1", "Hanoi"):
            for split in ("train", "validation", "test"):
                matching = [row for row in splits if row["network_id"] == network and row["split"] == split]
                self.assertTrue(any(row["stratum"] == "normal" for row in matching))
                self.assertTrue(any(row["stratum"] != "normal" for row in matching))


if __name__ == "__main__":
    unittest.main()
