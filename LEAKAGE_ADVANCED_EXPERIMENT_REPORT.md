# Leakage Detection Research Pipeline Audit and Improvement

**Status:** feature and evaluation infrastructure added; **no new real-data model was trained or evaluated**. No new model is approved or connected to the application.

## Scope and source audit

The repository has a BattLeDIM experiment script, 2018/2019 leak-label tables, prior JSON/Markdown experiment artifacts, diagnostics, and an XGBoost/Random Forest pipeline. It also has a KIOS comparison script and prior report artifacts. The sewer-CCTV detector is not evidence for water-network leakage and was not used.

The required raw benchmark data are not present in the current workspace:

- BattLeDIM's original 2018 SCADA pressure, demand, flow, and level files were not found. Only the small leak-label tables and previous run artifacts are present under the research pipeline.
- No KIOS raw leakage-repair data were found under `dataset/`. In addition, the referenced `backend/ai/leakage/experiment.py` module is absent, while `kios_model_comparison.py` imports it. The KIOS comparison therefore is not reproducible from the current source tree as-is.
- The existing result artifacts and reports were inspected as historical evidence. They were not overwritten, re-run, or used as training inputs.

No dataset files, labels, prior experiment results, model registry entries, or application database records were changed.

## BattLeDIM source restore check (2026-11-30)

The new runner expects exactly these original 2018 CSV files in the directory passed to `--data`:

| Required file | Zenodo record MD5 | SHA-256 recorded by the previous experiment registry* |
|---|---|---|
| `2018_SCADA_Pressures.csv` | `d389d8541350c19ff0bfc6b80f246d35` | `7782d890a7195699be94ddc01cba392da7ca285908afff619065a9616e04dcae` |
| `2018_SCADA_Demands.csv` | `8803afcb1da2428de169237be3d911fb` | `713d9f03ff94128f44c7d8036a032cc1d7eebcbbc94fda9def2bbc3efc047dd5` |
| `2018_SCADA_Flows.csv` | `d0602c06946b46287e956f007e4264ee` | `7f7e8625c9d92b083ee079a54cffb9ef803876de1e35017c1da0455968daf3ff` |
| `2018_SCADA_Levels.csv` | `92a512d6749ddf66fd6d99f2bdde6cc4` | `a1fc5f0229448a620b6220f4d079b3162a255b3070acdce448608fbfc760903c` |

The required 2018 leak scenario labels are already stored in `backend/ai/leakage/data/battledim_leaks_2018.csv`; they are copied from the organizers' KIOS BattLeDIM generator configuration, as documented in that file (local SHA-256 `9cf634b209f20176f7af375abe399cbaa44d40da3cca446d791bf82ec96156f7`). The new benchmark does not require `2018_Leakages.csv`, the 2018 workbook, or any 2019 file. No raw SCADA files, source manifest, Zenodo `README.txt`, or local archive were found in the repository, accessible user-profile folders, Downloads, `C:\tmp`, `C:\Drivers`, or `C:\Users\Public`. Some protected system directories (`C:\ProgramData`, `C:\PerfLogs`, `C:\Recovery`, and `C:\OneDriveTemp`) denied recursive listing, so their contents remain unknown. The newly checked private staging directory `dataset/private_staging/battledim_2018/` is empty.

