# BattLeDIM 2018 Advanced Leakage Model Experiment

**Decision: no improved model was demonstrated.** This is an offline research comparison on BattLeDIM's simulated L-Town network. No model was registered, approved, activated, or connected to JalRakshak AI. The application's prediction-free inspection workflow is unchanged.

## Dataset integrity and alignment

All four original files were read from `dataset/private_staging/battledim_2018/`. They were not modified. File sizes and both checksum sets matched the official Zenodo record and the previous experiment registry:

| File | Bytes | Zenodo MD5 | Registry SHA-256 | Result |
|---|---:|---|---|---|
| `2018_SCADA_Pressures.csv` | 22,593,812 | `d389d8541350c19ff0bfc6b80f246d35` | `7782d890a7195699be94ddc01cba392da7ca285908afff619065a9616e04dcae` | Match |
| `2018_SCADA_Demands.csv` | 56,499,753 | `8803afcb1da2428de169237be3d911fb` | `713d9f03ff94128f44c7d8036a032cc1d7eebcbbc94fda9def2bbc3efc047dd5` | Match |
| `2018_SCADA_Flows.csv` | 4,023,420 | `d0602c06946b46287e956f007e4264ee` | `7f7e8625c9d92b083ee079a54cffb9ef803876de1e35017c1da0455968daf3ff` | Match |
| `2018_SCADA_Levels.csv` | 2,721,000 | `92a512d6749ddf66fd6d99f2bdde6cc4` | `a1fc5f0229448a620b6220f4d079b3162a255b3070acdce448608fbfc760903c` | Match |

Each CSV contains 105,120 5-minute records, covering 2018-01-01 00:00 through 2018-12-31 23:55. Timestamp sequences are monotonic at five-minute cadence; there are no duplicate timestamps, duplicate rows, missing cells, or nonnumeric cells. Channel counts: 33 pressure, 82 demand, 3 flow, and 1 level. The existing 2018 label table has 14 leak onsets; all are within the SCADA period and align exactly to the five-minute grid. Its 3-day onset windows produce 39 positive feature-days across the complete 351-day feature period.

