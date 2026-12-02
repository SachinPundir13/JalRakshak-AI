# WDSEventDB Dataset Acquisition and Suitability Audit

**Acquisition: GO — completed from the official Zenodo record.**  
**Training: NO-GO for a defensible final model on the current archive; conditional GO for a small, explicitly lab-scoped exploratory baseline after metadata and event-group issues are addressed.**

Audit date: 2026-11-30. Dataset files remain in Git-ignored private staging. No model was trained.

## 1. Official source, provenance, and license

- Dataset record: [Zenodo WDSEventDB v1, DOI 10.5281/zenodo.17547955](https://zenodo.org/records/17547955), published 2025-11-06. The record names Nazia Raza, Oluwabunmi Iwakin, Daniela Vilacres, Saskia Anindya Putri, and Faegheh Moazeni, all affiliated with Lehigh University.
- The authors’ [GitHub repository](https://github.com/Moazeni-s-Concise-Lab/WDSEventDB) and the associated [ASCE EWRI 2026 paper](https://doi.org/10.1061/9780784486931.069) describe measurements collected in real time from the CONCISE Research Lab’s sensor-instrumented laboratory water-distribution testbed. The leakage condition is induced by opening inactive valves to create an additional flow path; it is not a leak report from a municipal utility.
- The Zenodo record declares **Creative Commons Attribution 4.0 International (CC BY 4.0)**. That license permits sharing and adaptation, including for commercial purposes, provided attribution and the license link are supplied, changes are indicated, and no additional restrictions are imposed. Do not imply author endorsement. [CC BY 4.0 legal code](https://creativecommons.org/licenses/by/4.0/legalcode).
- The authors’ GitHub repository separately displays a **CC0 1.0** license. The difference between Zenodo’s CC BY 4.0 and GitHub’s CC0 declaration is unresolved. This acquisition came from Zenodo; use the Zenodo CC BY 4.0 terms conservatively for any later use and cite the dataset and paper. Do not treat the repository license as proof of the rights to third-party material. No license or README is included inside the downloaded ZIP.
- The Zenodo record’s related-works section also points to DOI `10.1016/j.dib.2023.109148`, which is the separate Aghashashi, Sela, and Banks LeakTestbed data paper, not the WDSEventDB paper. The WDSEventDB paper is the 2026 ASCE conference paper linked above. This appears to be an incorrect related-work reference on Zenodo and should not be used as the WDSEventDB paper citation.

The license supports research use of the Zenodo archive with attribution. The record does not separately state how model weights trained on the data should be licensed; assess that before distributing weights or derived data publicly.

## 2. Download and the 2.3 MB / 1.3 GB discrepancy

The Zenodo record lists one downloadable file:

| Exact record filename | Record-displayed size | Locally downloaded size | Zenodo MD5 | Local SHA-256 |
|---|---:|---:|---|---|
| `WDSEventDB.zip` | 2.3 MB | 2,265,766 bytes | `4ac57517151a5958ebc2226954254f8d` | `d1452c4a311f2c3132ddda1b78caab4c782f5c658553c5e32266cee230db459c` |

The local MD5 exactly matches Zenodo’s published checksum. `zipfile.testzip()` returned no bad member. The archive’s uncompressed member total is 2,325,417 bytes.

The Zenodo page’s separate **1.3 GB “Data volume”** is not the ZIP’s expanded size. Zenodo defines downloaded data volume as the aggregate bytes downloaded from the record across users (and by default across versions), not the record’s stored payload size. [Zenodo usage-statistics definition](https://support.zenodo.org/help/en-gb/4-usage-statistics/15-what-is-a-view-download-data-volume). The 2.3 MB file listing is consistent with the locally verified 2.27 MB archive. No 1.3 GB file was downloaded.

### Private staging contents

Downloaded from the official Zenodo file link to:

`dataset/private_staging/wdseventdb/WDSEventDB.zip`

The path is covered by the repository `.gitignore` rule `dataset/private_staging/`. The archive was not overwritten, edited, or extracted onto disk. Workbook inspection below read the XLSX members directly from the ZIP in memory. The archive contains **9 Excel workbooks** plus macOS metadata entries; it contains no separate README or license file.

## 3. Contents, measurements, labels, and data quality

The associated paper describes a 16-column, **1 Hz** SCADA series: four pressure channels, four flow channels, five VFD channels, two analog-valve channels, and `Labels`. Pressure and flow are reported by the paper in psi and cubic feet per minute (cfm), respectively; analog-valve values are opening percentages. The XLSX files contain numeric samples and a binary `Labels` column (`0` normal, `1` anomalous). There is no timestamp column; each workbook has a single worksheet, often named with a date/time. Use row order as time only under the paper’s 1 Hz sampling description.

These are sensor/SCADA measurements saved as XLSX, not simulated hydraulic traces or high-frequency raw acoustic signals. They come from a lab testbed and include system operating controls as features. The physically induced leakage is a controlled laboratory event. This is materially closer to measured system behavior than simulated BattLeDIM data, but it is not field utility data.

| Scenario folder | Workbooks | Rows actually read | Label 0 | Label 1 | Label-1 contiguous runs in archive | Paper-reported unique events |
|---|---:|---:|---:|---:|---:|---:|
| `Clean` | 1 | 9,743 | 9,743 | 0 | 0 | 0 |
| `Leakage` | 3 | 4,108 | 1,970 | 2,138 | 3 (one per workbook) | 5 |
| `Cyberattack` | 1 | 5,869 | 5,154 | 715 | 4 | 4 |
| `Sensor Failure` | 4 | 5,445 | 4,835 | 610 | 7 | 7 |
| **Total** | **9** | **25,165** | **21,702** | **3,463** | **14** | **16 event instances across event categories** |

All nine workbooks opened successfully with the existing Python `openpyxl` installation. Every workbook has one sheet, 16 columns with identical headers, and numeric body cells; there were no missing or nonnumeric body cells. No dependency was installed. The counts above were calculated from the actual files, not inferred from the paper.

### Exact workbook inventory

Sizes are uncompressed XLSX member sizes within the downloaded ZIP. SHA-256 values are for those exact ZIP members, computed without extracting or modifying the archive.

| Workbook in `WDSEventDB.zip` | Bytes | SHA-256 | Observed data rows | Notes |
|---|---:|---|---:|---|
| `WDSEventDB/Clean/CleanData.xlsx` | 847,676 | `b1bb33ece43ca87267c84adcbddf3b5a44b098485d0fc3496cc5fd0668245bc1` | 9,743 | All labels 0; sheet `NormalOperation` |
| `WDSEventDB/Leakage/LeakEvent1.xlsx` | 128,849 | `98f67224850fb7ea9cf55e14a2965e7eb7e7e76852d81cb5ae72380e769c61bf` | 1,368 | 540 normal, 828 anomaly; 1 label-1 run; sheet `9-6-2024 7-54-01 PM` |
| `WDSEventDB/Leakage/LeakEvent2.xlsx` | 131,362 | `37e3fecebc6a6f9b616dc5b8a2398f361bfc4ea877fd552681624519670f89ad` | 1,385 | 771 normal, 614 anomaly; 1 label-1 run; sheet `9-28-2025 12-43-22 PM` |
| `WDSEventDB/Leakage/LeakEvent3.xlsx` | 125,739 | `2d7b3ba14a5da931f9d13259aa044533d4db5acc076c19c284d4145288c6cac1` | 1,355 | 659 normal, 696 anomaly; 1 label-1 run; sheet `10-21-2025 3-08-38 PM` |
| `WDSEventDB/Cyberattack/CyberEvent1-4.xlsx` | 532,788 | `4971d13475ab21d4805f78bcb9bbb8b18de6d8b552a54ed70d098099d94fc99e` | 5,869 | 5,154 normal, 715 anomaly; 4 label-1 runs; sheet `TestSet_4Resets` |
| `WDSEventDB/Sensor Failure/SensorEvent1.xlsx` | 127,335 | `7874e4d5990bd8101dc6bd86476bc8cbabd7a986b220fd54f8f6e7385e4c0826` | 1,360 | 1,183 normal, 177 anomaly; 1 label-1 run; sheet `10-21-2025 2-09-59 PM` |
| `WDSEventDB/Sensor Failure/SensorEvent23.xlsx` | 127,915 | `465eb4e3ad5dba47d1e91399dae21ebde6e53c82e947c5794998d84bf0233d7f` | 1,362 | 1,210 normal, 152 anomaly; 2 label-1 runs; sheet `10-21-2025 1-41-52 PM` |
| `WDSEventDB/Sensor Failure/SensorEvent45.xlsx` | 138,307 | `d8a825097ceb657574ac0e9ba9a1b802a5d4f5fe71faa9f7ffc888bece6ec955` | 1,361 | 1,202 normal, 159 anomaly; 2 label-1 runs; sheet `10-21-2025 11-27-13 AM` |
| `WDSEventDB/Sensor Failure/SensorEvent67.xlsx` | 127,848 | `5b67ce752f54c0a0b4619ed0a30394dac942c621dff49ae098defd51f8c03c71` | 1,362 | 1,240 normal, 122 anomaly; 2 label-1 runs; sheet `10-21-2025 9-45-08 AM` |

### Archive-versus-paper discrepancies

1. **Leak count versus label runs:** the paper reports five leakage events. The ZIP has three leakage workbooks, each with one contiguous `Labels=1` segment. These may contain multiple physical valve-opening events in a single labeled segment, but the XLSX files do not expose five separate event IDs or boundaries. The five-event claim cannot be reconstructed from the delivered labels alone.
2. **Sensor-failure row count:** the paper reports 5,455 rows (4,845 normal + 610 anomalous); the archive contains 5,445 rows (4,835 normal + 610 anomalous). The ten-row difference is entirely in the normal samples. The archive itself is CRC-valid; the reason for this table/archive discrepancy is unknown.
3. **VFD description versus values:** the paper describes VFD columns as binary on/off values. In the actual workbooks, `VFD 1` ranges 0–100, `VFD 3` 35–61, and `VFD 4-2` 40–60; `VFD 2` and `VFD 4-1` are constant zero. These observed values are not all binary. The actual meaning/scaling of these channels needs clarification before selecting features. Flow columns also have differing ranges (for example, `Water Flow 1` and `Water Flow 4` reach about 40.099 while `Water Flow 2` and `Water Flow 3` remain below about 0.612); this may reflect channel mapping/scale, but is not resolved by the files.
4. **Leak/event labels:** labels are binary normal/anomalous. The `Leakage` folder's positives correspond to induced leakage scenarios, while positives in `Cyberattack` and `Sensor Failure` denote different event types. Do not pool every label-1 row across folders as “leak.” The label column and event-bearing workbook/sheet names must never be model input features.

## 4. Independent experiments and split feasibility

The paper reports **five leakage events**. The archive provides **three timestamped leakage workbooks/sessions** and only three contiguous positive label runs. The sheet names provide candidate session timestamps, but no explicit capture ID, event ID for the five leak events, or timestamp per row. The number of independent physical leak experiments cannot be verified as five from the archive; three is the maximum observable leakage recording-session grouping level.

There are nine workbook sessions overall: one clean workbook, three leakage workbooks, one cyberattack workbook, and four sensor-failure workbooks. Sensor-failure and cyberattack positive-run counts align with the paper’s unique-event counts, but multiple event runs within a workbook are still not separate recording sessions.

A random row split is invalid: at the reported 1 Hz cadence, adjacent rows in each sequence are temporally dependent, and the same event spans a continuous label block. A split by whole workbook/session is the minimum acceptable protocol. Three leakage sessions technically permit one-session-held-out folds, but are too few for a robust three-way train/validation/test design, reliable threshold selection, and stable uncertainty intervals. A leave-one-leak-session-out result could be reported only as exploratory, with three folds and event-level caveats. The paper's published baseline split protocol was not established as session-independent from the available paper text; its metrics should not be assumed to demonstrate this.

For a later exploratory run:

- Keep each workbook intact within one fold. Do not split its normal/anomalous rows or windows across folds.
- Keep the separate `CleanData.xlsx` capture as a whole group; do not randomly distribute its normal rows.
- Use `Leakage` rows only for the leak-specific binary target. Keep cyberattack and sensor-failure experiments separate unless the declared task is multi-event anomaly detection.
- Report session-level/event-level recall and false alarms in addition to sample metrics; do not present random row/window accuracy as independent generalization.
- Exclude filenames, sheet names, and `Labels` from input features. Use sample order only for causal feature computation; no explicit per-row timestamp is available.

## 5. Published baseline results and interpretation

The ASCE paper reports four baseline classifiers for **overall event detection** (leakage, cyberattack, and sensor failure together), not leakage-only performance:

| Model | Precision | Recall | F1 | Balanced accuracy |
|---|---:|---:|---:|---:|
| MLP | 0.941 | 0.683 | 0.792 | 0.838 |
| Logistic Regression | 0.925 | 0.611 | 0.736 | 0.802 |
| Naive Bayes | 0.921 | 0.362 | 0.519 | 0.678 |
| SVC | 1.000 | 0.271 | 0.426 | 0.635 |

The paper itself says the models miss a substantial number of events. These are not 90% accuracy results, are not leakage-only, and should not be transferred to JalRakshak’s leakage detector. The accessible paper reports precision, recall, F1, and balanced accuracy; no session-independent split or test protocol was established in this audit. [ASCE paper](https://doi.org/10.1061/9780784486931.069).

## 6. Suitability decision and next step

**Download: GO; completed and verified.** The official file is small and accessible. Its MD5 matches Zenodo, ZIP CRC passes, all nine workbooks open, and internal SHA-256s are recorded above.

**Training: conditional GO only for an exploratory, laboratory-only binary leakage/anomaly experiment; NO-GO for a final or broadly generalizable leakage model at present.** The data provide direct sensor features and 2,138 positive leak-labelled samples from three leak recording sessions. That is enough to test an event/session-grouped baseline pipeline, but the apparent 3-session limit is too small for robust independent training, validation, and test estimates. The five-event label mapping, VFD metadata, ten-row paper/archive discrepancy, and CC BY 4.0 versus GitHub CC0 declarations should be documented or clarified before a public release or strong performance claim.

This is measured laboratory testbed data with physically induced leakage conditions. It can support a distinct testbed research experiment, but it does not establish performance on buried municipal infrastructure or prove that 90% accuracy is achievable on real utility leaks.

## 7. Changes and verification

- Created this audit report.
- Downloaded one official Zenodo ZIP into `dataset/private_staging/wdseventdb/`; preserved the ZIP unchanged.
- Verified Zenodo MD5, local SHA-256, ZIP CRC, all nine workbook readability, schemas, labels, row totals, and member hashes.
- No model training, application code/database/dependency changes, V4/V5/V6 changes, or public dataset release.

