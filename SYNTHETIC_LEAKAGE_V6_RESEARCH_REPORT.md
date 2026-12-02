# JalRakshak AI — V6 advanced leakage research

**Decision: C — stop synthetic-model iteration and prioritize independent real-world validation.** V6 is a useful final controlled feature study, but it does not show statistically or practically reliable improvement over v5. It remains synthetic-only and is not connected to the application.

## Executive summary

V6 reuses the frozen v5-003 scenario split and its already reported test set for the paired comparison requested. No synthetic measurements were regenerated. V6 adds causal 12-hour baselines, sensor-directional CUSUM, within-window trend/change features, and cross-sensor response summaries. The first 12 hours are excluded so availability of a longer reference cannot reveal scenario time. Models and thresholds were selected/calibrated from train/validation data only.

The model selected by validation small-event recall (AP tie-break) was Logistic Regression with v6 features. On the common eligible test windows it achieved ROC-AUC **0.615**, AP **0.512**, precision **0.652**, recall **0.209**, F1 **0.317**, and window FPR **0.054**. It detected **28/48 events**; small/medium/large event recall was **7/16 (43.8%)**, **8/16 (50.0%)**, and **13/16 (81.3%)**. Median delay was 4.58 hours overall, but **12.92 hours for detected small events**. **37/72 normal scenarios (51.4%)** had at least one false alarm.

V6 did not meet any overall desired operating targets (ROC-AUC 0.75, precision 0.75, recall 0.65, F1 0.70, FPR ≤0.05). Small event recall remains below 0.60. Changing the operating threshold to calibrate a 5% false-alarm rate per validation scenario produced test window FPR 0.003 and precision 0.948, but only **14/48 events (29.2%)** were detected; test normal-scenario false alarms were 7/72 (9.7%). This illustrates the precision/recall trade-off rather than a solution.

## V5 small-leak failure analysis (completed before v6 fitting)

The frozen v5 model detected **5/16 small events** at its original threshold. The 8 sudden small events had 3 detections; the 8 gradual events had 2. The sample is too small for reliable mode/location conclusions. Median measured pressure change versus the prior baseline and median flow change did not cleanly separate detections from misses; missed events sometimes had as large or larger aggregate flow increases. A simple amplitude threshold is not supported by these observations.

The v5 manifest lacks exact leak-hole diameters, pipe length/diameter/roughness, terminal-demand traces, clean hydraulic signals, sensor-specific noise realizations, and the identity of failed channels. Therefore the misses cannot be causally attributed to exact leak size, pipe characteristics, demand masking, or a particular failed/noisy sensor. The machine-readable descriptive analysis is `backend/ai/leakage/experiments/synthetic-leakage-v5-003/small_leak_failure_analysis.json`; details are in [SYNTHETIC_LEAKAGE_V6_FAILURE_ANALYSIS.md](SYNTHETIC_LEAKAGE_V6_FAILURE_ANALYSIS.md).

## Experimental design

- **Dataset:** unchanged v5-003 synthetic scenarios, groups, labels, and split. Eligible windows require `window_start >= 144` five-minute steps, so all candidates have complete 12-hour pre-window history. This leaves 21,000 total windows, 4,200 in each split, with 360/120/120 whole scenarios and no scenario overlap. Test has 1,373 positive windows (32.7%); this is an enriched synthetic sample, not real prevalence.
- **Paired feature ablation:** same training windows, scenarios, model family, HGB hyperparameters, random seed, and validation threshold procedure for v5 feature set and v6 feature set.
- **Candidates:** HistGradientBoosting, Random Forest, Gradient Boosting, Logistic Regression, and XGBoost (available in the existing research environment). No deep model was added. Class weighting/sample weights are training-only. Imputation and logistic scaling are fit on training only.
- **Threshold/model selection:** primary threshold is the empirical 95th percentile of validation clean-window scores. V6 selection maximizes validation small-leak event recall at that threshold, with validation AP as tie-break. No test metric selected a model or threshold. A separate event-level threshold is the 95th percentile of validation normal-scenario maximum scores.
- **Intervals:** 500 paired test-scenario cluster bootstrap replicates for the HGB feature ablation and 500 for selected-model window metrics; Wilson 95% intervals for event and normal-scenario rates. The v5 test has been examined in v5 and v6; it is not a new untouched test.

