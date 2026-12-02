# LeakDB Dataset Audit

Audit date: 2026-11-30

## Current recommendation: GO for sample acquisition; NO-GO for training on this sample

A six-scenario representative sample has since been fetched through the documented EPyT-Flow `load_data()` route, CRC-checked, safely extracted, hashed, and audited. See the follow-up section at the end for actual scenario findings. This verifies a small sample acquisition, not the complete LeakDB collection. Scenario-group splitting is possible in principle, but six groups are not enough for a scientifically meaningful train/validation/test experiment. The Zenodo archive's member-level byte identity is not checksum-verifiable from the record.

A 90%+ time-step accuracy is plausible only as an experiment on simulated data; it is not promised and would not demonstrate field-utility performance. Accuracy must be paired with balanced accuracy, leak recall, precision, F1, PR-AUC, event recall, false alarms and detection delay.

## 1. Source and provenance

- Official data record: [Zenodo record 13985057](https://zenodo.org/records/13985057), titled LeakDB Dataset, published 2024-10-24, version v1. It identifies Stelios G. Vrachimis, Marios S. Kyriakou, Demetrios G. Eliades and Marios M. Polycarpou of the KIOS Research and Innovation Center of Excellence.
- The record describes artificially created but realistic leak scenarios on different water-distribution networks and links the [KIOS-Research/LeakDB GitHub repository](https://github.com/KIOS-Research/LeakDB).
- Associated paper: Vrachimis et al. (2018), [LeakDB: A benchmark dataset for leakage diagnosis in water distribution networks](https://keep.eu/api/project-attachment/9711/get_file/), WDSA/CCWI Joint Conference. The paper describes WNTR-generated scenarios, hydraulics, demand, leak metadata and evaluation.
- The paper says the generator/detector source code was released under the EU Public Licence. The GitHub repository declares EUPL-1.2 for repository code.

## 2. License findings

| Material | Source declaration | Audit interpretation |
|---|---|---|
| Zenodo LeakDB.zip | CC BY 4.0 on the dataset record | This is the clearest declared license for the archive. Reuse and adaptation require attribution, a license link and notice of changes. Cite Zenodo DOI 10.5281/zenodo.13985057 and the 2018 paper. |
| KIOS GitHub repository code | EUPL-1.2 | Treat the generator, scoring implementation and other repository source as EUPL-1.2 software. The paper also identifies the code as EU Public License material. |
| WaterBenchmarkHub page | Its current rendered License field is blank | It does not provide an independent license declaration in the inspected page. |
| Files in GitHub example folders | No file-specific data license was confirmed | Do not assume the repository's code license and Zenodo's dataset license automatically resolve every embedded network/model file's rights. Prefer the Zenodo archive for data after acquisition is approved. |

This is best understood as different stated scopes, rather than proof that the Zenodo dataset is EUPL-licensed: Zenodo explicitly licenses the dataset CC BY 4.0; GitHub licenses the source repository EUPL-1.2. Any third-party EPANET network material inside the archive should be checked for its own rights before redistribution. Do not commit the 13.9 GB dataset to the project repository; cite and link to the official record instead.

## 3. Published dataset contents (not file-verified locally)

Zenodo lists one file, LeakDB.zip, at 13.9 GB, MD5 d607929ef7caea432e663aee8071f2d7. The record describes a large collection of simulated scenarios but does not publish an inventory of the archive members on the landing page.

The WaterBenchmarkHub documentation describes 1,000 Net1 scenarios and 1,000 Hanoi scenarios. It says each scenario includes pressure, demand and flow time series, leak location/type information, a modified .inp network, and a Labels.csv leak-presence value at each 30-minute time step. Its page describes abrupt and incipient leaks and states that some scenarios contain no leak. The 2018 design paper describes scenario-level network files; per-node/per-link CSV readings with Timestamp and Value; time-step labels; and per-leak start/end times, node/location, hole diameter and type. The original design paper specifies leak diameters of 2-20 cm. Those details describe the published design and must be verified against the 2024 archive before being attributed to every current file.

Expected useful structure, subject to archive verification:

- Benchmark/Net1/Scenario-* and Benchmark/Hanoi/Scenario-* (exact names/capitalization may differ).
- Scenario network .inp and scenario metadata.
- Pressures/ per-node CSVs; Flows/ per-link CSVs; Demands/ per-node CSVs.
- Labels.csv / timestamp files for binary time-step targets.
- Leaks/ event metadata and leak-flow series for event-level analysis.

The paper's experiment uses one-year, 30-minute hydraulic simulations. The current EPyT-Flow scenario-generation source also sets a 365-day duration and 30-minute hydraulic/report step, with flow units set to CMH for generated scenarios. This does not substitute for checking the units and sampling continuity in the archived CSVs. Pressure/demand/flow units should be read from the actual network .inp settings and verified against CSV values.

## 4. Selective acquisition and size

- Zenodo exposes one 13.9 GB `LeakDB.zip`; its record lists publisher MD5 `d607929ef7caea432e663aee8071f2d7`, but no per-scenario/member hashes.
- EPyT-Flow's official `load_data()` source constructs direct individual-scenario URLs beneath `filedn.com/.../EPyT-Flow/LeakDB-Original/{Net1_CMH|Hanoi_CMH}/Scenario-{id}.zip`. The source describes `load_data()` as the original LeakDB data; a separate `load_scada_data()` is expressly different/regenerated and was not used.
- Six selected URLs returned HTTP 200 to HEAD, reported sizes that matched the downloads, and required no authentication in this run. Six original ZIPs (35,781,456 bytes total) were downloaded. See the acquisition manifest and follow-up audit for sizes and SHA-256.
- The source is a project-documented distribution route, not an undisclosed mirror. The Zenodo dataset license is CC BY 4.0; EPyT-Flow's software license is separate. Exact binary equivalence between the selected ZIPs and members of Zenodo's monolithic archive cannot be independently proved because Zenodo publishes no member hashes.
- A prior HEAD request to the Zenodo full-file endpoint was blocked by local socket policy; this leaves range support unknown. The full 13.9 GB archive was not downloaded. EPyT-Flow documentation's approximate extracted footprint estimates (8 GB Net1, 25 GB Hanoi) remain general estimates, not derived from this sample.

## 5. Data quality and metadata: what is known versus unknown

### Documented
- Synthetic hydraulic simulations on Net1 and Hanoi benchmark networks, not measured utility telemetry.
- Pressure, demand and flow series; time-step labels; scenario IDs; leakage metadata.
- Binary labels mean leak present (1) versus no leak (0) per time step in WaterBenchmarkHub documentation.
- Leak type includes abrupt and incipient according to the benchmark documentation/paper; the paper describes random leak timing, location, count and diameters.
- Some scenarios are explicitly non-leaking, enabling normal-only scenarios as well as normal periods before/after leaks.

### Not verified for the complete 13.9 GB archive
- Complete-archive member tree, total event count, full leak/no-leak scenario counts, overall prevalence and full-dataset class distributions. The six-scenario sample counts are reported below.
- Data-quality characteristics outside the six audited scenarios, including all other files, sensor ranges, and simulator outliers.
- Whether every Labels.csv agrees with the leak start/end metadata, including time-step boundary conventions.
- Duplicate or near-duplicate scenarios and shared random seeds/configurations.
- Whether pressure/flow files contain measurement noise, sensor failures or only simulated hydraulic output.
- Current 2024 archive's exact hole-diameter and abrupt/incipient distributions.

The selected six-scenario subset has been audited; do not describe the complete archive as audited or validated.

## 6. Supervised ML suitability and leakage controls

LeakDB is structurally promising for binary time-step leak detection and event-level detection because its documentation exposes per-time-step labels and per-leak event metadata. It also permits scenario-grouped splits in principle: 1,000 scenario IDs per network are documented. Exact usable group counts and label balance must be established from the archive first.

Recommended future design after acquisition:

1. Keep every timestamp, sensor channel, label and all leak events from one scenario in a single partition. Never random-split time rows or windows.
2. Make independent train/validation/test scenario ID lists separately for Net1 and Hanoi. Stratify at the scenario level by leak/no-leak, leak type and severity when metadata allows. Keep duplicate/near-duplicate or repeated parameter configurations grouped after a similarity audit.
3. Fit imputation, scaling, feature selection, resampling/class weights, model choice and thresholds on training/validation only. Open the test partition once.
4. Treat Labels.csv and Leaks/*_info.csv as target/group/evaluation metadata, never model inputs. Exclude explicit leak flow, start/end, node location, diameter, scenario IDs, modified .inp leak settings and any field directly encoding the injected leak. These would reveal the answer.
5. Primary input experiment: pressure and flow time series. Evaluate demand separately: simulated node demand is not necessarily a field-measured sensor and may be model input/pressure-driven realized demand. State the sensor-access assumption.
6. Report time-step accuracy, balanced accuracy, precision, leak recall, F1, ROC-AUC, PR-AUC, confusion matrix and false-positive rate; also event recall, false alarms per scenario/day, and detection delay. Use scenario-level confidence intervals.
7. Run network-transfer tests (train Net1/test Hanoi and the reverse) as stress tests only. With two topologies, this gives limited evidence about generalization to new networks.

## 7. Comparison with existing JalRakshak evidence

| Existing track | Known limitation | What LeakDB adds | What it does not add |
|---|---|---|---|
| BattLeDIM 2018, best ML ROC-AUC about 0.580; pressure-drop rule about 0.722 | Few simulated events and weak/noisy daily signal | Many scenario IDs, simulated leak-onset labels, network hydraulics | Real field telemetry; not directly comparable to BattLeDIM |
| Synthetic V5: ROC-AUC 0.613, recall 0.253; V6: ROC-AUC 0.615, recall 0.209 | Project-built hydraulic surrogate | Independent published simulator benchmark and event metadata | Evidence of real-world accuracy |
| WDSEventDB | Only three usable leakage-session groups | Much larger documented scenario collection | More laboratory/field independence; it is synthetic |
| Stockholm SVOA | 448 days, chronology unresolved | Explicit scenario/time labels and event metadata in design | Real-world external validation |
| Utility anomaly-score dataset / Mendeley LeakTestbed | Label causality or recording-metadata issues | More explicit simulated ground truth | Resolving those datasets' real/lab provenance questions |

Keep LeakDB results separate from real utility, laboratory and prior synthetic results. It can assess generalization across randomized simulations; it cannot establish field utility performance.

## Current final decision

**GO** for the requested representative-sample acquisition and technical validation. **NO-GO** for training on only these six scenario groups. The sample contains verified pressure/flow/demand series, labels, timestamps and event metadata. Exact byte identity to Zenodo's monolithic archive remains unverified because the record publishes no member hashes. See the follow-up audit below.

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
