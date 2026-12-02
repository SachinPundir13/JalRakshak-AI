# Stockholm Leakage Experiment Report

## Outcome

**Status: BLOCKED before model fitting.** No classifier was trained, no test set was selected, and no accuracy or other performance metric is reported. This follows the instruction to stop when the chronological order cannot be verified. The requested 90% test accuracy is therefore **not assessed**.

## Dataset and label verification

Read-only inspection of `dataset/private_staging/stockholm_water_utility/SVOA.mat` confirmed:

- File size: 29,822,041 bytes.
- SHA-256: `8241510c0bd16f251aa2f5f882bda9ee2c921a1074234a660dc39be49581b435`.
- MATLAB top-level variable: `SVOA`; its fields include `client_pressure`, `client_flow`, `label`, and `feature`.
- Four pressure arrays in A, H, K, S order, each 1,440 minute readings by 448 stored days.
- Four label vectors of length 448; all four are identical. Combined labels: 394 normal and 54 leakage days.
- Pressure was the only modality considered. Flow was excluded because its units are undocumented.

The associated paper reports 358 retained observations in 2018 (324 normal, 34 leakage) and 90 in January-March 2019 (70 normal, 20 leakage), after excluding seven days with excessive missing values. The MAT labels in rows 1-358 and 359-448 match those two annual class totals exactly. This supports a possible boundary at that point, but it does not prove that every stored column is in chronological order.

The proposed 365/83 split is inconsistent with the paper's data counts. Rows 1-365 have 331 normal and 34 leakage labels; rows 366-448 have 63 normal and 20 leakage labels. The documented retained-year counts are 358 and 90, not 365 and 83.

## Chronology blocker

The MATLAB structure contains no date, timestamp, maintenance-event ID, or day-index-to-calendar-date mapping. The paper identifies the overall acquisition period (January 2018 through March 2019), annual class totals, and seven removed 2018 days, but does not provide a row-level timestamp mapping or explicitly establish that MAT columns preserve chronological order. Annual count agreement is not enough to verify ordering. Consequently, rows 359-448 cannot yet be treated as an independently verified untouched 2019 test set, and fitting models against that assumed split would violate the requested protocol.

The published paper reports up to 93.98% classification rate for LGRLVQ and up to 91.73% for GRLVQ on the original setup. Its repeated random 80/20 evaluation is not comparable to an untouched chronological test. The 93.98% result is not a target or evidence that this experiment would reach 90%.

## Pressure data quality observations

- All pressure arrays had zero non-finite values.
- Each station had two zero-valued pressure samples. One shared zero occurs at 1-based sample 985, stored day 17 across all four stations; the other zero is isolated per station. The source does not define zero as missing, so no replacement was made.
- Pressure station H has two constant daily profiles at stored days 335 and 336, both at 68.75209808. The audit identifies them as an exact duplicate profile; they were not altered.
- The known 83 constant-day profiles in Flow_H were not used in this pressure-only preflight.

These are observations, not diagnosed sensor faults. No imputation, filtering, or normalization was fitted.

## Experiment protocol status

Logistic Regression, Random Forest, Gradient Boosting, HistGradientBoosting, and the published GRLVQ method were **not run**. No preprocessing, feature selection, hyperparameter search, threshold selection, or model fitting occurred. No rows were randomly mixed. No V4, V5, or V6 artifact was touched. The experiment has no model metrics or confusion matrix; those are intentionally absent rather than represented as zero.

Machine-readable preflight evidence is saved at `backend/ai/leakage/experiments/stockholm-pressure-preflight-20261130/preflight_results.json`.

## Decision and next action

**NO-GO for training under the requested chronological protocol until chronology is established.** Obtain an authoritative per-column date/order mapping or written source confirmation that the MAT columns are in chronological day order, including the seven omitted 2018 dates. Then freeze a 358-row 2018 development segment and a 90-row 2019 final test segment before model selection. Fit all preprocessing on 2018 only and evaluate once on the untouched 2019 segment. If this provenance cannot be obtained, do not describe any row split as chronological or any performance as forward-in-time generalization.

No dataset bytes, labels, prior V4-V6 artifacts, application code, database, or dependencies were modified. No model training was performed.

## Sources

- Dataset and license: [Zenodo record 18500418](https://zenodo.org/records/18500418).
- Dataset protocol and annual counts: Sousa et al., [Leakage detection in water distribution networks using machine-learning strategies](https://doi.org/10.2166/ws.2023.054), *Water Supply* 23(3), 1115-1126 (2023).
