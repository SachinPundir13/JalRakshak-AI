# LeakDB ML Readiness Report

Audit date: 2026-11-30

## Readiness: sample ingest verified; training remains NO-GO on the current sample

LeakDB's published design is suited to supervised simulated leakage detection. A six-scenario subset has been downloaded and file-level audited; the complete 13.9 GB archive has not been acquired. Do not fit models or claim robust validation from this pilot sample.

## Documented task and groups

- WaterBenchmarkHub documents 1,000 Net1 and 1,000 Hanoi scenarios (2,000 scenario IDs total).
- Each scenario is described as pressure, demand and flow time series at 30-minute time steps, plus binary time-step labels (1 leak, 0 no leak), a network .inp, and leak metadata.
- Scenario/event metadata is documented to include leak location, start/end and type; abrupt and incipient types are named. The original design paper describes random leak count/location/timing and diameter choices from 2-20 cm. Exact counts/distributions for the current Zenodo v1 archive have not been checked.
- The published dataset includes some no-leak scenarios. The six-scenario sample verified 3 no-leak and 3 leak scenarios; the complete archive-wide count and prevalence remain unknown until all scenario metadata is inventoried.
- The experimental unit is the full scenario, not a timestamp, sensor row, window, or leak event. The 2,000 documented scenario IDs provide a basis for scenario-grouped splitting; actual independence and repeated configurations need file-level duplicate/group analysis.

## Proposed evaluation after acquisition

1. Preserve all scenario records and IDs. Verify timestamp coverage, expected 30-minute cadence, alignment across channels and labels, and label consistency against event intervals.
2. Build separate benchmarks per network first. Allocate complete scenario IDs into train/validation/test before window generation. Use scenario-level stratification for leak/no-leak and, where possible, event type and size; deduplicate/group repeated configurations before splitting.
3. Keep the final scenario test list untouched. Fit imputers, scalers, feature selection, resampling/class weights, thresholds and model selection using development data only. Do not split rows/windows from one scenario across partitions.
4. Use pressure and flow as the primary sensor-like inputs. Test demands as a separate ablation because simulator demand inputs/pressure-driven demands may not be available as a real sensor channel. Exclude scenario IDs, Labels.csv, leak metadata, leak-flow series and leak-modified network files/configuration from predictors.
5. Include a separate network-transfer stress test (Net1 to Hanoi and Hanoi to Net1), not mixed with within-network scenario holdouts. Two network topologies are insufficient to establish broad unseen-network generalization.
6. Report accuracy, balanced accuracy, precision, recall, F1, ROC-AUC, PR-AUC, confusion matrix, false-positive rate, event recall, detection delay, and false alarms per scenario/day. Provide scenario-grouped confidence intervals and report class prevalence.

## Leakage risks to test

- Random row/window splitting will place strongly dependent timesteps and potentially the same event/configuration in multiple partitions.
- Labels.csv and event start/end fields directly encode the target; use as ground truth only.
- Leak location, diameter, type, leak discharge, scenario ID, or the leak-specific .inp can leak the answer if provided as model inputs.
- Repeated demand/leak configurations or near-identical simulations may cross scenario IDs; hash and configuration-level grouping must be checked.
- A scenario label or file-level leak/no-leak marker can reveal the time-step labels; exclude it from predictors.
- Time-step accuracy can be dominated by normal intervals. Require event-level recall and false-alarm reporting; do not optimize accuracy alone.

## Is 90%+ test accuracy reasonable?

It is a reasonable experimental goal within a simulator because the generated measurements and labels share a known hydraulic simulator and explicit leak injection. It is not a guaranteed outcome. It may be inflated by easy time-step negatives, scenario overlap, direct metadata leakage or simulation artifacts. A credible result requires untouched scenario-level evaluation, strong leakage recall, controlled false alarms and an event-level metric. It would not establish 90% field performance.

LeakDB would add many documented simulated scenario groups compared with the limited WDSEventDB leakage sessions, the 448-day chronology-uncertain Stockholm dataset, and the project's simplified synthetic V5/V6. It does not replace real measurements or resolve the weak BattLeDIM field-transfer evidence. Keep all LeakDB results separate from real-world and lab datasets.

## Acquisition blocker

The Zenodo record exposes one 13.9 GB ZIP, while the documented EPyT-Flow `load_data()` endpoint allowed six scenario ZIPs to be fetched. The sample passed ZIP CRC, CSV, alignment, timestamp and missing-value checks. The full archive remains unavailable locally, and exact byte identity of the scenario files to Zenodo archive members is not independently verifiable because no member checksums are published. Sample label balance, groups and duplicate channel series are now reported in the follow-up section below; full-dataset balance and duplicate structure remain unknown.

