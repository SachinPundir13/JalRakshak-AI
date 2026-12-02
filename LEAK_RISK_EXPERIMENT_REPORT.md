# Leak-Risk Experiment Report (water distribution network)

**Date:** 2026-11-29 · **Status:** trained and evaluated; **UNAPPROVED research candidate, not connected to the application, not production-ready.**

## Why this track exists
The sewer-CCTV detector (`det-sewer-001`) is the wrong domain for a drinking-water platform. This track uses data from an actual **water distribution network**, so its results are on-topic for JalRakshak's monitoring theme, with a clear open licence.

## Data
- **Source:** KIOS-Research/Leakage-Repairs-Dataset (GitHub), real Cyprus water distribution network. **CC BY 4.0: attribution required** (cite the repository and its authors; see the repository for the preferred citation). Data files were not modified.
- **Content:** 5-minute DMA inlet flow for 6 district-metered areas (2022-01-01 to 2025-02-25, with gaps) and 2,577 verified leakage repair reports (Low 719, Medium 927, High 199).
- **Data quality, handled explicitly:** raw flow contains sensor glitches (values up to about plus/minus 10^8, long zero dropouts). These were masked (not imputed) using a per-area plausibility cap; days with too few valid samples have no features.

## Task and design
- **Prediction:** for an (area, day d), will a **Medium/High-severity leak repair report** occur in that area on days d+1 to d+2? (A "any report within 7 days" target was rejected: it is true on 82 to 98% of days for most areas, so it would reward trivial answers.)
- **Features** use only data available at the end of day d: night-flow level and its deviation from the area's own previous 28 days, 3-day and 7-day trends, day-level flow stability, seasonality, and (for some models) recent repair-report counts and the area ID.
- **Chronological split with purge gaps** (labels never cross a boundary): train 2022-01-29 to 2023-12-29 (4,017 area-days, 23.8% positive); validation 2024-01-01 to 2024-06-28 (991, 20.6%); test 2024-07-01 to 2025-02-18 (1,098, 30.0%). The test period has noticeably **more** leaks than training: a real distribution shift.
- Gradient boosting (scikit-learn `HistGradientBoostingClassifier`), tiny hyperparameter grid and iteration count chosen on validation only; alert threshold fixed on validation; test evaluated once per run.
- Every model is scored on exactly the same rows. Confidence intervals use a weekly block bootstrap.

## Results (test split)

| Model | Test AUC (pooled) | 95% CI | Within-area AUC (mean of 6) | Test AP | Alert precision / recall (top ~20% rule) |
|---|---:|---|---:|---:|---|
| M0 Global prevalence (no information) | 0.500 | - | 0.500 | 0.300 | - |
| M1 Area prior only (which district) | 0.713 | 0.675 to 0.750 | 0.500 | 0.444 | 0.44 / 0.45 (alerts on 30% of area-days) |
| M2 Area + recent repair-report history | 0.734 | 0.703 to 0.762 | 0.585 | 0.482 | 0.50 / 0.42 (alerts on 25% of area-days) |
| M3 Flow features only (no area, no history) | 0.701 | 0.665 to 0.731 | 0.583 | 0.488 | 0.46 / 0.50 (alerts on 33% of area-days) |
| M4 Flow + history + area | 0.743 | 0.714 to 0.771 | 0.610 | 0.530 | 0.50 / 0.48 (alerts on 29% of area-days) |

**Paired difference, M4 minus M2** (flow added on top of history and area): AUC -0.012 to +0.029 (95% CI, includes zero); average precision +0.016 to +0.081 (excludes zero).

### How to read this honestly
1. **Most of the pooled score comes from knowing which district it is.** The area prior alone reaches AUC 0.713 because leak-report rates differ greatly between areas (for example Area 3 is far busier than Area 5). The pooled AUC of the flow-only model is partly the model recognising area-specific flow characteristics.
2. **The fair test of timing skill is within-area AUC.** Flow only: 0.583. Report history: 0.585. Both together: 0.610. Chance is 0.500. So flow carries **real but weak** timing information, about as much as recent report history, with a small gain when combined (AUC gain not statistically distinguishable from zero; average-precision gain small but positive).
3. **It is inconsistent across areas.** Within-area AUC for the combined model ranges from about 0.49 (Area 5, which has very few events) to about 0.69 (Area 1).
4. **At a practical alert rule** (alert on roughly the top 20% of validation scores) the combined model alerts on 29% of test area-days with precision 0.50 against a 30% base rate, and catches about 48% of events. It would triage, not decide.

