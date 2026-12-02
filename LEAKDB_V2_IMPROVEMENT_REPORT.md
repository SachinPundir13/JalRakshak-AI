# LeakDB V2 Improvement Report

**Run date:** 2026-12-01  
**Decision:** **V2 PARTIALLY IMPROVED — further research required.**  
**Status:** Experimental, not approved, not registered, and not connected to the JalRakshak application.

## Executive summary

V2 improves row-level leakage detection compared with the frozen V1 Logistic Regression when both are scored on the same newly acquired 20-scenario LeakDB cohort. The validation-selected pooled Logistic Regression reached **94.63% accuracy, 86.84% balanced accuracy, 86.09% precision, 75.80% recall, 80.62% F1, ROC-AUC 0.865, PR-AUC 0.821, and a 2.12% row false-positive rate**.

That result is not sufficient to call the detector operationally reliable. It missed the aspirational 85% recall, F1, and 0.90 ROC-AUC targets. More seriously, at the selected threshold **all 10 of 10 normal test scenarios contained at least one false alert**. V2 flagged all 10 leak scenarios too, so its scenario-level event recall was 10/10, but this “any alert during a full scenario” measure has low value when every normal scenario also alarms. On that binary scenario alarm definition, V2 event-scenario precision is 10/(10+10) = **50%**. V1 on the same new cohort detected 9/10 leak scenarios and alarmed in 4/10 normal scenarios, giving 9/(9+4) = **69.2%** scenario-level precision. Thus V2 improves row-level recall/F1 but worsens the normal-scenario alarm burden.

The result supports a research improvement, not an application deployment or field-performance claim. LeakDB is simulated, has only two network configurations here, and the independent holdout contains 20 scenario groups.

## V1 audit and experimental integrity

- V1’s prior reported test set had already been examined. V2 did not load V1 test bundles or use V1 test metrics for model, feature, or threshold selection.
- V2 development used only the frozen V1 **56 training** and **22 validation** groups. `Net1:126` and `Net1:911` remained excluded.
- The new 20-scenario cohort was acquired from the official LeakDB individual-scenario route and held out through model and threshold selection. The selected candidate and threshold were frozen at `2026-12-01T05:29:10.530432Z`; the runner then opened the new cohort once for final scoring.
- There was no overlap with V1 scenario IDs or exact full measurement-matrix fingerprints. Acquisition records, source URLs, archive sizes, and SHA-256 hashes remain in the Git-ignored private staging area at `dataset/private_staging/leakdb_v2_test/`.
- V1’s historical result remains a descriptive reference only: 91.26% accuracy, 80.11% balanced accuracy, 69.68% precision, 64.73% recall, and 67.11% F1 on its previously consumed test. It is not a paired comparison to V2’s new cohort.

### V1 weakness investigation

The V1 artifacts and reports show network-dependent performance and especially weak Hanoi incipient detection (historically 9.80% recall on the consumed V1 test). The saved V1 Logistic Regression reported convergence warnings, and its raw-channel schemas differ by network (35 Net1 channels versus 98 Hanoi channels). V1’s direct raw-channel representation and fixed fitted model were not sufficient on some later scenarios. V2 therefore uses a common causal summary representation and compares pooled and network-specific models. These are plausible explanations for the change, not proof that any one factor caused it; the new experiment changes features, candidate families, thresholds, and test scenarios together.

## V2 method

### Data and grouping

| Partition | Scenario groups | Rows | Positive rows | Positive rate |
|---|---:|---:|---:|---:|
| V1 training groups used for V2 development | 56 | 981,120 before sampling | 82,067 | 8.36% |
| V1 validation groups used for selection | 22 | 385,440 | 33,622 | 8.72% |
| New isolated final cohort | 20 (10 per network) | 350,400 | 51,666 | 14.74% |

The new cohort is deliberately stratified: 10 normal and 10 leak scenarios, with both Net1 and Hanoi represented, including abrupt/incipient events and small/medium/large leak-size bins. It is not a deployment-prevalence sample. Rows were never randomly split. Training-row sampling was deterministic and restricted to training groups; each group was retained as an indivisible split unit. Scenario IDs, network IDs, event metadata, and labels were not predictors.

### Features and preprocessing

The fixed causal extractor produced 137 network-agnostic features from pressure, flow, and demand: current summaries; 30-minute and 3-hour changes; 6-hour, 24-hour, and 7-day trailing residuals and relative residuals; 24-hour causal standardized deviations and past variability; and broad pressure/flow anomaly co-occurrence summaries. Every historical window excludes the current row and uses only earlier values. At the first sample, the current reading initializes the baseline and its residual is zero. Feature extraction reads no labels or event metadata.

Training-only deterministic row caps, training-only zero-variance filtering, and Logistic Regression scaling fitted only on training rows were used. Logistic Regression and HistGradientBoosting used class weighting; Random Forest used balanced subsampling; XGBoost used a training-derived positive-class weight. No LightGBM package was installed. No dependencies were changed.