## Current decision

**GO** for requested sample acquisition and technical ingestion validation; **NO-GO** for training on only six groups. Expand to enough independent scenarios per network, label and event type, then predeclare complete scenario-group splits. No model was trained. V4-V6, application, database and dependencies were not modified; new data remain private staging only.

## Follow-up: acquired EPyT-Flow scenario sample (2026-11-30)

### Source and licensing

The six archives were downloaded from the scenario URLs constructed by EPyT-Flow's documented `load_data()` implementation, under its `LeakDB-Original/{Net1_CMH|Hanoi_CMH}/Scenario-{id}.zip` path on `filedn.com`. EPyT-Flow describes `load_data()` as loading the **original LeakDB data set**; its separate `load_scada_data()` route is expressly different and was not used. The Zenodo LeakDB record identifies the dataset creators and declares CC BY 4.0. The Zenodo data license, rather than the EPyT-Flow software license, is the basis recorded for use of the underlying dataset. The endpoint required no credentials in this run (HEAD returned HTTP 200; GET succeeded).

The endpoint is documented by EPyT-Flow and therefore is not an undisclosed third-party mirror. However, the Zenodo record offers one monolithic ZIP with no per-scenario member hashes. Consequently, the source's assertion that these are original LeakDB scenarios and the agreement of their structure/labels with the dataset documentation are verified, but byte-for-byte identity with members of Zenodo's `LeakDB.zip` is **not independently checksum-proven**. Keep this provenance limitation explicit. Attribute Vrachimis, Kyriakou, Eliades and Polycarpou, cite Zenodo dataset DOI `10.5281/zenodo.13985057` and paper DOI `10.5281/zenodo.1313116`, and preserve CC BY 4.0 attribution if the data are later shared. The EPyT-Flow code license does not itself license the dataset.

