# LeakDB Supervised Baseline Experiment Report

## Result

The first scenario-grouped supervised LeakDB baseline experiment completed. **Logistic Regression** was selected using validation results only and then evaluated on the previously untouched 20-group test split. The combined network-specific system achieved **91.26% test accuracy**, but its performance is not uniformly useful: Hanoi accuracy is below the always-normal baseline, Hanoi incipient-leak recall is only 9.80%, and the selected Logistic Regression fits did not converge within the configured iteration cap. Treat this as a research baseline, not an approved or application-ready detector.

**90%+ pooled accuracy was reached; strong and consistent leakage detection was not.**

No model was registered, approved, activated, or integrated into the application. The prediction-free inspection workflow remains unchanged.

## Dataset and split

- Source: private staged LeakDB benchmark, simulated hydraulic data (not field SCADA).
- Fixed manifest: `dataset/private_staging/leakdb/scenario_split_manifest_v2.csv`.
- Groups: 56 train, 22 validation, 20 test. `Net1:126` and `Net1:911` remained excluded; the split was not changed.
- Group keys and full measurement fingerprints were checked for cross-split overlap. None were found.
- Models were fit separately for Net1 and Hanoi because their raw channel schemas differ. Pressure, flow, and demand values were used; timestamp, scenario ID, network ID, label metadata, leak type/location/diameter, and network files were not predictors.
- The three training-identified constant-zero channels were removed by a zero-variance mask fitted on training rows only: Net1 `demand__Node_10` and `pressure__Node_9`; Hanoi `pressure__Node_1`. Kept features: 33 Net1 and 97 Hanoi.
- No future or temporal-window features were used: each prediction uses contemporaneous sensor measurements only. No rows were randomly split.

### Row class distribution

| Split | Positive leak rows | Normal rows | Positive prevalence |
|---|---:|---:|---:|
| Train | 82,067 | 899,053 | 8.37% |
| Validation | 33,622 | 351,818 | 8.72% |
| Test | 48,297 | 302,103 | 13.78% |

The scenario selection is stratified for coverage, not representative of real deployment prevalence. The held-out test prevalence differs from train/validation and makes accuracy particularly easy to misread.

## Training and selection procedure

- Environment: Python 3.12.10, NumPy 2.5.4, scikit-learn 1.9.1, XGBoost 3.4.1. LightGBM was not installed, so it was not trained; no dependencies were installed or changed.
- Trained Logistic Regression, Random Forest, HistGradientBoosting, and XGBoost per network (eight fitted artifacts total).
- Class weighting was derived from training labels only: `balanced` for Logistic Regression and HistGradientBoosting, `balanced_subsample` for Random Forest, and `scale_pos_weight` for XGBoost.
- Standard scaling for Logistic Regression and zero-variance filtering were fit on each network training partition only. Tree models used the training-fold zero-variance mask without scaling.
- Fixed seed: 20261130. Full model parameters, package versions, split manifest SHA-256, thresholds, artifact checksums, validation metrics, and test metrics are in `backend/ai/leakage/experiments/leakdb_baseline/LEAKDB_BASELINE_RESULTS.json` and `experiment_config.json`.
- For each candidate/network, a threshold from 0.01 to 0.99 in 0.01 increments was selected on validation data by maximum F1; ties preferred recall, precision, then the higher threshold. The family was selected by mean validation F1 across the two networks (ties: recall, then precision).
- Selected family: Logistic Regression, mean validation F1 0.520 (Net1 0.440 at threshold 0.82; Hanoi 0.600 at threshold 0.64). The test bundles were loaded only after this choice and thresholds were fixed.

Validation comparison tables for every trained candidate and network, including abrupt/incipient breakdowns, are in [`LEAKDB_MODEL_COMPARISON.md`](LEAKDB_MODEL_COMPARISON.md).

## Final test results

| Slice | Accuracy | Balanced accuracy | Precision | Recall | F1 | ROC-AUC | PR-AUC (AP) | False-positive rate | Confusion matrix |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Net1 | 96.32% | 87.08% | 99.35% | 74.25% | 84.98% | 0.887 | 0.823 | 0.08% | TN 150,530; FP 120; FN 6,322; TP 18,228 |
| Hanoi | 86.19% | 72.99% | 49.15% | 54.88% | 51.86% | 0.744 | 0.635 | 8.90% | TN 137,970; FP 13,483; FN 10,714; TP 13,033 |
| Combined network-specific outputs | 91.26% | 80.11% | 69.68% | 64.73% | 67.11% | 0.806* | 0.723* | 4.50% | TN 288,500; FP 13,603; FN 17,036; TP 31,261 |