## Disclosure of an in-run correction
A unit test found that the last validation day looked two days ahead into the first test day. This was fixed (validation now ends 2024-06-28) and the experiment re-run. Test rows were unchanged. Headline changes were negligible: M3 test AUC 0.700 to 0.701 and AP 0.479 to 0.488; M1, M2 and M4 unchanged. The corrected run is the one reported. Raw results: `docs/leak_risk_001_results.json`.

## Limitations
- One network, six areas, one country (Cyprus). Nothing here transfers automatically to Delhi's network, its metering or its leak-report practices.
- Labels are leak **repair reports** (found and logged), not leak onset times. Unreported or undetected leaks are invisible, and report timing depends on crews and customers.
- The distribution shifts between train, validation and test; no probability calibration was done.
- JalRakshak has no live DMA flow feed. Using this in the app would require real metering data from a water authority, a proper integration path, and human-in-the-loop review.

## Reproduce on Windows (from the repository root)
```powershell
git clone --depth 1 https://github.com/KIOS-Research/Leakage-Repairs-Dataset.git dataset\public\kios_leakage_repairs
cd backend
.\.venv-detection\Scripts\python.exe -m pip install -r requirements-leakage.txt
.\.venv-detection\Scripts\python.exe -m ai.leakage.experiment
```
(No git? Download the repository ZIP from GitHub and extract it to `dataset\public\kios_leakage_repairs`.) The script refuses to overwrite an existing run; pass a new `--out` to repeat. Results can differ slightly with other library versions.

## Registry
`leak-risk-001` is recorded as `UNAPPROVED_RESEARCH_CANDIDATE` with `approved_for_runtime: false`, artifact and input-file SHA-256 hashes.

## Addendum: Random Forest and XGBoost on the same split (secondary comparison)
Added after the first test result was known, so it is reported as secondary and **all rows are shown**. Same rows and chronological split; family, hyperparameters and alert threshold chosen on validation only; each result is the mean of 5 seeds. Raw numbers: `docs/kios_model_comparison_001.json`. Test base rate 30%.

| Family | Features | Pooled AUC | Within-area AUC | Test AP | Alert precision / recall |
|---|---|---:|---:|---:|---|
| hgb | history + area | 0.725 | 0.575 | 0.480 | 0.49 / 0.45 |
| hgb | flow only | 0.702 | 0.568 | 0.463 | 0.47 / 0.53 |
| hgb | flow + history + area | 0.739 | 0.611 | 0.524 | 0.50 / 0.50 |
| rf | history + area | 0.726 | 0.553 | 0.491 | 0.47 / 0.47 |
| rf | flow only | 0.696 | 0.584 | 0.464 | 0.47 / 0.53 |
| rf | flow + history + area | 0.745 | 0.589 | 0.511 | 0.49 / 0.49 |
| xgb | history + area | 0.734 | 0.592 | 0.489 | 0.51 / 0.45 |
| xgb | flow only | 0.703 | 0.581 | 0.460 | 0.46 / 0.53 |
| xgb | flow + history + area | 0.745 | 0.627 | 0.526 | 0.49 / 0.50 |

Area-prior-only reference: pooled AUC 0.713, within-area 0.500.

Reading: the three model families are within noise of each other (XGBoost nominally best: pooled AUC 0.745, within-area 0.627). In every family, adding flow features to history + area raises within-area AUC by about 0.03 to 0.04, consistent with the first run. The model family barely matters; the signal is weak and the data limited. Reproduce: `python -m ai.leakage.kios_model_comparison --data dataset\public\kios_leakage_repairs`.
