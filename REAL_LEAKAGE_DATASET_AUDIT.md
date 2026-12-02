# Real Leakage Dataset Acquisition and Suitability Audit

**Audit date:** 2026-11-30  
**Scope:** Official source review, acquisition attempt, and suitability assessment of the three requested datasets.  
**Acquisition outcome:** No files were downloaded in this environment. The local HTTP request to the official Mendeley public dataset API and a direct download attempt for the official Zenodo CSV both failed with `Unable to connect to the remote server`. No mirror or substitute was used. Repository metadata and published record details below are distinguished from an audit of actual local files.

## Summary and decision

| Candidate | Source type | Officially stated contents | License evidence | Acquisition status | Initial suitability |
|---|---|---|---|---|---|
| [Zenodo 15096167](https://zenodo.org/records/15096167) | Real, anonymized utility/network-derived time series | One CSV (818.5 kB) and README (1.4 kB); hourly rows, leak-proximity label, anomaly-score columns | Zenodo record and its README state CC BY 4.0 | Not downloaded: outbound connection unavailable | Promising as a carefully audited real-world case study, but not yet ready for supervised training |
| [Mendeley xw44wv2g88, version 2](https://data.mendeley.com/datasets/xw44wv2g88/2) | Controlled laboratory testbed | 280 signals, 30 seconds each; CSV and RAW; four induced leak types and no-leak | Official Mendeley page states CC BY 4.0 | Not downloaded: official public API request failed locally | Strongest candidate for a small, explicitly laboratory-domain supervised experiment; not utility field performance |
| [LeakDB / Zenodo 13985057](https://zenodo.org/records/13985057) | Hydraulic-network simulation | 2,000 scenarios across Net1 and Hanoi; pressure, demand, flow, scenario/time labels | Zenodo archive says CC BY 4.0; WaterBenchmarkHub's source metadata example says EUPL-1.2 | Not downloaded: archive is 13.9 GB and outbound access unavailable | Best scale for scenario-generalization research, but simulated and license metadata conflict needs resolution |

No dataset is imported into the project's governed release, no model was trained, and no 90% accuracy result is claimed. The original V4, V5, and V6 experiments were not modified.

## 1. Real utility dataset — Zenodo record 15096167

### Provenance and rights

The record is titled *Hourly Anomaly Scores and Leak Labels from a Multi-Source Urban Water Distribution Network Dataset*. It lists Jan Babela, Michal Munk, and Dasa Munkova as creators, with Constantine the Philosopher University in Nitra and University of Pardubice affiliations. The record identifies Zenodo as publisher and declares [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Its README also states CC-BY 4.0 and provides the DOI and contact for Jan Babela. These are source-stated metadata; they do not independently establish the underlying utility's identity or rights chain beyond the deposited record.

### Contents and label semantics

The official page lists `input_model_potenc_predXfault7_A.csv` (818.5 kB; MD5 shown by Zenodo as `ae08cf142a6128f9ddc205a2ccbf80a9`) and `README.txt` (1.4 kB). The README describes hourly data from an anonymized urban water distribution network, combining SCADA-related, pumping-energy, and environmental signals. It says the available columns are anomaly scores on a 0–100 scale, with `NULL` for unavailable/downtime readings. The main label, `fault_d7`, is a binary indicator for being within ±7 days of a recorded real leak event in PTIS.

This is **not** a precise leak-onset label. Positive hours include a broad time window around an event, and the actual event times/identifiers are not established in the metadata reviewed. The listed predictor columns include scores produced by Elastic ML and Isolation Forest. Until the score-generation windows, fit periods, and input/label separation are documented, these columns may contain look-ahead or event-proximity information. They must not be assumed to be raw pressure or flow measurements. Do not include `fault_d7`, direct event metadata, or any feature derived from future or label-informed data in predictors.

### Suitability

Potentially useful for a separate, real-utility anomaly-score/repair-proximity study, but not yet a defensible direct leak detector. Before training, inspect the actual file, counts, date coverage, nulls, duplicate timestamps, class distribution, feature provenance, and whether timestamps/events permit an embargoed chronological split. With ±7-day labels, at least a seven-day boundary embargo is necessary, plus any feature lookback/window length. If the anomaly scores are non-causal or their provenance cannot be established, exclude them or stop the supervised experiment.

**Acquisition:** the files were not saved locally. The official Zenodo page and README were readable, but this runtime could not make outbound HTTP requests from the shell. Published byte counts and checksum are not a substitute for locally verified bytes and hashes.

## 2. Experimental LeakTestbed — Mendeley version 2

### Provenance and rights

The official [Mendeley Data version 2 page](https://data.mendeley.com/datasets/xw44wv2g88/2) lists Mohsen Aghashahi, Lina Sela, and M. Katherine Banks as contributors, DOI `10.17632/xw44wv2g88.2`, and CC BY 4.0. The associated Data in Brief paper describes a laboratory-scale testbed at Texas A&M University. This is controlled experimental data, not utility field SCADA.

### Contents and label semantics

The Mendeley source describes 280 recorded 30-second signals from a 47 m, 152.4 mm PVC testbed. Five conditions are represented: longitudinal crack (LC), circumferential crack (CC), gasket leak (GL), orifice leak (OL), and no leak (NL). Experimental factors include looped/branched topology, background flow (including a transient condition), and background noise. It reports two accelerometers, two hydrophones, and two dynamic-pressure sensors. Mendeley describes accelerometer and dynamic-pressure files as CSV and hydrophone data as 8 kHz RAW with a provided conversion script. The paper reports 51.2 kHz for acceleration and dynamic-pressure measurements and 8 kHz for hydrophone measurements.

The classes are induced experimental conditions, which is substantially clearer than a ±7-day field label. The 280 signals are not 280 independent utility leak events. Multiple sensors and conditions may correspond to the same experimental run or closely related settings; filenames/metadata must be inspected and grouped before splitting. A random row/window split would be invalid. The official page showed a Download All control, but its complete file inventory and byte sizes were not available in the accessible page rendering.

### Suitability

This is the clearest supervised candidate for a small sensor-signal classification prototype. It requires its own signal-processing pipeline (CSV/raw parsing, per-signal feature extraction or temporal model), not the existing SCADA-window feature pipeline. Evaluation should hold out entire experimental configurations or run groups, report per-class metrics, and emphasize uncertainty due to the small number of independent runs. Laboratory results must not be described as real utility performance. A 90% signal-level score, if observed, would need group-held-out verification and class-balanced metrics before it meant anything.

**Acquisition:** not downloaded. The request to the official Mendeley public API from this environment failed with `Unable to connect to the remote server`; no unofficial source was used.

## 3. LeakDB

### Provenance, rights, and access

The [WaterBenchmarkHub LeakDB description](https://waterfutures.github.io/WaterBenchmarkHub/benchmarks/KIOS-LeakDB.html) identifies the benchmark and points to official research material. The current [KIOS-authored Zenodo dataset record](https://zenodo.org/records/13985057) lists Stelios G. Vrachimis, Marios S. Kyriakou, Demetrios G. Eliades, and Marios M. Polycarpou of KIOS Research and Innovation Center of Excellence, a `LeakDB.zip` archive (13.9 GB, MD5 `d607929ef7caea432e663aee8071f2d7`), and CC BY 4.0. The record links the [KIOS-Research/LeakDB repository](https://github.com/KIOS-Research/LeakDB).

There is a license metadata discrepancy: WaterBenchmarkHub's documentation example for the LeakDB resource identifies EUPL-1.2, while the KIOS-authored 2024 Zenodo dataset archive declares CC BY 4.0. They may refer to different resource/version components, but that has not been established. Keep the archive private and do not redistribute until the applicable dataset terms are reconciled. The Python package/toolkit code may have its own license separate from the data.

### Contents and labels

WaterBenchmarkHub describes 1,000 scenarios each for Net1 and Hanoi, with pressure, demand, and flow measurements, leak location/type (including abrupt and incipient events), and labels for each 30-minute time step. Some scenarios have no leak. The archive is simulated, not measured utility data. The separate network/simulator conditions mean whole scenarios—and preferably whole network/operating-condition groups—must be held out. Time windows from one scenario may never be split across train and test.

### Suitability

The scenario count and explicit time labels make LeakDB attractive for a separate simulated-network generalization experiment. It cannot establish real-world utility performance or be mixed with measured datasets as if modalities and label definitions were interchangeable. At 13.9 GB, archive extraction also needs a separate disk-capacity check. No archive was downloaded in this environment.

## Cross-dataset comparison and 90% accuracy

| Criterion | Zenodo utility | Mendeley testbed | LeakDB |
|---|---|---|---|
| Data are measured? | Utility-derived measurements/scores, according to deposit metadata | Yes, controlled laboratory experiment | No, simulated scenarios |
| Label precision | ±7-day proximity to reported leak | Explicit induced leak/no-leak test condition | Per-time-step scenario leak label |
| Primary modalities | Hourly anomaly-score columns; not established as raw channels | Acoustic, vibration, dynamic pressure | Simulated pressure, demand, flow |
| Independent-group evidence | Event IDs/group metadata unavailable until files audited | Experimental-run/configuration grouping required | Scenario IDs available in stated layout |
| Main risk | Precomputed anomaly features and broad labels | Small lab sample/domain shift | Simulation-to-real domain gap and license metadata mismatch |

The 90% accuracy goal is not a training objective until data are acquired and split safely. Accuracy alone is inadequate: each report must show prevalence, balanced accuracy, per-class recall, PR-AUC, grouped/temporal holdout design, and event/group counts. No test-set tuning is acceptable. Scores from these datasets must remain separate; the utility dataset, lab testbed, LeakDB, BattLeDIM, KIOS repair reports, and synthetic v4–v6 data represent different domains and labels.

## Acquisition result and next step

- Shell HTTP access to the official Mendeley public API and direct Zenodo CSV download failed with `Unable to connect to the remote server`.
- No local archive/CSV was created or overwritten; the three target staging paths did not exist at inspection time.
- `dataset/private_staging/` is Git-ignored.
- Disk space was observable as approximately 41.9 GB free, but Windows volume enumeration returned access denied; this does not remove the need to recheck capacity before extracting LeakDB.
- No dataset was imported into a release, no annotations or records were created, and no training was run.

**Minimum next action:** restore network access or download the official Mendeley version-2 archive and Zenodo utility CSV through their official browser pages into separate ignored staging folders, preserving archives and recording SHA-256. Audit the actual file inventories before selecting a model experiment. Treat LeakDB as a later, separate acquisition because of its 13.9 GB size and license metadata discrepancy.

## Official references

- [Zenodo 15096167 record](https://zenodo.org/records/15096167) and its [README](https://zenodo.org/records/15096167/files/README.txt?download=1).
- [Mendeley LeakTestbed version 2](https://data.mendeley.com/datasets/xw44wv2g88/2).
- [LeakDB WaterBenchmarkHub benchmark](https://waterfutures.github.io/WaterBenchmarkHub/benchmarks/KIOS-LeakDB.html), [KIOS-authored Zenodo data archive](https://zenodo.org/records/13985057), and [KIOS source repository](https://github.com/KIOS-Research/LeakDB).
- [LeakTestbed Data in Brief article](https://pmc.ncbi.nlm.nih.gov/articles/PMC10147960/).
