# LeakDB V4 model comparison

## Decision: NOT IMPROVED - retain V3

V4 was a single, limited, validation-only development run. It trained two Logistic Regression variants on the fixed V1 training groups and tested six validation threshold/episode combinations per variant. It did not read the V1 test, V2 test, or V3 fresh test measurements. No V4 test performance is claimed.

## Data and leakage safeguards

- Source split manifest: `dataset/private_staging/leakdb/scenario_split_manifest_v2.csv`, SHA-256 `db71416dffff7bae7186eab04aee527affdcd48ab77b2c011bf7433fd8a3f163`.
- Training: 56 scenario groups, 981,120 source rows, 405,367 deterministically sampled training rows. Validation: 22 separate groups and 385,440 rows.
- `Net1:126` and `Net1:911` remained excluded. Train/validation group and exact input-fingerprint overlap checks passed.
- Train-only processing: per-group row cap/sampling, zero-variance mask and scaler fit. Validation was used for model/policy selection only.
- Feature addition: six 3h/6h trailing means of existing causal pressure minimum-z, flow maximum-z, and pressure/flow anomaly co-occurrence summaries. Windows use current/past samples, reset at each scenario, and use no future values.
- Two model weight settings were tested: training-sample balanced, and a 1.5x positive-class multiplier on that balanced weight. Logistic Regression family/regularization were otherwise fixed. No architecture search.
- Development used only the allowed V1 training/validation bundles. The V3 miss analysis is separately marked post-hoc diagnosis and did not enter fitting or selection.

## V3 baseline versus best V4 candidate under false-alarm/precision constraints

V3 is the frozen V2 Logistic Regression score model with the frozen V3 consecutive-3, threshold-0.65 policy. The best V4 candidate that stayed within the predeclared validation bounds was the balanced-weight model with threshold 0.65 and two consecutive rows. A final improvement gate required at least a 1 percentage-point incipient row-recall gain; this candidate failed that gate and is not selected.

| Validation metric | V3 baseline | V4 best constrained candidate | Change |
|---|---:|---:|---:|
| Accuracy | 95.17% | 95.17% | -0.002 pp |
| Balanced accuracy | 73.22% | 73.23% | +0.008 pp |
| Precision | 95.81% | 95.73% | -0.080 pp |
| Recall | 46.64% | 46.66% | +0.021 pp |
| F1 | 0.6274 | 0.6274 | +0.0000 |
| ROC-AUC | 0.8575 | 0.8547 | -0.0028 |
| PR-AUC (average precision) | 0.6233 | 0.6168 | -0.0064 |
| Row false-positive rate | 0.19% | 0.20% | +0.004 pp |
| Event detection | 12/12 | 12/12 | unchanged |
| Incipient event recall | 6/6 | 6/6 | unchanged |
| Incipient row recall | 30.34% | 30.25% | -0.090 pp |
| False episodes / normal scenario | 2.20 | 2.70 | +22.7% |
| Mean event detection delay | 75.0 min | 67.5 min | -7.5 min |

The constrained candidate kept event recall at 12/12 but slightly reduced incipient row recall (30.34% to 30.25%) and increased false episodes from 2.20 to 2.70 per normal scenario. ROC-AUC and PR-AUC also declined. These are effectively no gains and modest regressions, not an improvement. The captured `run.log` records the initial best candidate under the looser preservation bounds (2/12 candidates). A final review then applied the explicit +1 percentage-point incipient-recall improvement gate; neither candidate passed. The final `selected_policy.json` and results therefore designate no selected V4 model. The original run log is preserved as captured.

## Network breakdown: V3 versus constrained V4

**V3 baseline**

| Network | Precision | Recall | F1 | FPR | Event recall | False alarms / normal scenario |
|---|---:|---:|---:|---:|---:|---:|
| Hanoi | 93.10% | 57.69% | 0.7124 | 0.22% | 6/6 | 0.20 |
| Net1 | 97.32% | 42.32% | 0.5899 | 0.17% | 6/6 | 4.20 |

**V4 best constrained candidate**

| Network | Precision | Recall | F1 | FPR | Event recall | False alarms / normal scenario |
|---|---:|---:|---:|---:|---:|---:|
| Hanoi | 93.67% | 57.74% | 0.7144 | 0.20% | 6/6 | 0.20 |
| Net1 | 96.87% | 42.33% | 0.5891 | 0.20% | 6/6 | 5.20 |

The network-level changes are mixed and small. Hanoi's validation false-episode count remains 1 across five normal scenarios; Net1 rises from 21 episodes across five normal scenarios (4.2/scenario) to 26 (5.2/scenario). The gain is not consistent across both networks.

