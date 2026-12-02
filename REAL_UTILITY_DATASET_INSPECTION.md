# Real Utility Dataset Inspection

**Inspection date:** 2026-11-30  
**Source:** [Zenodo record 15096167](https://zenodo.org/records/15096167)  
**Recommendation: NO-GO for supervised leak-detection training at this time.**

The source files are now present in `dataset/private_staging/urban_water_utility_2026/`. They were read and hashed in place; no source bytes were changed. This inspection replaces the earlier report state that the directory was absent.

## 1. File integrity and inventory

| File | Bytes | SHA-256 | Published Zenodo MD5 | MD5 check |
|---|---:|---|---|---|
| `input_model_potenc_predXfault7_A.csv` | 818,525 | `5ed3fea7735eb51bdc191c4fc50d60c6e14507e88f43ead799e3016264d6e0f9` | `ae08cf142a6128f9ddc205a2ccbf80a9` | Match |
| `README.txt` | 1,441 | `b70c95af86623e8f06aca43087cfc5e24206bcf8cd0d3020677fb5a6fa1f17b3` | `850d7486a5ad81d87021b6e162e17a19` | Match |

The published sizes and MD5 values are listed by the [official Zenodo record](https://zenodo.org/records/15096167). Both local files match the publisher MD5 values. The CSV is readable as a 20-column table with 8,737 records. The README parses as text. No additional CSV was present in this directory.

## 2. Columns and measurement types

The CSV contains one string timestamp column, one integer binary target, and 18 floating-point predictors. Per the [official README](https://zenodo.org/records/15096167/files/README.txt?download=1), these numeric values are anomaly scores on a 0?100 scale, not confirmed raw sensor measurements.

| Column | Observed type | Nulls | Source-documented interpretation |
|---|---|---:|---|
| `timestamp` | text parsed as datetime | 0 | `DD-MM-YYYY HH:00` |
| `fault_d7` | integer, values 0/1 | 0 | Binary label for leak-event proximity within ?7 days |
| `4700008966_kW` | float | 0 | Pumping-energy anomaly score |
| `4700008966_power_hour` | float | 0 | Pumping-energy anomaly score |
| `4408411600_kW` | float | 2,159 | Pumping-energy anomaly score |
| `4408411600_power_hour` | float | 2,159 | Pumping-energy anomaly score |
| `4608927500_kvar_hour` | float | 0 | Energy-related anomaly-score field; exact interpretation not separately defined in README |
| `238045_ws_temp` | float | 0 | Water-source sensor anomaly score (temperature family) |
| `279805_ws_vigor` | float | 13 | Water-source sensor anomaly score (vigor family) |
| `279804_ws_level` | float | 13 | Water-source sensor anomaly score (level family) |
| `279625_ws_temp` | float | 481 | Water-source sensor anomaly score (temperature family) |
| `279623_ws_vigor` | float | 481 | Water-source sensor anomaly score (vigor family) |
| `319235_ws_temp` | float | 37 | Water-source sensor anomaly score (temperature family) |
| `279831_ws_temp` | float | 43 | Water-source sensor anomaly score (temperature family) |
| `326417_ws_temp` | float | 4,267 | Water-source sensor anomaly score (temperature family) |
| `326416_ws_vigor` | float | 4,267 | Water-source sensor anomaly score (vigor family) |
| `temp_site1_anomaly_score` | float | 1 | Environmental temperature anomaly score |
| `sfc_temp_site1_anomaly_score` | float | 1 | Environmental surface-temperature anomaly score |
| `gw_lvl_site2_anomaly_score` | float | 1,441 | Groundwater-level anomaly score |
| `gw_temp_site2_anomaly_score` | float | 1,441 | Groundwater-temperature anomaly score |

There are **14,645 missing predictor cells** in total. The README attributes NULLs to sensor downtime or unavailable data. No numeric predictor columns were exactly identical. The raw values for numeric predictors fall between 0 and 100, consistent with the README's score description.

### Raw pressure and flow availability

**No raw pressure or flow measurements are present in this CSV.** The published table contains score features with source/sensor identifiers and measurement-family labels. The README says some scores come from pressure, temperature, and vigor sensor inputs, but their raw physical readings and units are not included. This dataset therefore cannot support engineering feature work on raw pressure/flow residuals, hydraulics, or flow imbalance.

## 3. Timestamps, missingness, and duplicates

- Rows: **8,737**.
- Timestamp parse failures: **0**.
- Coverage: **2021-12-31 23:00 through 2022-12-30 23:00**, with timestamps lacking timezone information.
- Sorted adjacent interval counts: **8,736 at exactly one hour**. No missing or repeated hourly timestamp was found within the listed coverage.
- Exact duplicate rows: **0**.
- Duplicate timestamps: **0**.

The series is contiguous at hourly resolution over its recorded start/end range. The meaning/timezone of the naive timestamps is not specified in the local README.

## 4. Label distribution and event/normal-period counts

Observed label counts:

| Label | Rows | Share |
|---|---:|---:|
| `fault_d7 = 1` | 6,432 | 73.62% |
| `fault_d7 = 0` | 2,305 | 26.38% |

A majority-class classifier would therefore achieve **73.62% accuracy** without detecting any positive rows. Accuracy alone would be misleading.

Sorting by timestamp yields **34 contiguous positive-label runs** (lengths 24?672 hours) and **35 contiguous zero-label runs** (lengths 24?408 hours). These are observed label runs, **not counts of confirmed leak events or independent normal periods**. There is no event ID, event timestamp, repair timestamp, or event table in the CSV/README from which to count actual independent leak events. Events whose ?7-day windows overlap could merge into one positive run; the README does not provide the event series needed to disambiguate this.

The label-run pattern includes many 24-hour positive runs separated by short zero runs. This does not by itself prove that the labels are incorrect, but it cannot be reconciled to a specific event-window construction without the source event records and label-generation procedure. The stated ?7-day target would ordinarily associate a single isolated event with a much wider interval than a single day. The exact label implementation is therefore an unresolved data-quality issue.

**Confirmed independent leak-event count: unknown.**  
**Independent normal-period count: unknown.**  
**Observed zero-label segments: 35**, not verified leak-free periods.

## 5. Anomaly-score leakage assessment

The README states that anomaly scores were generated with Elastic ML and Isolation Forest. The local files do not include model artifacts, score-generation code, fit-window boundaries, event IDs, or a declaration that score generation was causal. The record does not establish whether the algorithms were fit on the full year, on causal rolling windows, or using any information overlapping the `fault_d7` labels.

A basic contemporaneous association check found the largest absolute Pearson correlation with `fault_d7` to be about 0.322 (`gw_lvl_site2_anomaly_score`); other fields had smaller associations. This neither proves nor rules out leakage. Correlation is not evidence of safe temporal construction.

**Conclusion:** direct label use in score generation is not demonstrated, but temporal/target leakage risk is unresolved. For a defensible supervised model, exclude all precomputed anomaly scores until the authors confirm causal score construction and no label/event information entered their fit. Chronological train/test splitting cannot correct a feature that was itself generated using future/full-series information.

## 6. Chronological and event-independent evaluation feasibility

A chronological **row/time-block** evaluation is technically possible because timestamps are continuous. A genuinely **event-independent** evaluation is not currently verifiable because event IDs/timestamps are absent and the 34 positive runs cannot be treated as 34 events. Label windows might overlap or be separated by intervals that do not correspond to event boundaries.

If source event metadata is obtained, use the following design:

1. Reconstruct exact event windows and combine overlapping/nearby events into event groups.
2. Assign whole groups to ordered train, validation, and locked-test time periods.
3. Purge at least seven days on both sides of split boundaries (to prevent ?7-day target windows crossing partitions), plus the maximum feature lookback.
4. Keep all data related to one event in one partition; do not use random row splits.
5. Fit imputation, scaling, feature selection, balancing, model/threshold selection on train/validation only.
6. Evaluate once on the latest untouched period. Report event counts, label prevalence, balanced accuracy, PR-AUC, recall, false alarms per normal-time period, and event-level recall; do not report accuracy alone.

Without event metadata, only a time-blocked **proximity-label** experiment could be described, and it must not claim an event-independent leak-detection evaluation.

## 7. Training recommendation

# **NO-GO for supervised leak-detection training**

Reasons:

- The 73.62% positive prevalence makes accuracy an especially weak headline measure.
- `fault_d7` is a broad, symmetric proximity label rather than precise leak state/onset ground truth.
- Independent event count and independent normal-period count cannot be established from the delivered files.
- Numerous short positive/negative runs need reconciliation with the stated ?7-day rule.
- All available predictors are derived anomaly scores; no raw pressure/flow data are present.
- The causal and label-independent construction of anomaly scores is undocumented, creating unresolved leakage risk.
- There is only one anonymized network and approximately one year of hourly data; any result would have limited external validity even if a safe split were possible.

This dataset may support a narrowly labelled exploratory **fault-proximity classification** only after the label-generation/event metadata and anomaly-score provenance are clarified. It does not currently support a scientifically defensible supervised leak-onset detector or an event-independent final test. No 90% result is claimed or tested.

## Changes

Updated this report using the two files in the requested staging directory. The CSV and README were read and hashed in place; original files remain unchanged. No model was trained, and no application code, database, dependencies, or existing V4?V6 experiment artifacts were modified.