V6 features include: v5 per-window summaries; six- and twelve-hour prior-only per-sensor deltas and robust z-scores; directional one-sided CUSUM for pressure decreases and flow increases; first-versus-second one-hour change features; and counts/summaries of consistent cross-sensor pressure/flow responses. No 24-hour baseline is used because the synthetic event can begin before a full 24-hour pre-event reference is available. CUSUM and change features do not receive future samples.

Validation-only grouped feature-family permutation AP drops for the selected v6 Logistic Regression were: v5 features **0.107**, six-hour CUSUM/change **0.001**, twelve-hour CUSUM/change **0.034**, and cross-sensor consistency **0.004**. Within this simulator, most incremental association came from the 12-hour baseline family; CUSUM and the response-consistency summary contributed little. This is predictive association, not causal evidence.

## Candidate model comparison

All candidates used the same scenario-grouped split and validation-derived clean-window threshold policy. These are descriptive test results only; the v5 test was already examined and was not a fresh independent test. Model selection used validation small-event recall with validation AP as the tie-break, not these test scores.

| Candidate | ROC-AUC | AP | Precision | Recall | F1 | Window FPR |
|---|---:|---:|---:|---:|---:|---:|
| HistGradientBoosting | 0.604 | 0.520 | 0.599 | 0.241 | 0.344 | 0.079 |
| Random Forest | 0.578 | 0.510 | 0.632 | 0.232 | 0.340 | 0.066 |
| Gradient Boosting | 0.571 | 0.499 | 0.642 | 0.205 | 0.311 | 0.056 |
| Logistic Regression (selected by validation rule) | 0.615 | 0.512 | 0.652 | 0.209 | 0.317 | 0.054 |
| XGBoost | 0.587 | 0.512 | 0.652 | 0.224 | 0.333 | 0.058 |

No candidate approaches the desired recall/F1 targets; all test window false-positive rates are at or above approximately 5.4%. These results do not support a useful operational detector.

## V5 versus V6

### Frozen v5 artifact versus selected v6 model on the common test windows

| Metric | Frozen v5 HGB | Selected v6 Logistic Regression |
|---|---:|---:|
| Accuracy | 0.718 | 0.705 |
| Precision | 0.688 | 0.652 |
| Recall | 0.253 | 0.209 |
| F1 | 0.370 | 0.317 |
| ROC-AUC | 0.608 | 0.615 |
| AP | 0.540 | 0.512 |
| Window FPR | 0.056 | 0.054 |
| Events detected | 29/48 (60.4%) | 28/48 (58.3%) |
| Small events | 5/16 (31.3%) | 7/16 (43.8%) |
| Medium events | 12/16 (75.0%) | 8/16 (50.0%) |
| Large events | 12/16 (75.0%) | 13/16 (81.3%) |
| Normal scenarios with ≥1 alarm | 31/72 (43.1%) | 37/72 (51.4%) |
| Median delay, detected events | 4.58 h | 4.58 h |

This comparison changes both model family and feature set; it is useful context but not the controlled feature ablation. V6 selects a small-event operating point on validation, gains two small-event detections on this test, but loses one overall event, four medium events, and has six more normal scenarios with false alarms. Small-event median delay is worse (12.92 h for v6 versus 6.75 h for v5).

### Controlled same-seed HistGradientBoosting feature ablation

Both HGB models use the same v6 training/test windows and validation threshold policy. The only intended difference is v5 versus v6 feature construction.

| Metric | V5 features | V6 features | Difference |
|---|---:|---:|---:|
| ROC-AUC | 0.586 | 0.604 | +0.018 |
| AP | 0.508 | 0.520 | +0.013 |
| Precision | 0.590 | 0.599 | +0.008 |
| Recall | 0.236 | 0.241 | +0.005 |
| F1 | 0.337 | 0.344 | +0.007 |
| Window FPR | 0.080 | 0.079 | −0.001 |
| Events detected | 25/48 (52.1%) | 29/48 (60.4%) | +4 events |
| Small events | 5/16 (31.3%) | 8/16 (50.0%) | +3 events |
| Normal scenarios with ≥1 alarm | 28/72 (38.9%) | 31/72 (43.1%) | +3 scenarios |

