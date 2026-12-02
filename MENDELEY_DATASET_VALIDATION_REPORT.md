# Mendeley LeakTestbed Dataset Validation

**Decision: NO-GO for training from the current archive.** A separate, explicitly laboratory-scoped classification experiment is scientifically reasonable after the recording-timebase and completeness discrepancies are resolved. No model was trained in this audit.

## Scope and methods

The existing comparative audit was read first. The three local ZIP files were inspected in place under `dataset/private_staging/leaktestbed/`; source archives were neither extracted nor modified. ZIP CRC validation, prior full CSV parsing results, archive member paths/sizes, the official Mendeley v2 record, and its associated data article were compared. No hydrophone values were decoded. No application code, database, dependencies, V4/V5/V6 artifacts, or original data files were changed.

## Sources and published specification

- [Official Mendeley Data record, version 2, DOI 10.17632/xw44wv2g88.2](https://data.mendeley.com/datasets/xw44wv2g88/2): says there are 280 signals from a 47 m, 152.4 mm PVC laboratory testbed; each signal is 30 seconds; classes are LC, CC, GL, OL, and NL; CSVs are used for accelerometer/dynamic-pressure data and RAW for hydrophones at 8 kHz. It says a Python RAW conversion script is included and declares CC BY 4.0.
- Aghashashi, Sela, and Banks, [“Benchmarking dataset for leak detection and localization in water distribution systems,” *Data in Brief* 48 (2023), 109148](https://doi.org/10.1016/j.dib.2023.109148), [open article text](https://pmc.ncbi.nlm.nih.gov/articles/PMC10147960/): specifies 51.2 kS/s acquisition for accelerometers and dynamic pressure sensors, 8 kHz for hydrophones, 30-second recordings, and describes the test design, labels, sensor positions, units, and RAW format.
- The article’s hydrophone method specifies mono signed PCM32, little-endian, 8 kHz. The local three ZIPs do not contain the converter script, but the published article includes a Python reading recipe. The [python-soundfile API documentation](https://python-soundfile.readthedocs.io/en/latest/) documents raw-reading parameters such as sample rate, channels, subtype, and endian.

The official Mendeley page and paper are consistent about 30 seconds and the hydrophone rate, but the published 51.2 kS/s DAQ setting does not match the time grid in the delivered CSV files. The article documents the DAQ configuration; it does not say that CSV samples were decimated by two.

## Archive and file audit

| Local archive | Size | SHA-256 | Contents | Integrity |
|---|---:|---|---|---|
| `Accelerometer.zip` | 459,278,311 bytes | `8d6b3aa2daa8aa1378cb4cd52058b764b9abe335d3f1972921e050ba4e9f9ed4` | 80 CSVs | ZIP CRC passed |
| `Dynamic Pressure Sensor.zip` | 562,748,973 bytes | `763823c41373312513e225bb742b8e6d01f9e47bb4e9127d7f73256ee32525f6` | 80 CSVs | ZIP CRC passed |
| `Hydrophone.zip` | 63,994,754 bytes | `d070b62306e1146072bc6929c64203af95e2a1df21a52ce6d93fe1a75395a38d` | 122 RAW files: 120 labelled signals and 2 background-noise references | ZIP CRC passed |

CRC confirms consistency of the current archive members with their ZIP checksums; it does not prove that the files were complete before the publisher archived them. No publisher-provided per-file hashes or alternative original copies are present locally.

The prior complete scan parsed all **160 CSVs** as `Sample,Value`: numeric finite values, no missing cells, no duplicate rows or sample coordinates, and strictly increasing time coordinates. Accelerometer files contain **869,713–1,048,572** data rows and span **33.97–40.96 seconds**. Dynamic-pressure files contain **900,909–1,048,572** rows and span **35.19–40.96 seconds**.

## Sample-rate and duration findings

### CSV sample rate

There are two distinct values that must not be conflated:

1. **Published acquisition setting:** the associated paper reports NI-9234 acquisition at **51.2 kS/s/channel** for acceleration and dynamic pressure.
2. **Delivered CSV time axis:** the `Sample` column is a time coordinate in seconds starting at zero. For example, a file with 1,048,572 rows ends at `40.95980469`; `(1,048,572 - 1) / 40.95980469` is approximately **25,600 samples/s**. The time coordinate therefore represents a nominal **25.6 kHz** grid in the delivered CSVs.

The stored CSV grid is the defensible timebase if processing these exact exported values. Whether they are every other sample from the 51.2 kS/s DAQ, whether the time axis was regenerated, or whether the DAQ specification was not applied to these exports cannot be determined from the records and archive. Do not relabel the CSV vectors as 51.2 kHz or resample them without authoritative clarification. Spectral features in particular depend on this distinction.

### Recording duration

Every scanned CSV spans longer than the published **30 seconds**. At 25.6 kHz, 30 seconds corresponds to 768,000 samples; every CSV contains more rows than this. The `Sample` coordinate starts at zero, so a simple non-zero start-index convention does not explain the longer span. The sources do not say whether these are deliberate pre/post-capture samples, longer acquisitions, or an export/acquisition discrepancy.

The independent hydrophone check points in the same direction. All 122 RAW member lengths are divisible by four. If interpreted under the article’s mono signed-PCM32, 8 kHz specification, the member sizes imply durations of **34.9325–61.3075 seconds**, rather than 30 seconds. This is a conditional size-derived duration; signal decoding and sample-quality checks were not performed.

**Conclusion:** the published nominal rate and duration are verified as what the source claims. The delivered CSV time axis supports a 25.6 kHz stored rate. The cause of the 2× rate difference and the extra duration cannot be established from the available documentation. This discrepancy remains unresolved for defensible signal-frequency interpretation.

## Near-row-limit CSVs and completeness

Three CSV members contain exactly **1,048,572 data rows**, only three fewer than the maximum number of data rows that fit in a 1,048,576-row worksheet with one header row:

- `Accelerometer/Branched/Longitudinal Crack/BR_LC_Transient_A1.csv`
- `Dynamic Pressure Sensor/Looped/Orifice Leak/LO_OL_Transient_P2.csv`
- `Dynamic Pressure Sensor/Branched/Longitudinal Crack/BR_LC_0.47 LPS_P1.csv`

This is a specific truncation warning, not proof that spreadsheet software caused truncation. Their ZIP member lengths match the files being audited, and CRC checks pass, but neither check establishes whether an upstream export was cut short. The published 30-second description does not explain these counts: at 25.6 kHz these rows represent about 40.96 seconds; at 51.2 kHz they would represent about 20.48 seconds. The dataset has no local acquisition-length manifest or alternate full files to settle completeness. The other CSVs are also longer than 30 seconds, though not at the row ceiling.

## Hydrophone files: decoder and reliability

The earlier comparative audit incorrectly characterized hydrophone decoding as undocumented. The official Mendeley page says a converter script is included; the local archives do not contain that script. The associated paper itself supplies enough RAW parameters to configure a decoder: mono, 8 kHz, signed PCM32, little-endian, with hydrophone measurements reported in volts. A decoder can therefore be implemented without guessing the encoding. The soundfile documentation confirms that raw data require explicit format parameters.

However, **no hydrophone file was decoded here**, and its measured value range, clipping, channel alignment, and duration have not been checked. The conditional file-size durations above conflict with the paper’s 30-second length. Thus the encoding is documented, but successful decoding and recording completeness remain to be verified before use. Do not treat “converter script exists on the record” as proof the local copy was decoded or quality-checked.

## Labels, class balance, and experiment grouping

The archive filenames and paper describe five labels:

| Label | Meaning | Files per modality archive | Filename-derived condition groups |
|---|---|---:|---:|
| `CC` | Circumferential crack | 16 accelerometer; 16 pressure; 24 hydrophone | 8 accelerometer/pressure; 12 hydrophone |
| `GL` | Gasket leak | 16; 16; 24 | 8; 12 |
| `LC` | Longitudinal crack | 16; 16; 24 | 8; 12 |
| `NL` | No leak | 16; 16; 24 | 8; 12 |
| `OL` | Orifice leak | 16; 16; 24 | 8; 12 |

The resulting class counts are balanced by **signal file**, not by independent capture run. The filename encodes topology (`BR`/`LO`), leak type, flow condition, and sensor (`A1/A2`, `P1/P2`, `H1/H2`); hydrophone names additionally encode noise (`N`/`NN`).

The paper calls the 280 signals/measurements experiments. The files show multiple sensors and modalities for shared experimental conditions. Reconstructable condition counts are:

- **40** accelerometer configurations: 2 topologies × 5 classes × 4 relevant flow conditions, each with A1/A2 files.
- **40** dynamic-pressure configurations, likewise with P1/P2 files.
- **60** hydrophone configurations: 2 topologies × 5 classes × 6 flow/noise conditions, each with H1/H2 files.
- The first 40 hydrophone configurations correspond to multimodal conditions also represented in acceleration and pressure; 20 further conditions are hydrophone-only. Thus the archive represents **60 filename-reconstructable scenario-condition groups across 280 signal files**.

These are scenario-condition groups, not verified independently repeated runs. No explicit capture, run, or experiment identifier is present in the local filenames or metadata. The actual number of independent physical acquisitions and whether all sensor files in a condition were synchronously captured cannot be established from the local artifacts alone.

### Split recommendation

- Use one modality per first experiment; do not concatenate modalities or sensor positions.
- Keep both sensor positions and every window from a condition in one split. Never randomly split rows, windows, or A1/A2/P1/P2/H1/H2 files.
- A stricter operating-condition holdout would group by topology × flow/noise condition **across labels**, yielding only 8 groups for acceleration/pressure or 12 for hydrophone. This is a very small number of split units and cannot support precise confidence intervals or robust three-way holdouts.
- Report results as exploratory laboratory classification. A condition-group split reduces obvious sensor/window leakage but cannot guarantee run-independent evaluation when run IDs are absent.

## Suitability and decision

**GO in principle for a separate laboratory leak-classification research question; NO-GO to train on the current archive now.** The measured signals and explicit, balanced induced labels make the dataset more appropriate than the available coarse utility features or previously explored synthetic/SCADA experiments for a small sensor classification benchmark. But the rate/duration mismatch and unresolved file completeness could invalidate time/frequency features, and the 60 scenario groups are not proven independent runs. Those are material blockers, not reasons to discard the source outright.

### Minimum actions before training

1. Obtain authoritative publisher/acquisition clarification or original export metadata that explains the 51.2 kS/s DAQ setting versus the 25.6 kHz CSV axis, and the 30-second claim versus longer CSV and RAW lengths.
2. Establish whether the three near-row-limit CSVs are complete. If this cannot be confirmed, exclude them before defining the experiment and document the exclusion; do not silently truncate or repair them.
3. Decode a copy of the hydrophone data only after confirming the published format and verify expected sample counts, duration, finite values, and clipping. Do not rewrite the RAW archive.
4. Freeze a single-modality, condition-grouped evaluation plan. Keep all paired sensor positions/windows together and disclose that independent run IDs are unavailable.
5. Only then create derived, reproducible data artifacts in a separate staging/output area and begin a baseline experiment. Keep its results separate from BattLeDIM, utility, and synthetic metrics.

## Changes and checks

- Updated `MULTI_DATASET_LEAKAGE_RESEARCH_AUDIT.md` with the refined timebase, duration, completeness, decoder, grouping, and recommendation findings.
- Created this report.
- No archives or CSV/RAW members were modified or extracted. No training, application/database changes, dependency installation, or V4/V5/V6 changes were made.