## Incipient recall versus alarm burden

The highest incipient row recall among all 12 candidates was obtained by `positive_weight_1_5_threshold_0.45_consecutive_2`:

- Incipient row recall: 32.74% versus 30.34% for V3 (+2.40 pp).
- Incipient event recall remained 6/6, same as V3 validation.
- False episodes increased from 2.20 to 106.50 per normal scenario; Net1 alone reached 200.8 per normal scenario.
- Precision fell from 95.81% to 72.98%; F1 fell from 0.6274 to 0.5832.

The extra positive weighting found a recall/alarm trade-off but violated the false-alarm and precision safeguards. It is not suitable to replace V3.

## All 12 validation candidates

| Candidate policy | Incipient row recall | Incipient event recall | Overall event recall | FA / normal scenario | Precision | F1 | ROC-AUC | PR-AUC |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `balanced_threshold_0.45_consecutive_2` | 31.08% | 6/6 | 12/12 | 34.00 | 89.87% | 0.6201 | 0.8547 | 0.6168 |
| `balanced_threshold_0.45_consecutive_3` | 30.63% | 6/6 | 12/12 | 14.90 | 92.53% | 0.6229 | 0.8547 | 0.6168 |
| `balanced_threshold_0.55_consecutive_2` | 30.47% | 6/6 | 12/12 | 7.40 | 94.57% | 0.6266 | 0.8547 | 0.6168 |
| `balanced_threshold_0.55_consecutive_3` | 30.27% | 6/6 | 12/12 | 3.00 | 95.30% | 0.6266 | 0.8547 | 0.6168 |
| `balanced_threshold_0.65_consecutive_2` | 30.25% | 6/6 | 12/12 | 2.70 | 95.73% | 0.6274 | 0.8547 | 0.6168 |
| `balanced_threshold_0.65_consecutive_3` | 30.14% | 6/6 | 12/12 | 1.50 | 96.17% | 0.6272 | 0.8547 | 0.6168 |
| `positive_weight_1_5_threshold_0.45_consecutive_2` | 32.74% | 6/6 | 12/12 | 106.50 | 72.98% | 0.5832 | 0.8567 | 0.6148 |
| `positive_weight_1_5_threshold_0.45_consecutive_3` | 31.83% | 6/6 | 12/12 | 63.30 | 79.15% | 0.5962 | 0.8567 | 0.6148 |
| `positive_weight_1_5_threshold_0.55_consecutive_2` | 31.51% | 6/6 | 12/12 | 44.30 | 87.61% | 0.6169 | 0.8567 | 0.6148 |
| `positive_weight_1_5_threshold_0.55_consecutive_3` | 30.93% | 6/6 | 12/12 | 21.20 | 90.92% | 0.6206 | 0.8567 | 0.6148 |
| `positive_weight_1_5_threshold_0.65_consecutive_2` | 30.91% | 6/6 | 12/12 | 12.90 | 93.18% | 0.6256 | 0.8567 | 0.6148 |
| `positive_weight_1_5_threshold_0.65_consecutive_3` | 30.59% | 6/6 | 12/12 | 5.70 | 94.32% | 0.6254 | 0.8567 | 0.6148 |

## Decision and blockers

**V4 did not meaningfully improve incipient detection while preserving false-alarm performance. Retain V3.** The candidate with the highest constrained incipient recall was slightly worse than V3, while the recall-boosted candidate caused a severe false-alarm increase. No selected V4 artifact is designated; saved model files are exploratory candidates only.

All figures are validation metrics from six incipient and six abrupt validation scenarios, so subgroup estimates are unstable and selection can overfit. LeakDB is simulated with two network topologies. This experiment establishes neither real-utility accuracy nor external generalization. No V4 test cohort was evaluated and no existing test cohort may be reused. Further model iteration should stop; proceed to final project packaging, documentation and a clear research-demo disclosure.

## Reproduction and artifacts

- Run: `backend\.venv-detection\Scripts\python.exe backend/ai/leakage/experiments/leakdb_v4/run_experiment.py` from repository root.
- Captured run exit code: 0; log: `backend/ai/leakage/experiments/leakdb_v4/run.log`.
- Results: `LEAKDB_V4_RESULTS.json` and `backend/ai/leakage/experiments/leakdb_v4/LEAKDB_V4_RESULTS.json`.
- Scenario manifests, feature definition, model files, selected-policy decision, hashes, and missed-event diagnostics are under `backend/ai/leakage/experiments/leakdb_v4/`.
