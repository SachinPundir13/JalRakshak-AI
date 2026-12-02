# JalRakshak AI — Synthetic Leakage Detection Prototype

**Status: functional research prototype; not a real-network detector.** A reproducible synthetic SCADA generator, grouped-scenario training/evaluation pipeline, selected Gradient Boosting artifact, and offline inference adapter are implemented. The corrected final run generalizes poorly to its independent simulated scenarios and misses most leaks at the validation-calibrated operating point. It is **not suitable for application activation**. The app remains prediction-free and the real BattLeDIM/KIOS research remains separate.

## What is implemented

- `backend/ai/leakage/synthetic_scada.py`: configurable synthetic 48-hour, five-minute SCADA scenarios for a seven-edge, four-demand-zone water-network tree. Pressure is calculated by recursive mass balance and Hazen-Williams head loss; a leak uses an orifice-style discharge approximation. It generates normal periods, small/medium/large leak events, sudden and gradual onset, single/multiple leaks, random demand and pressure, pump disturbances, and independent sensor calibration/noise/spike/drift/dropout/stuck-at faults.
- `backend/ai/leakage/synthetic_benchmark.py`: scenario-stratified train/validation/test assignment before window generation/model fitting; 2-hour windows at a 1-hour stride; fold-independent feature extraction; validation-only threshold calibration; model comparison and event-delay/false-alarm evaluation; repeatable artifacts.
- `backend/ai/leakage/synthetic_inference.py`: local inference adapter for the selected research artifact. It returns a synthetic-only anomaly score, threshold decision, time, and the largest sensor deviations from synthetic clean-training references. The score is not a calibrated probability; severity is not estimated.
- `backend/ai/leakage/analyze_synthetic_validation.py`: grouped, validation-only sensor permutation analysis. Entire scenarios are permuted together to preserve within-scenario windows.
- `backend/tests/test_synthetic_leakage.py`: generator reproducibility, scenario isolation, event-label timing, physical ranges, and feature-schema tests.

No FastAPI route, database model, application model registry entry, or frontend workflow was changed. The inference adapter is not imported by FastAPI. The existing image inspection demo, authentication, dashboards, and JalSaathi avatar are unchanged.

## Simulation assumptions and dataset

Development pilots `synthetic-leakage-001` through `003` are preserved. Final run `synthetic-leakage-004` uses seed `20261203` and fixes the pump-disturbance class-conditioning issue found in v3. Each run generated 600 randomized network scenarios: 360 normal and 240 leaking scenarios, with 40 leaking scenarios in each severity × onset-mode stratum. The split is by complete scenario, not by window: 360 train, 120 validation, 120 test scenarios, with no scenario overlap. Each resulting dataset contains 28,200 windows (16,920 train, 5,640 validation, 5,640 test). The window-positive rate is 19.6%; this deliberately enriched case-control sample is not a real operational prevalence estimate. The final run contained 36 multiple-leak scenarios and 697 sensor-failure placements (maximum two failed channels per scenario).

The seven pressure channels and five flow channels cover a branched illustrative tree. Six parent-child pressure gradients and three flow-balance residuals are derived from that known synthetic topology. There is no verified real network topology in this experiment.

Each scenario randomizes network pipe lengths (120–900 m), diameters (0.12–0.36 m), roughness, supply head (36–62 m), and four terminal demands. Demand has morning/evening peaks, smooth random variation, and short pulses. Pump-source head varies smoothly; some normal scenarios receive a pump disturbance. Leak holes are 1.2–3.0 mm (`small`), 3.2–8.0 mm (`medium`), or 8.2–18.0 mm (`large`); these are generator bands, not engineering or safety grades. Events begin at hour 24 and either appear immediately or ramp linearly over 3–12 hours. About 20% of leak scenarios contain two leaks. Sensor noise and failure processes are randomized independently of labels; each channel has a 0.12 independent fault-placement chance before the cap of two failed channels per scenario.

