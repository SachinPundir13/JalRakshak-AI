# LeakDB Baseline Model Comparison

Experiment completed: 2026-11-30T17:43:31.194824+00:00
Runtime: 472.2 seconds; fixed seed: 20261130
Selected family: **LogisticRegression**, selected from validation only.

## Validation candidate comparison

Each family was fitted independently for Net1 and Hanoi. Thresholds were selected on validation rows by maximizing F1 (ties prefer recall, then precision, then the higher threshold). The rows below are validation metrics at those thresholds. Test outcomes did not select a model or threshold.

| Model | Network | Threshold | Accuracy | Balanced accuracy | Precision | Recall | F1 | ROC-AUC | PR-AUC (AP) | FPR | Confusion matrix (TN/FP/FN/TP) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| LogisticRegression | Net1 | 0.82 | 84.48% | 69.13% | 40.19% | 48.64% | 44.01% | 0.742 | 0.480 | 10.38% | TN 151,058 / FP 17,495 / FN 12,413 / TP 11,754 |
| LogisticRegression | Hanoi | 0.64 | 97.17% | 71.65% | 97.48% | 43.36% | 60.02% | 0.756 | 0.506 | 0.06% | TN 183,159 / FP 106 / FN 5,355 / TP 4,100 |
| RandomForest | Net1 | 0.44 | 91.15% | 65.87% | 92.17% | 32.13% | 47.65% | 0.753 | 0.480 | 0.39% | TN 167,893 / FP 660 / FN 16,402 / TP 7,765 |
| RandomForest | Hanoi | 0.32 | 96.22% | 67.71% | 73.22% | 36.10% | 48.36% | 0.695 | 0.411 | 0.68% | TN 182,017 / FP 1,248 / FN 6,042 / TP 3,413 |
| XGBoost | Net1 | 0.63 | 91.19% | 65.78% | 93.65% | 31.88% | 47.57% | 0.680 | 0.445 | 0.31% | TN 168,031 / FP 522 / FN 16,463 / TP 7,704 |
| XGBoost | Hanoi | 0.25 | 95.58% | 64.57% | 59.73% | 30.20% | 40.11% | 0.646 | 0.346 | 1.05% | TN 181,340 / FP 1,925 / FN 6,600 / TP 2,855 |
| HistGradientBoosting | Net1 | 0.80 | 91.15% | 65.89% | 92.12% | 32.17% | 47.68% | 0.690 | 0.448 | 0.39% | TN 167,888 / FP 665 / FN 16,393 / TP 7,774 |
| HistGradientBoosting | Hanoi | 0.80 | 96.57% | 65.53% | 96.49% | 31.13% | 47.07% | 0.679 | 0.386 | 0.06% | TN 183,158 / FP 107 / FN 6,512 / TP 2,943 |

Family selection score (mean of network validation F1): **LogisticRegression = 0.520**. The next highest was Random Forest at 0.480.

### Validation by leak type

This diagnostic breakdown uses event type only to group validation scenarios; event metadata was not used as a predictor.

| Model | Network | Leak type | Accuracy | Balanced accuracy | Precision | Recall | F1 | ROC-AUC | PR-AUC (AP) | FPR |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| LogisticRegression | Net1 | abrupt | 76.93% | 52.99% | 8.17% | 25.54% | 12.38% | 0.416 | 0.292 | 19.57% |
| LogisticRegression | Net1 | incipient | 74.28% | 70.51% | 75.16% | 52.36% | 61.72% | 0.815 | 0.768 | 11.34% |
| LogisticRegression | Hanoi | abrupt | 98.84% | 93.38% | 100.00% | 86.76% | 92.91% | 0.994 | 0.980 | 0.00% |
| LogisticRegression | Hanoi | incipient | 90.77% | 50.94% | 49.04% | 2.10% | 4.04% | 0.420 | 0.093 | 0.22% |
| RandomForest | Net1 | abrupt | 98.06% | 85.84% | 96.98% | 71.83% | 82.53% | 0.920 | 0.795 | 0.15% |
| RandomForest | Net1 | incipient | 70.57% | 62.84% | 99.76% | 25.73% | 40.91% | 0.750 | 0.724 | 0.04% |
| RandomForest | Hanoi | abrupt | 96.68% | 85.50% | 88.05% | 71.94% | 79.18% | 0.957 | 0.820 | 0.94% |
| RandomForest | Hanoi | incipient | 89.59% | 50.26% | 11.97% | 2.02% | 3.46% | 0.519 | 0.107 | 1.51% |
| XGBoost | Net1 | abrupt | 98.06% | 85.86% | 97.02% | 71.86% | 82.57% | 0.769 | 0.738 | 0.15% |
| XGBoost | Net1 | incipient | 70.46% | 62.70% | 99.85% | 25.43% | 40.54% | 0.606 | 0.612 | 0.03% |
| XGBoost | Hanoi | abrupt | 93.85% | 78.97% | 66.21% | 60.94% | 63.46% | 0.863 | 0.673 | 2.99% |
| XGBoost | Hanoi | incipient | 90.70% | 50.39% | 34.81% | 0.97% | 1.89% | 0.495 | 0.101 | 0.18% |
| HistGradientBoosting | Net1 | abrupt | 98.08% | 85.85% | 97.33% | 71.83% | 82.66% | 0.794 | 0.740 | 0.13% |
| HistGradientBoosting | Net1 | incipient | 70.59% | 62.87% | 99.83% | 25.77% | 40.97% | 0.587 | 0.600 | 0.03% |
| HistGradientBoosting | Hanoi | abrupt | 96.58% | 81.34% | 97.12% | 62.87% | 76.33% | 0.890 | 0.755 | 0.18% |
| HistGradientBoosting | Hanoi | incipient | 90.86% | 50.47% | 97.87% | 0.95% | 1.88% | 0.484 | 0.103 | 0.00% |

