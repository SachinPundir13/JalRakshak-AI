# JalRakshak AI — Multi-Dataset Leakage Research Audit

**Audit date:** 2026-11-30  
**Decision: NO-GO for training now.** Mendeley LeakTestbed is the only promising candidate for a small, separate supervised experiment, but its delivered CSV time axis, CSV/RAW durations, and completeness evidence conflict with the published acquisition description. Resolve the timebase and completeness issues, then validate hydrophone decoding and quality. The other two sources do not currently support a defensible new supervised detector.

No model was trained. Original downloads were left in place. No application, database, dependency, or V4–V6 experiment artifact was modified.

## 1. File inventory, hashes, and integrity

SHA-256 was calculated for every file in the three requested directories. The four BattLeDIM CSVs also match their publisher MD5 values. Each of the three Mendeley ZIPs passed `zipfile.testzip()` (no CRC error); all contained CSVs were parsed successfully. These checks establish local file/read integrity, not that upstream archives were complete before download. The Mendeley source did not provide a publisher checksum that could be matched to these local ZIPs.

| Dataset | Relative file | Bytes | SHA-256 | Verification |
|---|---|---:|---|---|
| Utility | `urban_water_utility_2026/input_model_potenc_predXfault7_A.csv` | 818,525 | `5ed3fea7735eb51bdc191c4fc50d60c6e14507e88f43ead799e3016264d6e0f9` | Readable; MD5 matches Zenodo |
| Utility | `urban_water_utility_2026/README.txt` | 1,441 | `b70c95af86623e8f06aca43087cfc5e24206bcf8cd0d3020677fb5a6fa1f17b3` | Readable; MD5 matches Zenodo |
| LeakTestbed | `leaktestbed/Accelerometer.zip` | 459,278,311 | `8d6b3aa2daa8aa1378cb4cd52058b764b9abe335d3f1972921e050ba4e9f9ed4` | ZIP CRC pass; 80 CSVs parsed |
| LeakTestbed | `leaktestbed/Dynamic Pressure Sensor.zip` | 562,748,973 | `763823c41373312513e225bb742b8e6d01f9e47bb4e9127d7f73256ee32525f6` | ZIP CRC pass; 80 CSVs parsed |
| LeakTestbed | `leaktestbed/Hydrophone.zip` | 63,994,754 | `d070b62306e1146072bc6929c64203af95e2a1df21a52ce6d93fe1a75395a38d` | ZIP CRC pass; 122 RAW members present, not decoded |
| BattLeDIM 2018 | `battledim_2018/2018_SCADA_Demands.csv` | 56,499,753 | `713d9f03ff94128f44c7d8036a032cc1d7eebcbbc94fda9def2bbc3efc047dd5` | Readable; MD5 matches Zenodo |
| BattLeDIM 2018 | `battledim_2018/2018_SCADA_Flows.csv` | 4,023,420 | `7f7e8625c9d92b083ee079a54cffb9ef803876de1e35017c1da0455968daf3ff` | Readable; MD5 matches Zenodo |
| BattLeDIM 2018 | `battledim_2018/2018_SCADA_Levels.csv` | 2,721,000 | `a1fc5f0229448a620b6220f4d079b3162a255b3070acdce448608fbfc760903c` | Readable; MD5 matches Zenodo |
| BattLeDIM 2018 | `battledim_2018/2018_SCADA_Pressures.csv` | 22,593,812 | `7782d890a7195699be94ddc01cba392da7ca285908afff619065a9616e04dcae` | Readable; MD5 matches Zenodo |

The local utility folder contains its README and CSV. The Mendeley ZIPs contain only sensor data files—no bundled README, license file, or hydrophone conversion script. The BattLeDIM staging folder contains only the four listed CSVs. BattLeDIM's separate event configuration is already present at `backend/ai/leakage/data/battledim_leaks_2018.csv` and was read as supporting label metadata; it is not one of the downloaded files inventoried above.

