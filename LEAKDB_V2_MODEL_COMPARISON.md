# LeakDB V2 Model Comparison

This report contains validation-only candidate comparisons and the single final evaluation of the frozen candidate on a newly acquired scenario cohort. The original V1 test set was not loaded for V2 selection. Full methods, limitations, and the final decision are in [`LEAKDB_V2_IMPROVEMENT_REPORT.md`](LEAKDB_V2_IMPROVEMENT_REPORT.md).

## Validation candidates

All thresholds below were selected on V1 validation scenarios only. Each candidate is evaluated by network. Row-level FPR is capped at 5% per candidate’s applicable validation scope. `Mean` fields below are simple arithmetic averages of Net1 and Hanoi metrics, not row-count-weighted aggregates.

| Candidate | Net1 F2 | Hanoi F2 | Mean F2 | Net1 incipient recall | Hanoi incipient recall | Mean precision | Mean ROC-AUC | Mean PR-AUC |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Network-specific Logistic Regression | 0.4129 | 0.5823 | 0.4976 | 0.3082 | 0.1754 | 0.8566 | 0.8249 | 0.5707 |
| Network-specific Random Forest | 0.4403 | 0.6545 | 0.5474 | 0.3364 | 0.2789 | 0.8446 | 0.7984 | 0.6117 |
| Network-specific XGBoost | 0.4694 | 0.6425 | 0.5559 | 0.3720 | 0.2222 | 0.7330 | 0.8061 | 0.6147 |
| Network-specific HistGradientBoosting | 0.4595 | 0.6556 | 0.5576 | 0.3633 | 0.2657 | 0.7008 | 0.8177 | 0.6293 |
| Pooled Logistic Regression **(selected)** | 0.4800 | 0.6815 | **0.5807** | 0.3454 | 0.3241 | 0.8170 | **0.8464** | **0.6656** |
| Pooled Random Forest | 0.4653 | 0.6466 | 0.5560 | 0.3587 | 0.3047 | 0.6493 | 0.8026 | 0.6159 |
| Pooled XGBoost | 0.4804 | 0.6631 | 0.5718 | 0.3370 | 0.2711 | 0.8977 | 0.8024 | 0.6240 |
| Pooled HistGradientBoosting | 0.4794 | 0.6642 | 0.5718 | 0.3373 | 0.2647 | **0.9049** | 0.8190 | 0.6344 |

The selected pooled Logistic Regression won the declared validation rule (mean per-network F2, with incipient-recall and precision tie-breaks). This was not an accuracy-only choice. Its validation incipient recall remained modest: 34.54% in Net1 and 32.41% in Hanoi.

## Selected model: validation and final test

| Metric | Validation Net1 | Validation Hanoi | New test Net1 | New test Hanoi | New test combined* |
|---|---:|---:|---:|---:|---:|
| Accuracy | 91.57% | 97.65% | 97.83% | 91.42% | 94.63% |
| Balanced accuracy | 71.04% | 82.26% | 94.82% | 85.37% | 86.84% |
| Precision | 80.14% | 83.26% | 68.28% | 91.09% | 86.09% |
| Recall | 43.62% | 65.19% | 91.53% | 73.15% | 75.80% |
| F1 | 56.49% | 73.13% | 78.21% | 81.14% | 80.62% |
| ROC-AUC | 0.7414 | 0.9514 | 0.9825 | 0.8693 | 0.8648** |
| PR-AUC (average precision) | 0.5585 | 0.7728 | 0.9295 | 0.8451 | 0.8214** |
| Row false-positive rate | 1.55% | 0.68% | 1.89% | 2.42% | 2.12% |
| Threshold | 0.449445 | 0.449445 | 0.449445 | 0.449445 | 0.449445 |

\*The final combined row metrics aggregate all 350,400 test timesteps. The scenario cohort is balanced 10 leak / 10 normal groups; its timestep prevalence is 14.74%.  
\**Combined score AUC is computed over all test rows for the selected single pooled model; per-network AUCs are also shown.

Final-test confusion matrix (TN, FP, FN, TP): **292,406; 6,328; 12,505; 39,161**.

## Same-cohort comparison against frozen baselines

V1 is the already-fitted network-specific Logistic Regression at its historical V1 validation thresholds. The rule’s per-network thresholds were selected on V1 validation. Neither was adjusted using the new test labels.