Official references: [EPyT-Flow loader source](https://epyt-flow.readthedocs.io/en/stable/_modules/epyt_flow/data/benchmarks/leakdb.html), [EPyT-Flow repository](https://github.com/WaterFutures/EPyT-Flow), [Zenodo dataset record](https://zenodo.org/records/13985057), [WaterBenchmarkHub LeakDB description](https://waterfutures.github.io/WaterBenchmarkHub/benchmarks/KIOS-LeakDB.html).


### EPyT-Flow selection mechanism and dependencies

The inspected `load_data(scenarios_id, use_net1, download_dir, ...)` loops the supplied scenario IDs, formats each archive name as `Scenario-{id}.zip`, chooses `Net1_CMH` or `Hanoi_CMH`, downloads and unpacks that archive, and reads per-node `Pressures/*.csv`, per-link `Flows/*.csv`, `Labels.csv` and `Timestamps.csv`. The downloaded archives also contain `Demands/`, `.inp` network files, scenario info and `Leaks/` event files, which were audited here. `load_scada_data()` uses a different `LeakDB/` URL path and EPyT-Flow documents those results as differing from the original dataset; that route was intentionally excluded.

The EPyT-Flow benchmark module imports NumPy, pandas, SciPy and scikit-learn, and the package uses EPANET-PLUS's native extension for network simulation APIs. This acquisition did not install EPyT-Flow or any dependency: the documented URL pattern was followed directly and ZIP/CSV inspection used the existing Python standard library. EPyT-Flow's public repository identifies its **software** as MIT-licensed; that declaration is not the dataset license.

### Downloaded original archives

Downloaded 6 scenario ZIPs, **35,781,456 bytes total** (about 34.1 MiB), on 2026-11-30. ZIP CRC checks passed for all six; total extracted size is 112,080,621 bytes (about 106.9 MiB). Original ZIPs are preserved under `dataset/private_staging/leakdb/original_archives/`; safe extracted copies are under `dataset/private_staging/leakdb/extracted/`. The whole `dataset/private_staging/` tree is Git-ignored.

| Network | Scenario | Archive bytes | SHA-256 |
|---|---:|---:|---|
| Net1 | 1 | 2,888,782 | `9d37cd7acb296ed9d9199e1878879a5cdb619f3c762a0667917f2d50365d9318` |
| Net1 | 4 | 2,838,077 | `9abe635800a9412e08089b6f4a169bc06ba90c288bcb598d9431ecdd528b8fb8` |
| Net1 | 5 | 2,872,349 | `7962fdbcc452506735a5ad05d45f09513e4e2daa5845b81790ec8838abbf9628` |
| Hanoi | 1 | 9,137,870 | `4828b3bf6ffd1ba50b5b4f2056207a6ff5bba9f80b2cdbf8ac6c95ab20fd1a77` |
| Hanoi | 4 | 9,082,477 | `bdc804b5cd9365ab587075df15ad94055ca348ffb15117da290975973a26e22b` |
| Hanoi | 5 | 8,961,901 | `5ad46faafd87be355d3c339f18bafc332e1dfd957022f8c13012f20856c64b5f` |

Per-archive source URLs, CRC result, size and digest are recorded in `dataset/private_staging/leakdb/acquisition_manifest.json`. Per-CSV dimensions, columns, hashes and missing-cell counts are in `file_audit.csv`; `scenario_audit.json` contains the detailed scenario-level audit.

### Actual sample audit

All six scenarios contain 17,520 timestamped rows from `2017-01-01 00:00:00` through `2017-12-31 23:30:00`, every interval exactly 1,800 seconds. Each pressure, flow, demand, label and timestamp series has 17,520 rows; exported Index values are unique and aligned. Sensor CSVs use `Index,Value`; labels use `Index,Label`; timestamps use `Index,Timestamp`. No corrupt CSV, missing/non-finite sensor value, invalid numeric reading or duplicate timestamp/index was found. Flow-unit declaration in each network INP is `CMH` (cubic metres per hour). Pressure is present, but these sampled CSVs do not declare a separate pressure unit in their headers.

| Network / scenario | Observed label status | Leak metadata in sampled scenario files | Pressure / flow / demand channels |
|---|---|---|---|
| Net1 / 1 | 5,479 normal; 12,041 leak-labelled rows | One incipient event, node 13, diameter 0.130441 m; metadata interval 5,179?17,219 | 11 / 13 / 11 |
| Net1 / 4 | 17,520 normal; 0 leak-labelled rows | No leak event metadata | 11 / 13 / 11 |
| Net1 / 5 | 16,580 normal; 940 leak-labelled rows | One abrupt event, node 22, diameter 0.023317 m; metadata interval 16,470?17,410 | 11 / 13 / 11 |
| Hanoi / 1 | 17,520 normal; 0 leak-labelled rows | No leak event metadata | 32 / 34 / 32 |
| Hanoi / 4 | 17,136 normal; 384 leak-labelled rows | One abrupt event, node 14, diameter 0.161612 m; metadata interval 15,097?15,481 | 32 / 34 / 32 |
| Hanoi / 5 | 17,520 normal; 0 leak-labelled rows | No leak event metadata | 32 / 34 / 32 |

Across this sample: 3 no-leak scenarios, 3 scenarios with one event each, 3 leak events total (one incipient, two abrupt), 91,755 zero labels and 13,365 one labels among 105,120 rows. These are simulated EPANET benchmark outputs, not utility telemetry. Sampled labels agree in count and broad event interval with scenario metadata. Before formal experiments, check the event-index convention carefully: Net1 Scenario 5 and Hanoi Scenario 4 have the first positive exported Index one greater than the metadata `Leak Start`, while their last positive Index agrees with `Leak End`; the 0-based row offset explains some of this, but the boundary convention should be confirmed against the exporter before event-delay scoring.

### Duplicate and split findings

The exact CSV-content scan found 12 repeated-content hash groups (24 excess file copies beyond one copy per hash). This includes the shared 2017 timestamp file, identical all-zero label files, and sensor series that are unchanged across scenarios or duplicated across channel files. Those matches are not evidence that the full scenario archives are duplicates; all six `(network, scenario_id)` group keys are distinct, and the ZIP SHA-256 hashes are distinct. Still, channel/window-level random splitting would leak repeated content. Keep `network + scenario_id` as the minimum indivisible group and include channel-level exact-duplicate checks when expanding the sample. No train/validation/test split is supplied with the selected ZIPs.

### Readiness and limits

A scenario-group split is technically possible using six distinct `(network, scenario_id)` groups. It is **not statistically adequate** for separate training, validation and test sets: only three groups contain leaks and three are normal, leaving essentially one group of each class per partition and no robust within-network representation. This sample verifies access, archive handling, data format and scenario labels; it is not an approved training release and is not sufficient for a meaningful model-performance claim. The repository has reusable time-series feature/model and scenario split patterns, but no dedicated LeakDB ZIP/CSV adapter was found; a small adapter can map per-scenario `Value` series plus labels/timestamps into the existing tabular research pipeline without application or schema changes.

**Current decision: GO for the requested representative-sample acquisition and technical validation. Training remains NO-GO on this six-scenario sample.** The complete 13.9 GB Zenodo archive was not downloaded; no model was trained, and no dataset was imported into a governed release. Recommended next step: build a private LeakDB ingestion adapter and expand the sample to a predeclared, scenario-grouped set with enough independent normal/leak scenarios per network and leak type before any model experiment.