This is a **simplified steady-state hydraulic surrogate**, not EPANET, not calibrated hydraulic simulation, and not recorded SCADA. It omits water hammer/transient wave propagation, loops, valves/control logic, tanks, real sensor transfer functions, pressure-dependent customer demand, and utility-specific operating policies. The generated labels are exact only because the simulator knows when it injects an event.

## Training and model selection

The final v4 classical models use 252 window features over 12 raw channels plus 9 derived topology signals. CNN/LSTM models use those 21 time-series channels and missingness masks. The comparison includes Random Forest, Gradient Boosting, HistGradientBoosting, XGBoost, 1D CNN, and LSTM. LightGBM and CatBoost were not installed and were not evaluated. No dependency was installed for this work.

The classic models use training-only median imputation and class weights/sample weights. CNN/LSTM use training-only channel scaling, missingness masks, positive-weighted BCE loss, fixed seeds, and early stopping on validation average precision. No oversampling is used. Each model's threshold is calibrated from validation clean-window scores at the empirical 95th percentile (nominal 5% window false-positive rate). **Model selection uses validation AP only.** Final v4 test scenarios are held out by scenario ID and were not used to select the v4 model or threshold. Model scores are not probability-calibrated.

Research environment: Python 3.12.10, NumPy 2.5.4, pandas 3.1.1, scikit-learn 1.9.1, PyTorch 2.14.1+cu126, XGBoost 3.4.1. CUDA was available on an NVIDIA GeForce RTX 3050 Laptop GPU with 6 GB VRAM. LightGBM/CatBoost were unavailable. Pilot v2 completed in 258 seconds, v3 in 288 seconds, and corrected final v4 in 211 seconds on this machine.

## Development pilot — v2 results (not the final run)

The locked v2 test contains 5,640 windows, of which 1,104 (19.6%) are positive. CNN was selected because its validation AP was the highest (0.279). The threshold was fixed from validation (0.6927). Test results:

- Accuracy: **0.795**; balanced accuracy: **0.536**.
- Precision: **0.411**; recall: **0.111**; F1: **0.174**.
- ROC-AUC: **0.575**; average precision / PR-AUC summary: **0.304** (test prevalence 0.196).
- Confusion matrix `[[TN, FP], [FN, TP]]`: **`[[4361, 175], [982, 122]]`**.
- Window false-positive rate: **0.039**.
- Event detection: **15/48 (31.3%)**; median delay **9 hours among detected events**. Windows are two hours long at a one-hour stride, so the earliest possible reported detection is after a full observation window.
- **23/72 normal test scenarios (31.9%)** had at least one false alarm across their monitoring windows. A low per-window FPR still compounds over repeated windows.

### Model comparison

All rows use the same test scenarios and the threshold calibrated on that model's validation clean windows. The selected model is determined by validation AP, not test performance.

| Model | Validation AP | Test accuracy | Test precision | Test recall | Test F1 | Test balanced accuracy | Test ROC-AUC | Test AP | Test FPR |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Random Forest | 0.230 | 0.780 | 0.281 | 0.081 | 0.125 | 0.515 | 0.520 | 0.242 | 0.050 |
| Gradient Boosting | 0.269 | 0.765 | 0.280 | 0.127 | 0.175 | 0.524 | 0.512 | 0.263 | 0.079 |
| HistGradientBoosting | 0.269 | 0.767 | 0.298 | 0.140 | 0.191 | 0.530 | 0.550 | 0.286 | 0.081 |
| XGBoost | 0.267 | 0.767 | 0.294 | 0.134 | 0.184 | 0.528 | 0.523 | 0.268 | 0.078 |
| 1D CNN — selected by validation AP | **0.279** | **0.795** | **0.411** | 0.111 | 0.174 | 0.536 | **0.575** | **0.304** | **0.039** |
| LSTM | 0.264 | 0.784 | 0.300 | 0.076 | 0.121 | 0.516 | 0.551 | 0.240 | 0.043 |

Accuracy is not a useful success measure by itself. At this threshold the selected CNN misses 982 of 1,104 positive windows. AP is above the enriched test base rate, but ROC-AUC remains weak and event-level misses/false alarms are too high for a useful detection workflow.

### Pilot v2 held-out strata for selected CNN