Paired 95% whole-scenario bootstrap intervals for v6-minus-v5 differences:

| Difference | 95% interval |
|---|---:|
| ROC-AUC | −0.002 to +0.038 |
| AP | −0.003 to +0.027 |
| Recall | −0.013 to +0.020 |
| F1 | −0.014 to +0.028 |
| Window FPR | −0.017 to +0.014 |
| Event recall | −0.024 to +0.207 |
| Small-event recall | 0.000 to +0.406 |
| Normal-scenario false-alarm rate | −0.028 to +0.111 |

Every interval includes no difference (small-event interval touches zero). With only 16 small events, this is not evidence of a statistically reliable or practically safe gain. Both paired HGB operating points also have test window FPR around 0.08 despite 0.05 validation calibration.

### Selected v6 uncertainty

For selected v6 Logistic Regression, 500 scenario-cluster bootstrap intervals were: ROC-AUC **0.548–0.678**, AP **0.390–0.611**, precision **0.479–0.764**, recall **0.131–0.305**, F1 **0.209–0.427**, and window FPR **0.039–0.072**. Wilson 95% intervals: overall event recall 28/48 **0.443–0.712**; small 7/16 **0.231–0.668**; medium 8/16 **0.280–0.720**; large 13/16 **0.570–0.934**; normal-scenario false alarm 37/72 **0.401–0.626**.

## Why the result is not a real detector

V5/v6 are generated from the same seven-edge tree surrogate. They do not include transient hydraulics, network loops, pressure-dependent demand, control actions, tanks, field-calibrated sensor models, or real operating policies. Only five of seven edge flows are observed. Severity is assigned by injected hole-diameter band. The test uses one simulator family and one seed. V6’s same held-out test was previously reported and is reused here by design; independent confirmation is still required.

## Reproduction and artifacts

From `backend/` with the existing `.venv-detection` environment, use a new empty output directory because the benchmark refuses overwrites:

```powershell
.\.venv-detection\Scripts\python.exe -m ai.leakage.synthetic_benchmark_v6 `
  --v5-dir ai\leakage\experiments\synthetic-leakage-v5-003 `
  --out ai\leakage\experiments\synthetic-leakage-v6-reproduction
```

The final artifact directory is `backend/ai/leakage/experiments/synthetic-leakage-v6/`. It contains the selected model, experiment/training/feature configuration, machine-readable evaluation, paired comparison intervals, run log, and SHA-256 inventory. The selected model SHA-256 is recorded in `artifact_checksums.json`. The v6 benchmark log is `backend/test-results/synthetic-leakage-v6.log`; paired-bootstrap log is `backend/test-results/synthetic-leakage-v6-paired-bootstrap.log`.

## Final recommendation

**C. Available synthetic data is insufficient to support another meaningful improvement cycle; stop synthetic model development and prioritize independent real-world validation.** Preserve v5 as the previous prototype and v6 as the final feature-study artifact. Do not deploy either model. The next useful work is to obtain independently sourced, adequately instrumented network data with event-level leak ground truth, sensor/topology metadata, and a preregistered temporal/network holdout.
## Verification

- V6 benchmark: exit code 0; captured output in `backend/test-results/synthetic-leakage-v6.log` (531.86 seconds). It emitted an `All-NaN slice encountered` runtime warning when CUSUM features were calculated for fully missing simulated channels; these are handled by the training-only median imputer.
- Paired scenario-bootstrap analysis: exit code 0; 500 replicates; log `backend/test-results/synthetic-leakage-v6-paired-bootstrap.log`.
- Focused V6 tests: **7 passed** by direct invocation in the research environment. Pytest is not installed in that environment.
- Full backend suite: **153 passed, 5 skipped, 0 failed**, exit code 0, 63.57 seconds. Research-dependent test modules are skipped in the app environment where pandas/scikit-learn are unavailable; focused V6 checks ran separately. One existing Starlette/httpx deprecation warning was reported.
- Python compilation: passed. No database was accessed, no application/database schema was changed, and no model was registered, approved, activated, or integrated.