*Combined ROC-AUC / PR-AUC pool scores from separately fitted network-specific models; these are secondary. Per-network AUCs are the primary ranking metrics. The composite uses different network-specific thresholds, not a single global threshold.

### Test by network and event type

| Network | Type | Accuracy | Balanced accuracy | Precision | Recall | F1 | ROC-AUC | PR-AUC (AP) | FPR |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Net1 | abrupt | 99.73% | 99.57% | 98.81% | 99.34% | 99.08% | 0.996 | 0.996 | 0.20% |
| Net1 | incipient | 88.03% | 81.44% | 99.81% | 62.93% | 77.19% | 0.835 | 0.836 | 0.06% |
| Hanoi | abrupt | 98.26% | 96.51% | 99.77% | 93.09% | 96.31% | 0.987 | 0.978 | 0.07% |
| Hanoi | incipient | 81.31% | 54.90% | 100.00% | 9.80% | 17.84% | 0.571 | 0.347 | 0.00% |

### Scenario-level outcome

The 12 held-out leak scenarios had at least one true-positive timestep in 10 cases (83.33%); all six abrupt scenarios and four of six incipient scenarios were detected at least once. Three of eight normal scenarios had at least one false-positive timestep. This permissive ?any positive timestep? event indicator does not measure detection delay or operational alarm quality.

### Majority-class baseline

Always predicting normal on the test set gives accuracy 86.22%, balanced accuracy 50.00%, recall 0%, and FPR 0%. The selected composite improves pooled accuracy by 5.04 percentage points and obtains 64.73% recall, but that does not mean it generalizes evenly: Net1 accuracy is 96.32% versus a 85.99% always-normal baseline; Hanoi is 86.19% versus an 86.45% baseline.

Hanoi test slice: 86.19% accuracy, 54.88% recall, 49.15% precision, 8.90% FPR. Net1: 96.32% accuracy, 74.25% recall, 99.35% precision, 0.08% FPR.

## Important warnings and interpretation

- Both Logistic Regression estimators reached `max_iter=200` and emitted `lbfgs failed to converge` warnings. They generated predictions, but the selected coefficients are not confirmed converged. This weakens confidence in the selected model. Do not tune this model against the already-seen test set; any revised final evaluation requires a new untouched scenario holdout.
- Incipient performance is inadequate for a dependable detector, especially in Hanoi: 9.80% row recall, 57.07% ROC-AUC, and only one of three incipient Hanoi test scenarios had any true-positive row. Net1 incipient row recall was 62.93%.
- The high aggregate accuracy is driven mainly by Net1 and the normal-row majority. Hanoi is slightly worse than its always-normal accuracy baseline.
- Test scenarios are only 20 independent groups, while row metrics count 350,400 temporally related samples. Those row metrics are not 350,400 independent trials; no row-level confidence interval is claimed.
- LeakDB contains two simulated network configurations from one benchmark-generation context. These results do not establish performance on physical networks or utility SCADA.
- The two excluded Net1 label conflicts and the general 0/+1 boundary ambiguity remain unresolved; labels were used unchanged.

## Artifacts and reproducibility

Artifacts are under `backend/ai/leakage/experiments/leakdb_baseline/`: `run_experiment.py`, `experiment_config.json`, `LEAKDB_BASELINE_RESULTS.json`, `run.log`, and eight network-specific `.joblib` estimators with their training-only preprocessing and thresholds. SHA-256 hashes for every model artifact are recorded in the results JSON. The two `LogisticRegression` files are the selected experimental candidate.

Run from the repository root (existing research environment):

```powershell
.\backend\.venv-detection\Scripts\python.exe backend/ai/leakage/experiments/leakdb_baseline/run_experiment.py
```

The script verifies the fixed split and exclusions and refuses to overwrite existing model/results artifacts. It does not read test bundles until validation-based model-family selection is complete. LeakDB source data remain under Git-ignored `dataset/private_staging/`; nothing was added from that directory.

## Recommendation

Suitable for further benchmark research only, after addressing Logistic Regression convergence and evaluating future revisions on a new untouched scenario holdout. **Not suitable for application activation or a real-world leakage claim.** The aspirational 90% accuracy threshold was met only on pooled test accuracy; strong recall was not achieved consistently across networks or leak types.