The [official Zenodo BattLeDIM record](https://zenodo.org/records/4017659) lists the four CSVs, their MD5 checksums, and CC BY 4.0. The [official BattLeDIM data page](https://battledim.ucy.ac.cy/?page_id=33) describes the historical 2018 SCADA period and sensor types. Download only the four named 2018 CSVs from the Zenodo record into `dataset/private_staging/battledim_2018/`; cite Vrachimis et al. and the dataset DOI in any subsequent report. Do not download the 2019 evaluation files for model development. Once present, verify the published MD5 and compare the computed SHA-256 to the prior experiment registry values in the table before running the 2018-only benchmark. The registry hashes are historical expectations, not independently verified in this restore attempt.

An automated download attempt to the official Zenodo URLs was blocked by the local network (`curl` could not connect to `zenodo.org`). It stopped at the first file. No complete data file was created, no retry was made, and no benchmark was run. Therefore no 2018 feature/model results, feature importance, CV metrics, or candidate recommendation can be added yet. The new benchmark remains blocked until the four source files are obtained and hash-verified.

## Previous results (historical; not rerun)

| Dataset/protocol | Previously reported result | Interpretation |
|---|---:|---|
| BattLeDIM, 2018 train / 2019 second-look | Best listed 2019 ROC-AUC about 0.514; AP about 0.177 at base rate 0.156 | No demonstrated discrimination beyond chance; intervals include chance. These results are not a fresh evaluation. |
| KIOS Cyprus, pooled area-days | Prior comparison ROC-AUC about 0.739-0.745; AP about 0.511-0.526 | Pooled performance includes strong area prevalence differences. |
| KIOS Cyprus, mean within-area AUC | About 0.589-0.627 | Weak timing skill, varies by area; not evidence of transfer to another network. |

These historical metrics are not directly comparable to a future 2018-only nested forward-CV run. The 2019 BattLeDIM results are explicitly a second-look evaluation because they have already been examined. No changes were made to either test set or historical result files.

## Implemented feature improvements

`backend/ai/leakage/advanced_features.py` now builds daily features from trailing, same-time-of-week residuals for each pressure and flow sensor:

- Night-window median and dispersion.
- Trailing 3-day mean, 7-day standard deviation, and 7-day median.
- Deviation and robust z-score against the prior 28 days' median and MAD.
- Positive and negative one-sided CUSUM over the causally standardized residual.
- 3-day versus previous 14-day change-point-style contrast.
- Compact per-channel cross-sensor summaries (median, 90th percentile, and maximum absolute anomaly).
- Optional 28-day sensor correlations, emitted only when actual adjacent-sensor metadata is supplied.

No spatial/topological relationships are fabricated. BattLeDIM data in this workspace provide no verified adjacency mapping, so spatial correlation features remain unavailable. Per-sensor flow features use the `Flows` readings; no AMR demand or tank-level sensor topology is inferred.

The feature function is called by the existing BattLeDIM daily feature builder while preserving its original aggregate columns. The new runner can compare the compact aggregate features against the larger sensor-level ablation.

The existing `join_years` gap repair used forward-fill followed by backward-fill. Backward-fill can copy future readings into earlier timestamps. It was removed: short gaps are forward-filled only; leading gaps that cannot be repaired causally now stop the run with an error.

## Validation and model-comparison improvements

`backend/ai/leakage/cv_benchmark.py` is a separate BattLeDIM 2018-only runner. It reads only the 2018 SCADA files and 2018 leak labels; it never opens 2019. It evaluates the following families with fixed, documented baseline configurations:

- Logistic Regression.
- Random Forest.
- Gradient Boosting.
- HistGradientBoosting.
- XGBoost, when already installed.
- LightGBM and CatBoost, only when already installed.
- Isolation Forest, fitted only on clean rows in each training fold.
- Four historical untrained BattLeDIM rules (pressure drop, inflow rise, pressure shift, and inflow shift) as same-fold comparators.

Class weighting or training-fold sample weights handle imbalance. There is no resampling. Imputation, feature selection, and weights are fitted inside training folds. Constant features are removed using the current training partition only. The supervised candidates compare aggregate and sensor-level features.

The new CV is expanding-window/forward-chaining. Each outer test block is later than its training block, with a seven-day purge to separate the 3-day label horizon and short temporal dependence. For each outer fold, a nominal 5% false-alarm threshold is calibrated from clean inner forward-CV scores within that outer training period. Thus threshold selection does not inspect the outer fold. Metrics include ROC-AUC, average precision (PR-AUC), accuracy, balanced accuracy, precision, recall, F1, confusion matrix, observed false-positive rate, recall at the predefined false-alarm rate, monthly false-positive/negative counts, weekly block-bootstrap intervals, and fold-level feature importance summaries.

The new runner writes a fresh JSON result path, refuses to overwrite an existing JSON report, saves no fitted model, and does not touch the application model registry. Optional dependency availability in the existing research environment is XGBoost present, LightGBM absent, CatBoost absent. No dependency was installed or upgraded.

## Verification performed

- Four focused feature/evaluation assertions passed: future perturbations do not change earlier features; optional sensor correlations require explicit neighbor metadata; forward folds are chronological and purged; training-fold weights and metric calculations are valid.
- Nested-CV code smoke test passed for Logistic Regression, Random Forest, Gradient Boosting, HistGradientBoosting, XGBoost, and Isolation Forest using an in-memory synthetic fixture only. This is a software smoke test, not a dataset result and no such metrics are reported.
- The existing BattLeDIM synthetic end-to-end smoke test passed in a temporary directory. The remaining existing BattLeDIM helper tests passed by direct invocation in the research virtualenv. Pytest is not installed in that environment, so those were not reported as a pytest run.
- Python compilation of the leakage package and focused test module passed.
- The normal backend virtualenv has pytest but no pandas/scikit-learn; the research tests are skipped there by optional dependency guards. No full backend suite was rerun for this research-only change.
- No actual BattLeDIM/KIOS training command was run because required raw data is missing. No PostgreSQL, application inference, or model-approval state was accessed or changed.

## Reproducible command when the data are available

From `backend/`, provide an authorized local copy of BattLeDIM 2018 SCADA CSVs:

```powershell
.\.venv-detection\Scripts\python.exe -m ai.leakage.cv_benchmark `
  --data ..\dataset\private_staging\battledim_2018 `
  --out ..\dataset\public\battledim_runs\advanced-2018-cv-001
```

The runner refuses to overwrite an existing JSON result and does not load 2019. Treat repeated comparisons on the same 2018 folds as model development, not independent validation. Keep the existing 2019 result marked second-look and do not tune against it. A future independent network or a genuinely untouched time period is needed for a new external generalization claim.

## Recommendation and limitations

There is not enough evidence to recommend an improved detector or claim a scientifically stronger leakage model yet. The additional features and stricter nested forward-CV are ready for a reproducible 2018-only comparison, but there is no raw BattLeDIM source in this workspace to execute it. KIOS cannot be rerun until both its missing experiment module and its real data are restored. BattLeDIM is a simulated network, and KIOS covers one real Cyprus network with six areas; neither establishes performance on JalRakshak's intended networks. No candidate was integrated or approved. The application remains prediction-free for this task.

**Single most important next action:** restore the authorized BattLeDIM 2018 SCADA source files to a private local directory, verify their provenance and hashes, then run the 2018-only benchmark above. Do not use the 2019 second-look results for model selection.

## 2018 SCADA restore and advanced benchmark follow-up — 2026-11-30

The earlier restore-blocked status above is historical and has been superseded: the four source CSVs are now present in private staging, read successfully, and match both official Zenodo MD5 values and the prior registry SHA-256 values. Full integrity/alignment details, exact hashes, model metrics, confidence intervals, and error analysis are in [BATTLEDIM_2018_ADVANCED_MODEL_REPORT.md](BATTLEDIM_2018_ADVANCED_MODEL_REPORT.md).

The 2018-only nested forward-CV run completed (four outer folds, three inner folds, seven-day purge, 263 outer-scored days with 27 positives). No available ML family consistently improved on the same-fold historical rules. Sensor-level HistGradientBoosting had the best ML ROC-AUC (0.580); sensor-level Random Forest had the highest ML average precision (0.175). The pressure-drop rule had ROC-AUC 0.722 and AP 0.176. Intervals are wide and overlap; the operating thresholds generated substantial misses and/or false alarms. No model is recommended for application validation, approval, or activation.

Machine-readable run: `dataset/public/battledim_runs/advanced-2018-cv-001/battledim_2018_forward_cv.json`. Process exit code: 0. 2019 was not loaded, no old result was overwritten, and no final model weights were produced. The app remains prediction-free for this research track.