| Held-out subset | Positive windows | ROC-AUC | AP | Window precision | Window recall | Event recall | Median delay among detected events |
|---|---:|---:|---:|---:|---:|---:|---:|
| Small leak | 368 / 4,136 | 0.472 | 0.080 | 0.051 | 0.022 | 3/16 (18.8%) | 21 h |
| Medium leak | 368 / 4,136 | 0.562 | 0.181 | 0.208 | 0.111 | 6/16 (37.5%) | 13 h |
| Large leak | 368 / 4,136 | 0.702 | 0.296 | 0.323 | 0.198 | 6/16 (37.5%) | 7.5 h |
| Sudden | 552 / 4,512 | 0.552 | 0.138 | 0.126 | 0.042 | 7/24 (29.2%) | 18 h |
| Gradual | 552 / 4,512 | 0.600 | 0.300 | 0.388 | 0.179 | 8/24 (33.3%) | 7.5 h |

Small-leak ranking is near chance and small-leak AP is approximately its subset prevalence. Large leaks are more separable in this simulator, but event recall remains 37.5%. These strata contain only 16 events each (24 by mode); they are descriptive, not precise population estimates. No confidence intervals were calculated for this synthetic test.

## Development pilot — v3 results (superseded)

v3 used seed `20261202` and corrected the sensor-failure cap, but a later code audit found pump disturbances were applied only to normal scenarios. It is retained as a pilot, not used as final evidence.

| Model | Validation AP | Test accuracy | Test precision | Test recall | Test F1 | Test balanced accuracy | Test ROC-AUC | Test AP | Test FPR |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Random Forest | 0.287 | 0.779 | 0.305 | 0.101 | 0.151 | 0.522 | 0.510 | 0.252 | 0.056 |
| Gradient Boosting — selected on validation | **0.322** | 0.768 | 0.249 | 0.092 | 0.135 | 0.512 | 0.513 | 0.228 | 0.068 |
| HistGradientBoosting | 0.310 | 0.776 | 0.303 | 0.113 | 0.165 | 0.525 | 0.527 | 0.253 | 0.063 |
| XGBoost | 0.314 | 0.774 | 0.276 | 0.095 | 0.141 | 0.517 | 0.506 | 0.229 | 0.061 |
| 1D CNN | 0.317 | 0.780 | 0.304 | 0.097 | 0.147 | 0.521 | 0.498 | 0.236 | 0.054 |
| LSTM | 0.303 | 0.761 | 0.228 | 0.092 | 0.132 | 0.508 | 0.474 | 0.214 | 0.076 |

Pilot v3 confusion matrix `[[TN, FP], [FN, TP]]`: `[[4229, 307], [1002, 102]]`. This result is superseded by v4 below.

| Test subset | Window ROC-AUC | Window AP | Event recall | Median delay among detected events |
|---|---:|---:|---:|---:|
| Small leak (16 events) | 0.451 | 0.076 | 6/16 (37.5%) | 20 h |
| Medium leak (16 events) | 0.482 | 0.084 | 6/16 (37.5%) | 17 h |
| Large leak (16 events) | 0.574 | 0.196 | 7/16 (43.8%) | 17 h |
| Sudden (24 events) | 0.508 | 0.117 | 9/24 (37.5%) | 19 h |
| Gradual (24 events) | 0.500 | 0.187 | 10/24 (41.7%) | 18 h |

## Corrected final run — independent v4 scenario test

Pump disturbances are now drawn independently of leak status. Seed `20261203` is the fresh final scenario set. The validation-selected model is Gradient Boosting (validation AP **0.331**), with a threshold of **0.5849** calibrated to a nominal 5% validation clean-window FPR. The locked test again contains 120 unseen scenarios: 72 normal and 48 leak, with 16 events in each severity stratum and 24 in each onset mode.