The prior SHA-256 values were preserved in the existing experiment registry. This run independently recomputed and matched them. The official source is the [BattLeDIM Zenodo record](https://zenodo.org/records/4017659); cite the dataset and authors as specified there. BattLeDIM is a simulated benchmark network, not observed municipal water-board telemetry.

## Feature engineering and validation

`advanced_features.py` computes causal trailing features from per-sensor pressure and flow readings: same-time-of-week residuals; night-window median/spread; rolling mean, standard deviation, and median; trailing 28-day median/MAD deviations; positive and negative CUSUM; and a 3-day versus preceding 14-day contrast. It adds compact channel summaries. No neighbor-correlation features were created because verified sensor-topology metadata was unavailable. Demand and tank-level topology was not inferred. Leading gaps are not backfilled from future observations.

Two feature sets were compared: **aggregate** (45 columns: existing aggregate plus engineered summaries) and **sensor-level** (375 columns: existing aggregate plus per-channel features). The feature generator emits 438 columns overall, but these two documented subsets are the actual model inputs.

The benchmark uses expanding-window nested forward CV: four outer folds and three inner folds, with a seven-day purge. First 25% warmup is not scored. Each model's imputation, feature selection (up to 30 features), scaling where applicable, class weighting/sample weights, and threshold calibration are confined to training partitions. No oversampling is used. Each outer-fold decision threshold is calibrated from clean inner forward-OOF scores to a nominal 5% false-alarm quantile. It is not tuned on the outer test block. The held-out outer predictions cover 263 days (2018-04-13 through 2018-12-31), including 27 positive days; 88 initial feature-period days and 12 positive days are outside the scored outer windows. The target is day-level detection within three days of each onset, not localization or event-wise diagnosis.

Metrics below aggregate outer-fold predictions. `AP` is average precision (PR-AUC summary). Confidence intervals are 95% weekly-block bootstrap intervals with 500 requested replicates; these intervals reflect time dependence better than an IID bootstrap but do not account for trying multiple models/features on the same development year. Accuracy is shown but is not a useful selection criterion under this imbalance. `Recall@5%` is recall at the training-calibrated nominal 5% false-alarm operating point; observed outer-fold FPR may differ materially from 5%.

### Aggregate feature set

| Method | ROC-AUC (95% CI) | AP (95% CI) | Acc / Bal. Acc. | Precision / Recall / F1 | FPR / Recall@5% |
|---|---|---|---|---|---|
| Pressure-drop rule, 3d | 0.722 (0.596–0.845) | 0.176 (0.097–0.396) | 0.871 / 0.518 | 0.182 / 0.074 / 0.105 | 0.038 / 0.074 |
| Inflow-rise rule, 3d | 0.694 (0.559–0.830) | 0.169 (0.085–0.379) | 0.871 / 0.518 | 0.182 / 0.074 / 0.105 | 0.038 / 0.074 |
| Inflow-shift rule | 0.638 (0.379–0.858) | 0.212 (0.086–0.421) | 0.886 / 0.494 | 0 / 0 / 0 | 0.013 / 0 |
| Pressure-shift rule | 0.613 (0.366–0.838) | 0.190 (0.076–0.384) | 0.890 / 0.496 | 0 / 0 / 0 | 0.008 / 0 |
| Logistic Regression | 0.531 (0.375–0.719) | 0.117 (0.061–0.209) | 0.741 / 0.512 | 0.113 / 0.222 / 0.150 | 0.199 / 0.222 |
| Random Forest | 0.615 (0.468–0.771) | 0.139 (0.077–0.233) | 0.871 / 0.518 | 0.182 / 0.074 / 0.105 | 0.038 / 0.074 |
| Gradient Boosting | 0.470 (0.340–0.622) | 0.101 (0.058–0.173) | 0.821 / 0.507 | 0.115 / 0.111 / 0.113 | 0.097 / 0.111 |
| HistGradientBoosting | 0.543 (0.407–0.711) | 0.117 (0.064–0.218) | 0.852 / 0.507 | 0.125 / 0.074 / 0.093 | 0.059 / 0.074 |
| XGBoost | 0.558 (0.436–0.709) | 0.114 (0.066–0.186) | 0.840 / 0.501 | 0.105 / 0.074 / 0.087 | 0.072 / 0.074 |
| Isolation Forest | 0.580 (0.433–0.736) | 0.134 (0.061–0.312) | 0.897 / 0.500 | 0 / 0 / 0 | 0 / 0 |

### Sensor-level feature set

| Method | ROC-AUC (95% CI) | AP (95% CI) | Acc / Bal. Acc. | Precision / Recall / F1 | FPR / Recall@5% |
|---|---|---|---|---|---|
| Pressure-drop rule, 3d | 0.722 (0.596–0.845) | 0.176 (0.097–0.396) | 0.871 / 0.518 | 0.182 / 0.074 / 0.105 | 0.038 / 0.074 |
| Inflow-rise rule, 3d | 0.694 (0.559–0.830) | 0.169 (0.085–0.379) | 0.871 / 0.518 | 0.182 / 0.074 / 0.105 | 0.038 / 0.074 |
| Inflow-shift rule | 0.638 (0.379–0.858) | 0.212 (0.086–0.421) | 0.886 / 0.494 | 0 / 0 / 0 | 0.013 / 0 |
| Pressure-shift rule | 0.613 (0.366–0.838) | 0.190 (0.076–0.384) | 0.890 / 0.496 | 0 / 0 / 0 | 0.008 / 0 |
| Logistic Regression | 0.416 (0.271–0.576) | 0.084 (0.045–0.149) | 0.897 / 0.500 | 0 / 0 / 0 | 0 / 0 |
| Random Forest | 0.547 (0.361–0.773) | 0.175 (0.089–0.333) | 0.863 / 0.514 | 0.154 / 0.074 / 0.100 | 0.047 / 0.074 |
| Gradient Boosting | 0.562 (0.378–0.779) | 0.147 (0.075–0.324) | 0.878 / 0.489 | 0 / 0 / 0 | 0.021 / 0 |
| HistGradientBoosting | 0.580 (0.427–0.756) | 0.163 (0.080–0.369) | 0.844 / 0.552 | 0.208 / 0.185 / 0.196 | 0.081 / 0.185 |
| XGBoost | 0.572 (0.404–0.780) | 0.146 (0.076–0.299) | 0.863 / 0.530 | 0.200 / 0.111 / 0.143 | 0.051 / 0.111 |
| Isolation Forest | 0.593 (0.469–0.732) | 0.131 (0.061–0.342) | 0.897 / 0.500 | 0 / 0 / 0 | 0 / 0 |

LightGBM and CatBoost were not installed and were not evaluated. No dependencies were installed for this run.

## Findings, errors, and comparison

The best ML ranking result by ROC-AUC was sensor-level HistGradientBoosting (0.580, CI 0.427–0.756); its AP was 0.163 (0.080–0.369). The highest ML AP was sensor-level Random Forest at 0.175 (0.089–0.333), with ROC-AUC 0.547. The simple three-day pressure-drop rule achieved higher ROC-AUC (0.722) and essentially the same AP (0.176). Inflow-shift's AP was 0.212 but its calibrated operating point caught none of the 27 scored positive days. Broad overlapping intervals and only 27 scored positive days make rankings unstable. Thus no ML model demonstrated reliable improvement over the historic rules.

At its selected operating threshold, sensor-level HistGradientBoosting had confusion matrix `[[217, 19], [22, 5]]`: 5/27 positive days caught, 19 false-alarm days, and 22 misses; observed FPR was 8.1%, above its nominal target. Sensor-level Random Forest had `[[225, 11], [25, 2]]`, catching 2/27 with 11 false alarms. Aggregate Logistic Regression caught 6/27 but made 47 false alarms (19.9% FPR). The high accuracy of methods predicting no leaks (89.7%) reflects the 10.3% scored positive prevalence, not useful detection.

Random Forest's aggregate importance summaries repeatedly included three-day mean/max pressure and engineered flow/pressure CUSUM summaries. Sensor-level summaries included `p227` positive CUSUM, `PUMP_1` temporal change, and several pressure-channel night-spread/CUSUM features. These are model-dependent fold importance summaries, not causal evidence; correlated channels, fold selection instability, and the small number of events prevent interpreting them as stable leak signatures.

False negatives span multiple event windows/months: the thresholded sensor-level HistGradientBoosting missed 22 positive days, mostly in May–July and October; the sensor-level Random Forest missed 25. False positives cluster in several months (for example sensor HistGradientBoosting had false alarms in April, May, July, October, and December), consistent with temporal regime variation. Daily labels around an onset do not identify persistence/repair timing, and repair or operating changes can resemble leak signals.

An earlier BattLeDIM report described 2018 blocked-CV AUC around 0.69–0.72 and AP around 0.20–0.25 for earlier ML configurations. This result is **not directly comparable**: its split/scoring protocol and evaluated rows differ, and the new nested forward-CV is stricter and its model/feature choices remain development on 2018. The previously examined 2019 second-look result (AUC near 0.50) remains unchanged and was not loaded or used here. Neither 2018 CV improvement nor feature engineering guarantees 2019 or real-network generalization.

## Environment and artifacts

- Research interpreter: Python 3.12.10; NumPy 2.5.4, pandas 3.1.1, scikit-learn 1.9.1, XGBoost 3.4.1.
- LightGBM/CatBoost absent. No package installation or upgrade was performed.
- Run date: 2026-11-30 (local project date).
- Full machine-readable output: `dataset/public/battledim_runs/advanced-2018-cv-001/battledim_2018_forward_cv.json`.
- Captured command output and process result: `backend/test-results/battledim_2018_advanced_cv.log` (benchmark process exit code 0).
- The JSON records four outer folds, 3-fold inner CV, seven-day purge, 500 weekly-block bootstrap replicates, and no 2019 loading. The runner saves result metrics only; it does not fit a final all-data deployable model or create model weights.

Reproduce from `backend/` with the existing research environment:

```powershell
.\.venv-detection\Scripts\python.exe -m ai.leakage.cv_benchmark `
  --data ..\dataset\private_staging\battledim_2018 `
  --out ..\dataset\public\battledim_runs\advanced-2018-cv-002
```

Use a new output directory; the runner refuses to overwrite an existing run. This repeats development CV and must not be presented as independent confirmation.

## Recommendation and status

**Not suitable for further application validation or approval.** Keep the current inspection flow prediction-free. The 2018-only results are useful as a reproducible negative/weak-signal research finding and as a baseline for further feature diagnosis, but are not evidence of a useful operational detector. The earlier simulated BattLeDIM findings (near-chance 2019 second-look) and weak within-area KIOS result remain the context; this run does not overturn them.

Next scientific work should inspect event-level signal and sensor behavior on 2018 only, freeze any justified feature/model choices, and then seek an untouched independent network/time period for validation. Do not tune against the already examined 2019 results. A real utility deployment claim would require independent real-network SCADA and operational review.