## 2. Dataset findings

### A. Real utility-derived hourly anomaly-score dataset

Official source: [Zenodo 15096167](https://zenodo.org/records/15096167), [publisher README](https://zenodo.org/records/15096167/files/README.txt?download=1). The record declares CC BY 4.0. It lists the two files above, whose local MD5 hashes match the published values.

| Property | Observed |
|---|---|
| Rows / columns | 8,737 rows × 20 columns |
| Coverage / cadence | 2021-12-31 23:00 through 2022-12-30 23:00; exactly hourly, 8,736 one-hour differences; timestamps are timezone-naive |
| Columns | `timestamp`, `fault_d7`, and 18 numeric features; numeric feature families are pumping/energy, water-source sensor, environmental-temperature and groundwater anomaly scores |
| Raw measurements | No raw pressure or flow channels are present in this table; the published README describes the numeric features as scores on a 0–100 scale |
| Missingness / duplicates | 14,645 missing predictor cells; no missing timestamps/labels, no duplicate timestamps, and no exact duplicate rows |
| Label counts | `fault_d7=1`: 6,432 (73.62%); `fault_d7=0`: 2,305 (26.38%) |
| Label runs | 34 contiguous positive runs and 35 zero-label runs; these are not confirmed independent events or confirmed normal periods |
| Independent event count | Unknown: no event IDs/event table in the delivered CSV/README |

The README defines `fault_d7` as proximity within ±7 days of PTIS-recorded leaks, not leak onset or known active-leak state. Numerous one-day positive runs separated by short negative runs do not establish the label-generation rule; reconcile them with event records before modeling. The scores were generated with Elastic ML and Isolation Forest, but their fit window and causality are undocumented. Contemporaneous correlation is not sufficient to rule out full-series/future information. Exclude these features until their generation procedure is shown to be causal and independent of the label. Even then, this would be a one-network **event-proximity** task, not raw-sensor leak detection.

**Suitability:** no-go for the intended detector. A narrow proxy-label experiment might be considered only after obtaining event timestamps/IDs and score provenance. A 73.62% majority-class accuracy baseline makes raw accuracy particularly misleading.

### B. Mendeley LeakTestbed

Official source: [Mendeley Data v2, DOI 10.17632/xw44wv2g88.2](https://data.mendeley.com/datasets/xw44wv2g88/2); [associated Data in Brief paper](https://doi.org/10.1016/j.dib.2023.109148). Mendeley declares CC BY 4.0 and describes a 47 m, 152.4 mm PVC laboratory testbed, 280 signals, four induced leak types, and no-leak measurements. The paper/source description reports 30-second acquisitions, 51.2 kHz accelerometer/dynamic-pressure sampling and 8 kHz hydrophone sampling.

#### Archive contents and labels

| Archive | Members verified | Actual data members | Per-class files |
|---|---:|---:|---|
| Accelerometer | 93 ZIP entries | 80 CSV | 16 each: circumferential crack, gasket leak, longitudinal crack, no-leak, orifice leak |
| Dynamic Pressure Sensor | 93 ZIP entries | 80 CSV | 16 each of the same five classes |
| Hydrophone | 136 ZIP entries | 122 RAW: 120 class recordings + 2 background-noise references | 24 each of the five classes, plus 2 background-noise references |

Across the 280 class-labelled sensor signals, each of the five categories contributes 56 files (balanced **by signal file**). These are not 280 independent experiments: A1/A2, P1/P2, and H1/H2 are multiple sensors, and the file names encode shared topology/class/flow/noise conditions. File names provide condition group keys, but there is no explicit capture/run ID. Accelerometer and pressure files provide 8 filename condition groups per class each; hydrophones provide 12 per class. Treat these as conservative grouping keys, not proven counts of independent trials. Two ambient background-noise RAW files are not additional no-leak condition trials.

The labels are controlled induced states: `LC`, `CC`, `GL`, `OL`, and `NL`. Conditions vary between looped/branched topology and background flow (`ND`, 0.18, 0.47 L/s, transient); hydrophone files additionally encode noise/no-noise settings. A useful binary target is leak type vs `NL`, while five-class classification should retain the four leak morphologies and `NL`. Do not derive target from values or allow label-bearing filenames into model features.

#### Readability, timing, completeness, and hydrophone format

- Both CSV archives pass ZIP CRC validation. All 160 CSV files parsed with headers `Sample,Value`; every file had numeric finite values, no missing cells, no duplicate sample times/rows, and strictly increasing `Sample` values.
- Accelerometer files range from **869,713 to 1,048,572 rows**, with `Sample` coverage **33.97–40.96 seconds**. Dynamic-pressure files range from **900,909 to 1,048,572 rows**, coverage **35.19–40.96 seconds**.
- The CSV `Sample` coordinate is serialized on a nominal **25,600 samples/second** grid: for example, the 1,048,572-row files end at `40.95980469`, matching `(rows - 1) / 25,600` to the stored decimal precision. The paper instead reports a **51.2 kS/s** NI-9234 acquisition setting. These facts establish the stored CSV timebase, but do not establish whether the rows were decimated by two, the time axis was regenerated, or the paper's nominal rate does not describe the delivered CSV representation. Do not silently relabel the files as 51.2 kHz.
- The paper and Mendeley v2 record describe **30-second** recordings. All scanned CSVs span more than 30 seconds; at the CSV's 25.6 kHz timebase, 30 seconds would contain 768,000 samples, fewer than every observed file. The discrepancy is not explained by a simple zero-based indexing convention because the `Sample` values start at zero and progress through the longer durations. Whether the extra portion is deliberate pre/post-capture data or an acquisition/export issue is undocumented.
- Three CSVs have exactly **1,048,572 data rows**, three rows below Excel's maximum worksheet capacity after a header: `Accelerometer/Branched/Longitudinal Crack/BR_LC_Transient_A1.csv`; `Dynamic Pressure Sensor/Looped/Orifice Leak/LO_OL_Transient_P2.csv`; and `Dynamic Pressure Sensor/Branched/Longitudinal Crack/BR_LC_0.47 LPS_P1.csv`. This proximity is a concrete warning, not proof of truncation. ZIP CRC only verifies that each archived member matches its CRC; the local archives contain no alternate full copy or publisher checksum/dimension manifest to establish completeness. The paper's 30-second description also does not reconcile the longer CSVs.
- Hydrophone files are more interpretable than the earlier local-only review suggested. The paper specifies **8,000 Hz, mono, signed 32-bit PCM, little-endian** RAW data and prints a Python SoundFile reading recipe; the official Mendeley v2 page also says a converter script is part of the dataset. That script is **not** in any of the three local ZIPs, but the published format parameters are sufficient to define a decoder. No RAW samples were decoded in this audit. All 122 RAW members have lengths divisible by four; under the paper's mono PCM32/8 kHz specification, their byte lengths imply **34.93–61.31 seconds**, again inconsistent with the stated 30 seconds. This is a size-based duration inference conditional on the published encoding, not an independently decoded measurement.

The local archives contain only the sensor files, not a standalone license or converter file. The official Mendeley v2 page declares CC BY 4.0. This audit is not a legal opinion; retain attribution with any later research outputs.

#### Experiment units and suitability

The publisher describes **280 sensor signals/experiments**, but the archive has **280 class-labelled signal files** that include multiple sensor positions and modalities for shared testbed conditions. Filename parsing yields 40 accelerometer condition groups and 40 dynamic-pressure condition groups (2 topologies × 5 labels × 4 background-flow conditions), plus 60 hydrophone groups (2 topologies × 5 labels × 6 flow/noise conditions). The 40 multimodal S1 condition groups generate paired sensor outputs across accelerometer, pressure, and hydrophone; 20 additional S2 groups are hydrophone-only. There are thus **60 filename-reconstructable scenario-condition groups**, not 280 demonstrated independent capture runs. No explicit capture/run IDs are present, so the true number of independent repeated experiments cannot be verified.

For a future single-modality study, group both sensor positions and all windows from a condition together. A stricter background-condition holdout would group by topology × background condition across labels, leaving only 8 groups for accelerometer/pressure or 12 for hydrophone; this is a very small basis for train/validation/test and uncertainty estimates. Do not claim independent-run validation from filenames alone.

**Suitability:** the five balanced, explicit induced-state labels and measured lab signals justify a **separate laboratory classification study in principle**. The current archive is **NO-GO for training** until the 25.6 kHz exported axis versus 51.2 kS/s acquisition setting and the 30-second versus longer-file durations are reconciled, and completeness of the three near-limit CSVs is established or those files are excluded under a documented rule. Hydrophone encoding is documented, but decoding and signal-level quality checks remain to be run. Any future result must be described as laboratory testbed classification, not municipal-network leakage detection.

### C. BattLeDIM 2018

Official source: [Zenodo record 4017659](https://zenodo.org/records/4017659), which declares CC BY 4.0 and lists the four CSVs and MD5 hashes. All local hashes above match. The local directory has no README/license file; the existing [advanced BattLeDIM report](BATTLEDIM_2018_ADVANCED_MODEL_REPORT.md) and official record describe the formats and units.

| File | Rows × columns | Channels (excluding timestamp) | Measurement type / units |
|---|---:|---:|---|
| Pressures | 105,120 × 34 | 33 | Pressure, m |
| Demands | 105,120 × 83 | 82 | AMR demand, L/h |
| Flows | 105,120 × 4 | 3 | Flow, m³/h |
| Levels | 105,120 × 2 | 1 | Tank level, m |

All tables cover 2018-01-01 00:00 to 2018-12-31 23:55 at five-minute cadence. The 4 CSVs have no missing cells, duplicate timestamps, or duplicate rows. They are simulator-generated L-Town benchmark SCADA, not measured municipal telemetry (the network is modeled after a real network).

The supporting local event configuration has **14 injected events**: 8 incipient and 6 abrupt. Their intervals overlap in **38 event pairs** and form one connected overlap group because several incipient events persist to year-end. If “active leak” is derived from any event's start/end interval, 102,942/105,120 five-minute rows (97.93%) are active and 2,178 are outside all intervals. This is not the same target as the prior onset-within-three-days benchmark. That earlier 2018 development run scored 27 positive days in its 263-day outer evaluation; the best ML AUC was 0.580, while a pressure-drop rule reached 0.722. These historical results were not rerun here. The same 2018 year has already been used for model development, and the 2019 second-look result was already examined; do not retune against it.

**Suitability:** technically supports supervised scenario/onset experiments, but only 14 highly overlapping simulated leak events and an already-used development year are available. No event-independent split exists if whole overlapping active-event intervals must remain together. A forward temporal study can answer a narrower prospective question, but it is not an independent event holdout. Do not use these files to claim utility-field performance.

## 3. Compatibility and leakage risks

| Dataset | Domain / target | Measurements | Compatibility conclusion |
|---|---|---|---|
| Utility | Real utility-derived, hourly ±7-day proximity | Precomputed anomaly scores, not raw pressure/flow | Different target and feature representation; unresolved score leakage |
| LeakTestbed | Controlled laboratory induced leak/no-leak morphology | High-rate vibration, dynamic pressure, hydrophone signals | Real measurements, but lab signal classification; separate modality/model and experiment groups |
| BattLeDIM | Simulated L-Town leak scenario/onset | Five-minute pressure, demand, flow, tank level with physical units | Hydraulic benchmark; separate scenario/time-series model, previously weak result |

Do **not** pool datasets or sample rows across them. Their domains, sampling rates, feature units, and target semantics differ. Pooling would allow a model to identify source/domain rather than transferable leak evidence. The number of rows/sensor channels also greatly overstates the number of independent events or testbed conditions.

## 4. Evaluation plan

### Preferred first study: Mendeley-only, after data issue resolution

1. Ask for or locate authoritative export/acquisition notes or original untruncated recordings that explain the 51.2 kS/s DAQ setting versus 25.6 kHz CSV time axis, 30-second paper duration versus longer CSV/RAW lengths, and the three near-row-limit CSVs. Preserve the original ZIPs. The article documents a RAW decoder format, so the remaining hydrophone blocker is duration/quality validation rather than an unknown encoding.
2. Use a **separate model per modality** first. Do not concatenate acceleration, pressure, and hydrophone vectors. Compare simple per-recording time/frequency feature baselines (e.g. logistic regression, random forest or SVM) before sequence models.
3. Treat one whole experimental condition as the indivisible group; include all paired sensor positions and all overlapping windows from a recording in the same split. Stratify group assignment so each split has all five labels. Use nested group CV for development and reserve a condition-group holdout if the small group count permits. Do not random-split windows or sensor recordings.
4. Fit preprocessing, scaling, feature selection, class weights/resampling, model choice and threshold on training/validation only. Report per-class precision/recall/F1, macro-F1, balanced accuracy, confusion matrix, multiclass ROC-AUC/PR-AUC where defined, and binary leak-vs-no-leak false alarms per no-leak trial. Bootstrap by experiment group, not rows.
5. Present results explicitly as **laboratory testbed performance**. A 90% signal/window accuracy without group-held-out balanced metrics is not evidence of generalization.

### Other datasets

- **Utility:** only after obtaining event IDs/timestamps and author confirmation of causal score generation. Use chronological periods, group full event windows, purge at least ±7 days plus maximum feature lookback at boundaries, and report proximity-classification rather than onset detection. The current 34 positive runs cannot substitute for event IDs.
- **BattLeDIM:** preserve the completed 2018 research result. If a new analysis is justified, use only a preregistered forward-time question with the historical 2018 work disclosed; keep every event/time window grouped and never tune on the already examined 2019 results. The 14 events' interval overlap makes a genuinely event-independent split infeasible in this year.
- **Imbalance:** any weights, resampling and thresholds are training/validation-only. Use balanced accuracy, PR-AUC, per-class/event recall, and false alarms alongside accuracy. Never optimize against the test set or the 90% goal.

## 5. Final GO/NO-GO and fastest defensible route

### **NO-GO for training now**

The utility dataset has weak, coarse labels and derived features with unresolved causality. BattLeDIM is simulated, has only 14 highly overlapping events, and its 2018 development/2019 second-look have already been used. Mendeley remains the best candidate for a separate lab study, but the delivered CSV timebase is 25.6 kHz against the paper's 51.2 kS/s acquisition setting; all CSV and conditionally decoded RAW durations exceed the published 30 seconds; and three CSVs sit just below the spreadsheet row ceiling. The encoding of hydrophone data is documented, but the true independent run count and archive completeness remain unknown. Training before resolving timing and completeness risks would make signal features and any split-level claims difficult to defend.

**Fastest scientifically defensible path:** get authoritative clarification or original recording/export files resolving the rate and duration mismatches and completeness of the three near-limit CSVs; then validate the documented hydrophone RAW decoder; then run a small Mendeley-only, one-modality, condition-grouped baseline with a locked holdout. Keep utility and BattLeDIM results separate. Do not target 90% as a selection criterion; disclose laboratory-domain limits and the absence of run IDs.

## Changes

Updated this comparative report and created `MENDELEY_DATASET_VALIDATION_REPORT.md`. Archives and source members were read in place; none were extracted over or edited. No model, dataset release, application behavior, database, dependency, or V4–V6 artifact was changed.