| Model | Validation AP | Test accuracy | Test precision | Test recall | Test F1 | Test balanced accuracy | Test ROC-AUC | Test AP | Test FPR |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Random Forest | 0.281 | 0.779 | 0.304 | 0.100 | 0.150 | 0.522 | 0.497 | 0.246 | 0.056 |
| Gradient Boosting — selected on validation | **0.331** | **0.790** | **0.400** | 0.141 | **0.209** | **0.545** | 0.526 | **0.284** | **0.052** |
| HistGradientBoosting | 0.298 | 0.779 | 0.322 | 0.116 | 0.171 | 0.528 | 0.515 | 0.267 | 0.059 |
| XGBoost | 0.321 | 0.776 | 0.289 | 0.098 | 0.146 | 0.520 | 0.507 | 0.253 | 0.059 |
| 1D CNN | 0.247 | 0.784 | 0.345 | 0.115 | 0.173 | 0.531 | **0.537** | 0.263 | 0.053 |
| LSTM | 0.271 | 0.778 | 0.270 | 0.080 | 0.123 | 0.514 | 0.504 | 0.211 | 0.052 |

Final selected-model confusion matrix `[[TN, FP], [FN, TP]]`: **`[[4302, 234], [948, 156]]`**. Event detection: **19/48 (39.6%)**; median delay **9 hours among detected events**. **34/72 (47.2%)** normal test scenarios had at least one false alarm. Test AP 0.284 is only modestly above the 0.196 enriched base rate; ROC-AUC is 0.526 and the threshold still misses most leak windows.

| Test subset | Window ROC-AUC | Window AP | Event recall | Median delay among detected events |
|---|---:|---:|---:|---:|
| Small leak (16 events) | 0.496 | 0.105 | 5/16 (31.3%) | 9 h |
| Medium leak (16 events) | 0.498 | 0.116 | 5/16 (31.3%) | 8 h |
| Large leak (16 events) | 0.542 | 0.248 | 9/16 (56.3%) | 9 h |
| Sudden (24 events) | 0.489 | 0.136 | 9/24 (37.5%) | 19 h |
| Gradual (24 events) | 0.542 | 0.256 | 10/24 (41.7%) | 8.5 h |

The pilot and final seeds show appreciable score variation and model ranking changes; do not select a winner by looking at test scores. V4 has one locked test seed with only 48 leak events. No confidence intervals were calculated. **The high-performance objective was not met.**

### Error and feature analysis

For final v4, validation-only whole-scenario permutation ranked `Q_TRUNK` (AP decrease 0.111), `Q_SOUTH` (0.109), `Q_NORTH` (0.071), `P_B` (0.064), and `P_E` (0.039) highest. These are associations within this simulator, not causal findings. The results are in v4's `validation_sensor_importance.json`; the held-out test was not used. The v2 pilot's validation attribution is separately preserved in its run directory.

The generator's small leak flow increment is often comparable to randomized flow measurement noise and ordinary demand variation. Pressure differences also depend on randomized pipe dimensions and demand. Common pump-head movement, sensor failures, simultaneous leaks, and overlapping windows further complicate detection. Pilot-to-final metric differences are not controlled feature ablations because simulator seeds and fault realizations changed. A separate raw-channel pilot (`synthetic-leakage-001`, seed 20261130) is retained; it was examined during development and is not treated as an independent final result. Its selected LSTM test ROC-AUC/AP were 0.563/0.314, event recall 25/48, and normal-scenario false-alarm rate 31/72. Do not use these pilots to claim reliable performance.

BattLeDIM's weak real research result (best ML ROC-AUC 0.580 versus a pressure-drop rule at 0.722) remains in its separate report. Neither those results nor synthetic results are combined here. This prototype has not been validated on BattLeDIM, KIOS, or live utility streams.

## Saved files and reproduction

Final v4 artifacts are under `backend/ai/leakage/experiments/synthetic-leakage-004/`. The selected Gradient Boosting joblib pipeline and complete inputs/results are locally saved there:

- `synthetic_windows.npz` — generated windows, labels, group IDs, starts, split names (locally retained and git-ignored).
- `scenario_split_manifest.csv` — scenario class/severity/mode, simulated seed, and split.
- `generation_config.json` — all generator parameters and assumptions.
- `evaluation_results.json` — model comparison, selected model, test metrics, strata, event results, and environment.
- `validation_sensor_importance.json` — grouped, validation-only permutation analysis.
- `artifact_checksums.json` — SHA-256 and byte counts for the model, generated windows, split manifest, configuration, and result files.
- `selected_model.joblib` — selected Gradient Boosting pipeline, validation threshold, feature ordering, and synthetic clean-reference statistics (git-ignored).