| Model | Accuracy | Balanced accuracy | Precision | Recall | F1 | Row FPR | Leak scenarios with ≥1 detected positive timestep | Normal scenarios with ≥1 alarm |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| V2 selected pooled Logistic Regression | 94.63% | 86.84% | 86.09% | 75.80% | 80.62% | 2.12% | 10/10 | 10/10 |
| Frozen V1 Logistic Regression | 88.23% | 60.65% | 94.11% | 21.54% | 35.05% | 0.23% | 9/10 | 4/10 |
| Always-normal reference | 85.26% | 50.00% | 0% | 0% | 0% | 0% | 0/10 | 0/10 |
| Pressure/flow anomaly rule | 82.24% | 50.73% | 18.56% | 6.04% | 9.11% | 4.58% | 10/10 | 10/10 |

The V2 row-level recall and F1 are substantially higher than V1 on this new cohort, but its row false-positive rate is higher and its scenario-level normal alarm burden is worse. Under the coarse “at least one alarm in a scenario” measure, V2 scenario precision is 10/(10+10) = 50%; V1 is 9/(9+4) = 69.2%. Each scenario spans 17,520 half-hour rows, so this coarse measure is sensitive to scenario duration, but the 10/10 normal-scenario result is still a clear warning that a row FPR cap does not define a usable alert policy.

## Leak type and size on the new test

Rows belonging to a leak scenario are grouped by its metadata category for analysis only; metadata is never a predictor. Values are row-level recall.

| Category | Net1 recall | Hanoi recall |
|---|---:|---:|
| Abrupt | 100.00% | 99.97% |
| Incipient | 88.49% | 49.54% |
| Small diameter | 99.68% | 67.56% |
| Medium diameter | 62.33% | 37.36% |
| Large diameter | 99.91% | 95.06% |

Only one to a few independent scenarios contribute to each network/category cell. These are descriptive and have wide unquantified uncertainty, not robust class-generalization estimates. In particular, high row recall for the small Net1 group coexists with 67.11% precision on that slice and 5.37% slice FPR.

## Scenario-level detections and alarms

| Model | Network | Leak groups detected | Leak groups | Normal groups with any alarm | Normal groups |
|---|---|---:|---:|---:|---:|
| V2 | Net1 | 5 | 5 | 5 | 5 |
| V2 | Hanoi | 5 | 5 | 5 | 5 |
| V1 | Net1 | 5 | 5 | 3 | 5 |
| V1 | Hanoi | 4 | 5 | 1 | 5 |
| Pressure/flow rule | Net1 | 5 | 5 | 5 | 5 |
| Pressure/flow rule | Hanoi | 5 | 5 | 5 | 5 |

V2’s mean detection delay among the scenarios with detected labelled-positive rows was 0 minutes in Net1 and 36 minutes in Hanoi. This is based on the supplied LeakDB label onset, not a new physical onset estimate; event indexing limitations in the dataset remain as documented in the validation report.

## Aspirational target check

| Target | V2 test | Result |
|---|---:|---|
| Accuracy ≥90% | 94.63% | Met |
| Balanced accuracy ≥85% | 86.84% | Met |
| Precision ≥85% | 86.09% | Met |
| Recall ≥85% | 75.80% | Missed |
| F1 ≥85% | 80.62% | Missed |
| ROC-AUC ≥0.90 | 0.8648 | Missed |

These threshold metrics are based on one fixed validation-selected threshold, not post-hoc test optimization. The V2 candidate is a partial research improvement, not a successful leak alarm system: normal scenarios all receive at least one alarm, Hanoi incipient/medium recall is weak, and there are only 20 held-out groups. No confidence intervals are provided because scenario-level prediction vectors were not retained for a valid group bootstrap.

## Reproduction records

Experiment command, runtime, versions, seeds, model hyperparameters, thresholds, feature list, manifest hashes, and all 12 model artifact checksums are recorded in:

- `backend/ai/leakage/experiments/leakdb_v2/run.log`
- `backend/ai/leakage/experiments/leakdb_v2/run_config.json`
- `backend/ai/leakage/experiments/leakdb_v2/feature_config.json`
- `backend/ai/leakage/experiments/leakdb_v2/selected_candidate.json`
- `LEAKDB_V2_RESULTS.json`

Do not rerun the completed V2 script against its same locked final cohort as an independent confirmation. Keep application behavior and the prediction-free workflow unchanged.
