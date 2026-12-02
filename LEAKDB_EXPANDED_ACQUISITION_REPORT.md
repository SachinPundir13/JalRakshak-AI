# LeakDB Expanded Acquisition Report

Acquisition date: 2026-11-30  
Source: official EPyT-Flow individual-scenario route documented for the original LeakDB.

## Acquisition result

The private sample now contains 100 selected scenario groups across the two documented networks. Six previously acquired archives were retained unchanged; 94 additional ZIP files were acquired individually. The monolithic 13.9 GB `LeakDB.zip` was not requested or downloaded.

| Measure | Verified result |
|---|---:|
| Scenario groups | 100 (50 Net1, 50 Hanoi) |
| Previously staged ZIPs | 6 |
| Newly downloaded ZIPs | 94 |
| New archive bytes | 558,970,973 bytes (about 533 MiB) |
| All 100 archive bytes | 594,752,429 bytes |
| New extracted bytes | 1,762,460,586 bytes |
| CRC-checked and SHA-256 verified archives | 100 |
| New individual archive checksums | recorded in private `expanded_acquisition_manifest_v1.json` |

Every new URL was HTTPS on `filedn.com`, matched the documented `LeakDB-Original/{Net1_CMH|Hanoi_CMH}/Scenario-{id}.zip` path, returned HTTP 200 on preflight, and had a reported size below the per-file limit. The aggregate preflight size was 558,970,973 bytes, below the 2 GB bound. Downloads were streamed to private staging, checked against preflight byte counts, SHA-256 hashed, CRC-tested, and safely extracted without replacing existing paths. Final read-only hash verification matched all 100 archive records.

The official metadata snapshot used for deterministic selection has SHA-256 `14db2c80c902d70a9656568eaeb8a1af839df6dac4658eca78ae4ab8179132f3`; it is retained privately under `source_metadata/`. The plan and all group IDs are in private `expansion_plan_v1.json`.

## Composition

Each network contributes 25 scenarios with no leak metadata and all-zero labels, plus 25 single-event scenarios. The leak groups are:

| Event type | Small (<0.06 m) | Medium (0.06 to <0.12 m) | Large (>=0.12 m) | Total |
|---|---:|---:|---:|---:|
| Abrupt | 8 | 8 | 8 | 24 |
| Incipient | 8 | 10 | 8 | 26 |
| **Total** | **16** | **18** | **16** | **50** |

This is a deliberately stratified subset, not a prevalence-representative sample of all LeakDB scenarios. Multi-event scenarios were not selected so that the initial event/type/diameter strata contain one annotated event per leak group. All IDs came from the official scenario catalogue or its documented 1–1000 scenario range; normals were selected from IDs absent from the leak metadata map, then checked against the actual archive event directory and `Labels.csv`.

The retained EPyT-Flow metadata snapshot maps 739 scenario IDs with leaks for Net1 and 762 for Hanoi, among 1,000 documented scenarios per network. The remaining 261 Net1 and 238 Hanoi IDs have no leak entry in that metadata map and are normal candidates; only the selected individual normal ZIPs were downloaded and verified here. Availability of unselected candidate archives is not claimed.

Three selected URLs timed out during HEAD checks. These candidates were replaced within the same category: Hanoi 496 with Hanoi 279 (abrupt-large), Net1 139 with Net1 861 (normal), and Hanoi 368 with Hanoi 791 (normal). Each replacement passed a separate HEAD check; no archive payload was downloaded for the timed-out IDs.

## Contents and quality summary

- 100 scenario folders, 17,520 rows each (1,752,000 total).
- 50 normal groups; 24 abrupt and 26 incipient single-event groups.
- 1,579,956 label-0 rows and 172,044 label-1 rows (9.82% positive).
- 30-minute timestamp intervals across 2017; channel and label indices align to the timestamp index.
- 35 Net1 channels and 98 Hanoi channels per scenario, with pressure, flow, and demand measurements.
- No full measurement-matrix duplicates were found. Some exact channel traces repeat across files or scenarios; the complete audit is private `expanded_data_audit_v2.json`.
- Three feature columns repeat identically across all scenarios in their respective network, including one constant-zero pressure channel. They remain in the stored data and are listed in private `feature_overlap_candidates_v1.csv`; the future model must derive any exclusion mask from training folds only.
- Two scenarios, Net1 126 and Net1 911, have substantial label/event-metadata conflicts. They remain preserved and are excluded from proposed splits pending review.

`processed_npz_v2/` contains one complete measurement bundle and metadata sidecar per scenario. `scenario_split_manifest_v2.csv` records the grouped split and label review status. These files, archives, source snapshot, and detailed audit are under `dataset/private_staging/leakdb/`, covered by the repository's `dataset/private_staging/` ignore rule.

## Provenance and license

The [Zenodo LeakDB record](https://zenodo.org/records/13985057) identifies the dataset authors and declares CC BY 4.0. The [EPyT-Flow documentation](https://epyt-flow.readthedocs.io/en/stable/_modules/epyt_flow/data/benchmarks/leakdb.html) describes the `load_data()` route as original LeakDB and gives the individual scenario route. EPyT-Flow's software license was not used as the data license. Since Zenodo provides only a monolithic archive checksum and no member hashes, the individual files' byte identity to its ZIP members is not independently verifiable. Keep the attribution and provenance limitation in any later report; do not publish raw data without reviewing the CC BY attribution obligations and any embedded network-file rights.

## Decision

**GO for private preprocessing and a controlled first benchmark after the two label conflicts remain excluded and the one-step boundary convention is documented.** This is enough for an initial scenario-held-out experiment, not evidence of utility-field performance. No model was trained, approved, registered, or connected to JalRakshak AI.