Final selected-model SHA-256: `c046e7673f8ddb203af4dc7d7c1df756f06c9f830e8e0f2deb7ae5d31c079254` (143,411 bytes). Other v4 artifact hashes are in `artifact_checksums.json`.

The final result file is `evaluation_results.json`; it includes training parameters, library versions, model comparisons, thresholds, held-out metrics, event outcomes, and test strata. `validation_sensor_importance.json` contains the validation-only grouped permutation result. The final v4 run log is `backend/test-results/synthetic-leakage-004.log` (exit code 0). Earlier pilot outputs and logs remain preserved in `synthetic-leakage-001` through `synthetic-leakage-003`; v3 is superseded because pump disturbances were class-conditioned.

From `backend/` in the existing `.venv-detection` environment:

```powershell
.\.venv-detection\Scripts\python.exe -m ai.leakage.synthetic_benchmark `
  --scenarios 600 --seed 20261203 `
  --out ai\leakage\experiments\synthetic-leakage-005

.\.venv-detection\Scripts\python.exe -m ai.leakage.analyze_synthetic_validation `
  --experiment ai\leakage\experiments\synthetic-leakage-005
```

The runner refuses to write into a non-empty output directory. Same-seed reproduction yields identical scenarios and training splits, subject to library/GPU numerical differences.

An offline adapter can be exercised with `SyntheticLeakageDetector` from `ai.leakage.synthetic_inference`: pass a `(24, 12)` NumPy array ordered as `P_A`…`P_G`, `Q_TRUNK`, `Q_NORTH`, `Q_SOUTH`, `Q_NORTH_WEST`, `Q_SOUTH_EAST`, plus timezone-aware `window_end_at`. It returns `status=synthetic_research_only`, a non-calibrated anomaly score, threshold decision, no severity estimate, and sensor deviations relative to synthetic clean training windows. Inference smoke checks passed for the v4 classical model and the earlier CNN pilot.

## Verification

- Focused synthetic generator/feature tests: **3 passed** when invoked against the research environment. Pytest is not installed in `.venv-detection`, so these test functions were directly invoked with a minimal pytest import shim; they cover determinism, scenario-group split isolation, label timing, ranges, and the 252-feature schema.
- Final Python compilation: passed for the generator, benchmark, inference adapter, validation analysis, and tests.
- Offline inference smoke test on a generated held-out window: **passed**; it returned synthetic-only status, a non-calibrated score, no severity estimate, and no application activation.
- Full backend test suite: **153 passed, 5 skipped, 0 failed** (exit 0); one existing Starlette/httpx deprecation warning. The research test module is skipped in the app venv because pandas/scikit-learn are absent there; focused checks were run with the research environment instead.
- Final v4 benchmark process exit code: **0**. No database, PostgreSQL instance, application API, or migration was accessed.

## JalRakshak integration and approval

The existing FastAPI vision engine accepts complaint images, not SCADA time series. A future integration should use a separate authenticated sensor-scoring endpoint, for example `POST /api/v1/leakage/score`, with an authorized network/sensor mapping, strictly increasing timestamped readings, cadence/missingness validation, explicit model-version metadata, and jurisdiction/network authorization. The response should include a research/experimental state, score (not called probability until calibrated), observation end time, missing-sensor status, and diagnostic contributing measurements. Severity should remain `null` until independently trained and validated. Predictions must not alter complaints, assignments, or maintenance records automatically.

No API endpoint or model activation was added. Before any integration, calibrate and test with real sensor metadata and held-out real networks; measure real event recall and false alarms per network/day; validate missing-data and distribution-shift behavior; and obtain independent engineering review. This model is a demonstration of an end-to-end synthetic ML pipeline, not evidence of actual water-leakage detection capability.
