# LeakDB Ingestion Report

Audit date: 2026-11-30  
Scope: scenario ingestion and quality audit only; **no model was trained**.

## Result

A private research adapter now reads the downloaded original-scenario ZIP layout and produces a consistent per-scenario ML bundle. It preserves all recorded measurements and labels while keeping group identifiers and event metadata outside the feature matrix. The adapter handles both observed archive layouts: files at the scenario folder root and files wrapped in a nested `Scenario-ID/` directory.

The adapter code is in [`backend/ai/leakage/leakdb_adapter.py`](backend/ai/leakage/leakdb_adapter.py). It is independent of the FastAPI application and does not read or write the database.

## Input and normalized representation

Every scenario folder is keyed as `{network}:{scenario_id}` and validated for:

- `Timestamps.csv`: unique, increasing timestamps and sample indices.
- `Labels.csv`: binary labels aligned index-for-index to timestamps.
- `Pressures/*.csv`, `Flows/*.csv`, and `Demands/*.csv`: numeric `Index,Value` rows aligned to the same index and length.
- `Leaks/*_info.csv`: event node, type, diameter, start/end/peak metadata when present.
- `Scenario-*_info.csv`: scenario-level descriptive metadata when present.

The returned wide table contains `timestamp`, parsed timestamp, sample index, network ID, scenario ID, `label`, and channel columns named `pressure__Node_*`, `flow__Link_*`, or `demand__Node_*`. It rejects missing/non-finite measurements and index misalignment. `Labels.csv` is the supervised target. Leak metadata, network and scenario IDs are retained for grouping/audit and must not become model predictors.

Private processed output is stored one scenario per compressed NPZ under `dataset/private_staging/leakdb/processed_npz_v2/`, with a JSON metadata sidecar. Each bundle preserves timestamps, indices, labels, all channel values, and ordered channel names. The originals under `original_archives/` and `extracted/` remain unchanged.

## Dataset shape verified

- 100 distinct `(network, scenario_id)` groups: 50 Net1 and 50 Hanoi.
- 17,520 samples per group; 1,752,000 time rows total.
- All selected series span 2017-01-01 through 2017-12-31 at 30-minute intervals.
- Label rows: 1,579,956 normal and 172,044 leak-positive (9.82% positive by row).
- Each selected scenario contains 35 Net1 channels (11 pressure, 13 flow, 11 demand) or 98 Hanoi channels (32 pressure, 34 flow, 32 demand).
- Flow units are declared as CMH in the scenario network files. The sensor CSVs do not declare pressure units in their headers.
- The values are simulated benchmark outputs, not field SCADA measurements.

The differing topology channel counts and identities mean a single raw-column model cannot be trained across both networks without a deliberate feature-alignment design. The first experiment should use separate per-network models, or a common engineered representation whose transformations are fit within training folds.

## Event labels and metadata boundaries

All 50 selected leak scenarios have one event in the source metadata. The CSV label vector was preserved exactly. A comparison of `Labels.csv` positive-index starts against event metadata found:

| Observed label start minus metadata `Leak Start` | Scenario groups |
|---:|---:|
| 0 steps | 26 |
| +1 step | 22 |
| -6,919 steps | 1 (`Net1:126`) |
| -9,589 steps | 1 (`Net1:911`) |

EPyT-Flow's published source creates target labels with a zero-based `y[start:end] = 1` slice, but the loader documentation does not establish a universal mapping from those array positions to the exported CSV `Index`. The local archives demonstrate both same-index and one-step-later starts, so a single one-based correction cannot be safely assumed. For training, use the supplied `Labels.csv` values as the time-step target and use label timestamps—not `Leak Start`—for detection-delay scoring until this convention is authoritatively resolved.

`Net1:126` and `Net1:911` have two separate positive-label runs, with substantial positive spans before the single event interval in their metadata. They are retained in private processed output and flagged `manual_review`, but excluded from the proposed train/validation/test split. Their labels were not edited.

The 22 one-step offsets are not changed or silently normalized. They remain a boundary-convention note for event-level scoring. No claim is made that all event metadata and labels are perfectly aligned.

## Duplicate analysis

- No two complete measurement matrices have the same exact fingerprint.
- 149 repeated exact channel-series hash groups were found, mostly identical channel traces within one scenario (for example, repeated values between channels). One exact series hash occurs in multiple scenario groups and channel identities.
- A feature-level audit found three columns whose entire series is identical across all 50 scenarios on their network: Hanoi `pressure__Node_1` (constant zero), Net1 `demand__Node_10`, and Net1 `pressure__Node_9`. These remain in the private bundles. Detect and exclude such columns using training-fold-only data before fitting; do not use the full-data candidate report to tune the held-out test.
- Repeated sensor channels are not treated as duplicate scenarios. Whole scenarios remain indivisible. Future preprocessing should perform channel redundancy checks inside each training fold; do not split rows or windows across partitions.
- No perceptual/visual image analysis applies to this time-series dataset.

Detailed fingerprints and occurrences are in private `expanded_data_audit_v2.json`; feature overlap candidates are in `feature_overlap_audit_v1.json` and `feature_overlap_candidates_v1.csv`.

## Reproducible use

Run from `backend/` with the existing research environment, which already has compatible NumPy and pandas installed:

```powershell
.\.venv-detection\Scripts\python.exe -m ai.leakage.prepare_leakdb ..\dataset\private_staging\leakdb
```

This first-pass command refuses to overwrite existing processed output and is therefore not a reset command. To audit the already prepared output, see `finalize_leakdb_audit.py`; it also refuses to overwrite versioned audit artifacts. Do not delete or replace existing private files to rerun it.

## Attribution and limitations

LeakDB is the simulated benchmark by Vrachimis, Kyriakou, Eliades, and Polycarpou. The [Zenodo record](https://zenodo.org/records/13985057) declares CC BY 4.0. The [EPyT-Flow loader documentation](https://epyt-flow.readthedocs.io/en/stable/_modules/epyt_flow/data/benchmarks/leakdb.html) describes `load_data()` as loading the original LeakDB and documents individual `Scenario-{id}.zip` URLs under `LeakDB-Original/{Net1_CMH|Hanoi_CMH}`. The 94 new archives were acquired through that documented route, not through `load_scada_data()` or a third-party mirror. Zenodo publishes no per-scenario member hashes, so the individual archives cannot be cryptographically matched to members of the monolithic Zenodo ZIP. Preserve that provenance limitation and cite the dataset and associated 2018 paper if results are shared.

The full 13.9 GB archive was not downloaded. All acquired files remain under Git-ignored `dataset/private_staging/`. No application, database, migration, avatar, or assistant behavior was changed.