The local environment was Python 3.12.10, NumPy 2.5.4, pandas 3.1.1, scikit-learn 1.9.1, and XGBoost 3.4.1. The run completed on CPU; LightGBM was unavailable.

### Model selection and threshold

Candidates were Logistic Regression, Random Forest, XGBoost, and HistGradientBoosting, each in pooled and network-specific forms. Each threshold was selected on validation scores from a 301-quantile grid plus a no-alert point, maximizing F2 under a **5% per-row FPR cap**. The candidate selection rule maximized mean per-network validation F2, then preferred higher minimum network incipient recall, mean incipient recall, and precision.

The selected candidate was **pooled Logistic Regression**, with global threshold **0.4494446858**. It had mean per-network validation F2 0.5807, minimum network incipient row recall 0.3241, mean incipient row recall 0.3347, and mean precision 0.8170. The threshold constraint is per timestep; it did not constrain the probability that a long normal scenario would produce any alarm.

## Final test results

The selected V2 model’s untouched-for-selection cohort results were:

| Metric | V2 final test |
|---|---:|
| Accuracy | 94.63% |
| Balanced accuracy | 86.84% |
| Precision | 86.09% |
| Recall | 75.80% |
| F1 | 80.62% |
| ROC-AUC | 0.8648 |
| PR-AUC (average precision) | 0.8214 |
| Row false-positive rate | 2.12% |
| Confusion matrix (TN, FP, FN, TP) | 292,406; 6,328; 12,505; 39,161 |

### Test results by network and event type

| Network | Accuracy | Balanced accuracy | Precision | Recall | F1 | ROC-AUC | PR-AUC | Row FPR |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Net1 | 97.83% | 94.82% | 68.28% | 91.53% | 78.21% | 0.9825 | 0.9295 | 1.89% |
| Hanoi | 91.42% | 85.37% | 91.09% | 73.15% | 81.14% | 0.8693 | 0.8451 | 2.42% |

Incipient row recall was **88.49% in Net1** and **49.54% in Hanoi**. Abrupt row recall was 100.00% in Net1 and 99.97% in Hanoi. Medium-size row recall was 62.33% in Net1 and 37.36% in Hanoi. Small-size row recall was 99.68% in Net1 and 67.56% in Hanoi. Large-size row recall was 99.91% in Net1 and 95.06% in Hanoi. Each stratum has very few independent scenarios, so these estimates are unstable and should not be generalized beyond this cohort.

Event-level detection was 5/5 leak scenarios in each network, with mean detected-event delay 0 minutes for Net1 and 36 minutes for Hanoi. However, **normal-scenario false-alarm rate was 5/5 in each network (10/10 overall)**. The event recall therefore cannot be presented alone as evidence of a reliable alarm system.

### Comparison on the same new cohort

| Model / threshold | Accuracy | Balanced accuracy | Precision | Recall | F1 | ROC-AUC* | Row FPR | Leak scenarios detected | Normal scenarios with any alarm |
|---|---:|---:|---:|---:|---:|---|---:|---:|---:|
| V2 pooled Logistic Regression, validation-selected threshold | 94.63% | 86.84% | 86.09% | 75.80% | 80.62% | 0.9825 Net1 / 0.8693 Hanoi | 2.12% | 10/10 | 10/10 |
| Frozen V1 network-specific Logistic Regression thresholds | 88.23% | 60.65% | 94.11% | 21.54% | 35.05% | 0.8174 Net1 / 0.5402 Hanoi | 0.23% | 9/10 | 4/10 |
| Always normal | 85.26% | 50.00% | 0% | 0% | 0% | — | 0% | 0/10 | 0/10 |
| Validation-calibrated pressure/flow rule | 82.24% | 50.73% | 18.56% | 6.04% | 9.11% | 0.6538 Net1 / 0.5131 Hanoi | 4.58% | 10/10 | 10/10 |

\*The V2 row reports separate per-network AUCs; no pooled AUC is used to compare separately scored network-specific V1 baselines. V1’s accuracy/precision/recall/F1/FPR in this table are aggregated from the exact two network confusion matrices on the new cohort. The V1 model and thresholds were frozen before this cohort was opened.

V2 materially raises row recall and F1 versus V1 on the new cohort, at the cost of higher row FPR and lower precision. Its all-normal-scenarios alarm result is not acceptable for operational interpretation. The simple anomaly rule provides no useful row-level detection at its validation-calibrated threshold.

## Candidate comparison on validation

See [`LEAKDB_V2_MODEL_COMPARISON.md`](LEAKDB_V2_MODEL_COMPARISON.md) for the full per-network metrics. The table below summarizes the validation selection criteria; it is not final-test performance.

