# BattLeDIM Experiment Report (simulated benchmark network): a documented negative result

**Date:** 2026-11-29 · **Status:** trained and evaluated once; **no detection skill beyond chance. Not connected to the application, not production-ready.**

## Why BattLeDIM, and what it is
BattLeDIM (Battle of the Leakage Detection and Isolation Methods) is a benchmark on a **simulated** water network ("L-Town", generated with a hydraulic simulator; leaks are injected). It has exact leak labels, which real utilities rarely have. Cite the benchmark and the Zenodo dataset (record 4017659); confirm the licence on the record. Results here say nothing about any real network, including Delhi's.

## Task and design
- **Task:** each day, flag "a new leak started within the last 3 days" from SCADA pressure (33 sensors), DMA inflows, pump flow, tank level and AMR demand.
- **Data:** 2018 for training (351 usable days, 14 leak onsets, 39 positive days); 2019 as the single-use test (365 days, 19 new onsets, 57 positive days = 15.6%; 4 leaks carried over from 2018 are not onsets).
- **Features:** residuals against the same time of week over the previous 4 weeks (past data only), aggregated to night windows, with 3-day and level-shift features.
- **Models:** Random Forest and XGBoost, each with a compact and a full per-sensor feature set; hyperparameters chosen by blocked, purged cross-validation on 2018. Four untrained baselines: two level detectors and two level-shift detectors.
- **Scoring:** daily AUC and average precision with weekly block-bootstrap intervals, plus event-level results. Alarm thresholds were fixed on 2018 and never tuned on 2019.

## Results (2019 test)

| Method | Test AUC | 95% CI | Test AP (base rate 0.156) | Leaks caught | Abrupt | Incipient | Alarm days | Caught by luck alone |
|---|---:|---|---:|---:|---|---|---:|---:|
| rf_agg | 0.505 | 0.388 to 0.609 | 0.181 | 6/19 | 4/9 | 2/10 | 53 (14.5%) | 7.1 |
| rf_full | 0.513 | 0.389 to 0.621 | 0.177 | 6/19 | 3/9 | 3/10 | 53 (14.5%) | 7.1 |
| xgb_agg (selected by CV) | 0.502 | 0.398 to 0.607 | 0.171 | 5/19 | 5/9 | 0/10 | 45 (12.3%) | 6.2 |
| xgb_full | 0.514 | 0.392 to 0.614 | 0.165 | 2/19 | 2/9 | 0/10 | 27 (7.4%) | 3.9 |
| baseline_pressure_drop_3d | 0.442 | 0.342 to 0.538 | 0.154 | 10/19 | 7/9 | 3/10 | 145 (39.7%) | 14.8 |
| baseline_inflow_rise_3d | 0.449 | 0.344 to 0.553 | 0.152 | 10/19 | 7/9 | 3/10 | 126 (34.5%) | 13.7 |
| baseline_pressure_shift | 0.519 | 0.432 to 0.619 | 0.168 | 6/19 | 3/9 | 3/10 | 44 (12.1%) | 6.1 |
| baseline_inflow_shift | 0.501 | 0.407 to 0.590 | 0.203 | 4/19 | 3/9 | 1/10 | 42 (11.5%) | 5.8 |

Every method's AUC interval includes 0.5, average precision is close to the base rate, and every method catches about as many leaks as its alarm rate would catch by luck (the naive level detectors fall below it). **There is no evidence of skill, and ML did not beat untrained rules.**

## Diagnosis (2018 only; the 2019 test year was not used)
- **The pipeline sees real events.** The two clearest abrupt leaks (p673, p538) shift night pressure by about 4.5 times normal day-to-day noise.
- **Most leaks are below the noise at daily resolution.** Only 3 of 6 abrupt and 1 (pressure) or 2 (inflow) of 8 incipient leaks reach twice the noise in either window. Several leaks have peak outflows of about 5 to 7 m3/h against a night-inflow noise of about 8 m3/h (median DMA inflow 215 m3/h).
- **Repairs confound the labels.** In 2018 many leaks were repaired within weeks, and a repair looks like a reversal. For example p866 starts as p628 and p538 are being fixed and shows an 8-times shift in the opposite direction.
- **The models learned something in 2018 only.** Cross-validated AUC 0.69 to 0.72 and AP 0.20 to 0.25 (2018 base rate about 11%) fall to AUC 0.50 in 2019, which starts with 4 leaks already running, up to 16 active at once, and 16 of 23 never fixed. This points to a change of regime between years, not to leakage of the test set.

## What this does and does not mean
- It does **not** show that ML cannot detect leaks. It shows that daily night-aggregate SCADA features with 14 training events, on this simulated network, give no detectable skill in the following year.
- With 14 training and 19 test events, intervals are wide even for a working method.
- Better-posed attempts (hydraulic-model residuals, simulated training leaks, higher time resolution) would be new, exploratory experiments, because the 2019 test is spent.

## Decision
BattLeDIM is kept as a documented, honestly reported benchmark result and is **not** used to claim leak-detection capability. The real-data KIOS Cyprus track remains the project's water-supply AI result (see `LEAK_RISK_EXPERIMENT_REPORT.md`). Registry: `battledim-leak-001`, `UNAPPROVED_RESEARCH_CANDIDATE`, `approved_for_runtime: false`.

Reproduce: `python -m ai.leakage.battledim_experiment --data <folder> --run-name <new name>`, then `python -m ai.leakage.battledim_diagnostics --data <folder> --results <results json>`.