## Final untouched test comparison

Only the validation-selected Logistic Regression family was evaluated on the test partition. Thresholds were fixed at 0.82 for Net1 and 0.64 for Hanoi before test bundles were loaded.

| Evaluation slice | Accuracy | Balanced accuracy | Precision | Recall | F1 | ROC-AUC | PR-AUC (AP) | FPR | Confusion matrix (TN/FP/FN/TP) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Net1 | 96.32% | 87.08% | 99.35% | 74.25% | 84.98% | 0.887 | 0.823 | 0.08% | TN 150,530 / FP 120 / FN 6,322 / TP 18,228 |
| Hanoi | 86.19% | 72.99% | 49.15% | 54.88% | 51.86% | 0.744 | 0.635 | 8.90% | TN 137,970 / FP 13,483 / FN 10,714 / TP 13,033 |
| Combined decision outputs | 91.26% | 80.11% | 69.68% | 64.73% | 67.11% | 0.806* | 0.723* | 4.50% | TN 288,500 / FP 13,603 / FN 17,036 / TP 31,261 |

*Combined AUC values pool scores from separately fitted network-specific models and are secondary; use the per-network AUCs as the primary ranking metrics. The combined threshold is network-specific, not a single scalar.

### Test by network and leak type

| Network | Leak type | Accuracy | Balanced accuracy | Precision | Recall | F1 | ROC-AUC | PR-AUC (AP) | FPR |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Net1 | abrupt | 99.73% | 99.57% | 98.81% | 99.34% | 99.08% | 0.996 | 0.996 | 0.20% |
| Net1 | incipient | 88.03% | 81.44% | 99.81% | 62.93% | 77.19% | 0.835 | 0.836 | 0.06% |
| Hanoi | abrupt | 98.26% | 96.51% | 99.77% | 93.09% | 96.31% | 0.987 | 0.978 | 0.07% |
| Hanoi | incipient | 81.31% | 54.90% | 100.00% | 9.80% | 17.84% | 0.571 | 0.347 | 0.00% |

### Group-level test outcomes

| Network | Leak scenarios detected (any true-positive row) | Leak scenarios | Event detection rate | Normal scenarios with any false-positive row | Normal scenarios | Always-normal accuracy |
|---|---:|---:|---:|---:|---:|---:|
| Net1 | 6 | 6 | 100.00% | 2 | 4 | 85.99% |
| Hanoi | 4 | 6 | 66.67% | 1 | 4 | 86.45% |
| Combined | 10 | 12 | 83.33% | 3 | 8 | 86.22% |

## Interpretation

- Logistic Regression had the best validation family-selection score, but its fitted coefficients hit the 200-iteration cap on both networks. Scikit-learn emitted a convergence warning; the candidate did fit and produced predictions, but the selected estimator is not fully converged and should be treated as provisional.
- The pooled test accuracy exceeds 90%, but Net1 and Hanoi differ sharply. Hanoi accuracy (86.19%) is slightly below its always-normal baseline (86.45%); its recall is 54.88% and FPR is 8.90%. Net1 accounts for most of the aggregate gain.
- Abrupt leaks are detected much more reliably than incipient leaks. Hanoi incipient recall is 9.80%, with ROC-AUC 0.571; this is not a dependable detector for that class.
- Test prevalence (13.78%) is higher than train prevalence (8.37%). The always-normal test accuracy is therefore already 86.22%; accuracy alone overstates usefulness.
- LightGBM was not installed and was not evaluated. No dependency was installed or changed.
- All values are for simulated LeakDB benchmark scenarios, not real utility telemetry. The test contains only 20 independent scenarios and is not a basis for field accuracy claims.

Full machine-readable validation/test metrics and checksums are in [`LEAKDB_BASELINE_RESULTS.json`](backend/ai/leakage/experiments/leakdb_baseline/LEAKDB_BASELINE_RESULTS.json).