| Candidate | Mean per-network F2 | Minimum incipient recall | Mean incipient recall | Mean precision | Mean ROC-AUC | Mean PR-AUC |
|---|---:|---:|---:|---:|---:|---:|
| Network-specific Logistic Regression | 0.4976 | 0.1754 | 0.2418 | 0.8566 | 0.8249 | 0.5707 |
| Network-specific Random Forest | 0.5474 | 0.2789 | 0.3077 | 0.8446 | 0.7984 | 0.6117 |
| Network-specific XGBoost | 0.5559 | 0.2222 | 0.2971 | 0.7330 | 0.8061 | 0.6147 |
| Network-specific HistGradientBoosting | 0.5576 | 0.2657 | 0.3145 | 0.7008 | 0.8177 | 0.6293 |
| Pooled Logistic Regression **(selected)** | **0.5807** | **0.3241** | **0.3347** | 0.8170 | **0.8464** | **0.6656** |
| Pooled Random Forest | 0.5560 | 0.3047 | 0.3319 | 0.6493 | 0.8026 | 0.6159 |
| Pooled XGBoost | 0.5718 | 0.2711 | 0.3041 | 0.8977 | 0.8024 | 0.6240 |
| Pooled HistGradientBoosting | 0.5718 | 0.2647 | 0.3010 | **0.9049** | 0.8190 | 0.6344 |

V1’s FPR-capped validation baseline had F2 0.3811 in Net1 and 0.4906 in Hanoi. The selected pooled V2 candidate scored F2 0.4800 and 0.6815, respectively, on validation. Validation incipient recall nevertheless remained low (0.3454 Net1; 0.3241 Hanoi), which cautions against interpreting the stronger Net1 result on the small new test as stable improvement.

## Feature weights and error review

The largest absolute standardized Logistic Regression coefficients were demand current mean (-30.92), flow current minimum (+14.65), pressure past 24-hour standard-deviation maximum (+7.61), pressure past 24-hour standard-deviation mean (-5.89), demand 24-hour residual mean (+5.47), flow current mean (+5.03), pressure current maximum (-4.64), and pressure 7-day residual maximum (+4.55). These are model coefficients, not causal effects or sensor-level explanations; correlated aggregate features can redistribute coefficient magnitude.

Primary observed failure: every normal final-test scenario generated at least one threshold-crossing row. Secondary weak segment: Hanoi medium and incipient cases (37.36% and 49.54% row recall). Net1’s high incipient/small recall occurred with notably lower precision, and the Net1 small stratum row FPR was 5.37%. No confidence interval is reported: with only five leak and five normal groups per network, a row bootstrap would be misleading, and the runner did not retain per-scenario prediction vectors for a grouped bootstrap.

## Reproducibility and artifacts

- Run log: `backend/ai/leakage/experiments/leakdb_v2/run.log` (started 2026-12-01 10:31:54 +05:30, completed 10:59:55 +05:30, exit code 0).
- Machine-readable result: [`LEAKDB_V2_RESULTS.json`](LEAKDB_V2_RESULTS.json); experiment copy: `backend/ai/leakage/experiments/leakdb_v2/LEAKDB_V2_RESULTS.json`.
- Selected estimator: `backend/ai/leakage/experiments/leakdb_v2/pooled_logisticregression.joblib` (SHA-256 `8862a76aedc2f20cb985761f879b56a7956f0221f6416ac0f046efc1fd89ae21`). All candidate estimator hashes are in the results JSON.
- Feature and run configuration: `backend/ai/leakage/experiments/leakdb_v2/feature_config.json` and `run_config.json`.
- Frozen selection record: `backend/ai/leakage/experiments/leakdb_v2/selected_candidate.json`.
- Acquisition hashes and exact scenario identities: Git-ignored `dataset/private_staging/leakdb_v2_test/acquisition_manifest.json` and `scenario_manifest.csv`.
- Focused feature tests: `backend/ai/leakage/experiments/leakdb_v2/test_causal_features.py`.

Command used:

```powershell
.\backend\.venv-detection\Scripts\python.exe backend/ai/leakage/experiments/leakdb_v2/run_v2.py
```

Do not rerun this command against the same final cohort as a new independent confirmation. The V2 output guard prevents overwriting completed artifacts. A future independent evaluation needs a newly frozen cohort, and should select an alarm policy that constrains scenario-level false alarms using validation data before that cohort is opened.

## Limitations and recommendation

- LeakDB measurements are simulated benchmark outputs, not water-utility field telemetry.
- The new test cohort has 20 groups from the same benchmark generator and only two network configurations. It establishes group-level separation from V1 development IDs, not broad external validity.
- Scenario sampling is balanced by design while row prevalence is 14.74%; neither reflects a verified operational prevalence.
- The threshold cap is row-level, while long scenarios accumulate alerts. A deployment-relevant alarm episode definition, persistence/hysteresis, and false alarms per normal scenario need validation on development data.
- Incipient/medium performance varies sharply by network. No severity estimate was trained or validated.
- No application API, frontend, database, schema, model registry, approval gate, or production workflow was changed. V2 remains research-only.

**Final decision: V2 PARTIALLY IMPROVED — further research required.** The model improves row recall and F1 on the new cohort versus frozen V1, but misses several aspirational targets and alarms in every normal scenario in this small test. Keep the application prediction-free. The next research step is validation-only alarm episode calibration, then a larger fresh scenario cohort from additional networks/configurations before another locked evaluation.
