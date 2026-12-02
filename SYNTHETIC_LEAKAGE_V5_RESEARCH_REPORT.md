# JalRakshak AI — Synthetic leakage research v5

**Status: reproducible synthetic research experiment, not a real-network detector.** V5 improves the v4-style feature baseline on the same v5 scenarios, but held-out performance is still modest and false alarms remain frequent at the scenario level. Nothing is integrated into or activated in the application.

## Summary

V4 reached ROC-AUC 0.526, average precision (AP) 0.284, recall 0.141, and event recall 19/48 (39.6%). The audit found a weak steady-state leak signal relative to demand variation and sensor noise; v4 used independent terminal-demand variation, a fixed event time at hour 24, fixed-point iterations rather than a validated network solver, and only five of seven edge-flow sensors. Its derived flow residuals were therefore partial proxies, not complete conservation residuals. V4 also evaluated one held-out synthetic seed and did not calculate confidence intervals. Scenario grouping and validation-only threshold/model selection were sound protections against overlapping-window leakage.

V5 changes the demand process, randomizes onset, iterates the leak/head coupling, and adds causal six-hour prior-baseline features. The first six hours are excluded so baseline availability cannot reveal scenario warm-up time. The v5 paired feature ablation uses identical scenarios, scenario splits, model families, and threshold policy for v4-style window features versus the v5 features.

### Final v5-003 held-out test

The final selected model is **HistGradientBoosting with v5 causal-baseline features**, selected by validation AP only (validation AP 0.402; validation FPR 0.050 at threshold 0.63623). Test metrics use 120 unseen scenarios and 4,920 windows; test positive-window prevalence is 27.9%.

| Metric | V5 test |
|---|---:|
| Accuracy | 0.757 |
| Precision | 0.670 |
| Recall | 0.253 |
| F1 | 0.367 |
| ROC-AUC | 0.613 |
| PR-AUC / average precision | 0.506 |
| False-positive rate | 0.048 |
| Confusion matrix (`[[TN,FP],[FN,TP]]`) | `[[3376,171],[1026,347]]` |
| Event recall | 29/48 (0.604) |
| Median delay among detected events | 4.58 hours |
| Normal scenarios with ≥1 false alarm | 31/72 (43.1%) |

The 95% percentile cluster-bootstrap intervals below resample complete test scenarios (400 replicates), retaining each sampled scenario's windows. They are conditional on this fitted model and test generator; they do not include retraining uncertainty or uncertainty about whether the simulator resembles a real network.

| Metric | 95% scenario-bootstrap interval |
|---|---:|
| ROC-AUC | 0.526–0.691 |
| AP | 0.376–0.616 |
| Precision | 0.488–0.798 |
| Recall | 0.145–0.365 |
| F1 | 0.232–0.484 |
| False-positive rate | 0.030–0.074 |

### Test event results by severity and onset mode

| Synthetic stratum | Events detected | Event recall | Median delay among detected |
|---|---:|---:|---:|
| Small | 5/16 | 31.3% | 6.75 h |
| Medium | 12/16 | 75.0% | 3.63 h |
| Large | 12/16 | 75.0% | 4.75 h |
| Sudden | 12/24 | 50.0% | 5.04 h |
| Gradual | 17/24 | 70.8% | 3.92 h |

Small leaks remain the hardest category. The high repeated-window normal-scenario alarm rate makes the model operationally unsuitable despite the lower per-window FPR.

## V4 audit findings

- **Simulator:** v4 computed a seven-edge tree using Hazen-Williams head loss and an orifice discharge approximation. It is a steady-state surrogate, not a dynamic hydraulic solver. Demand was independent by terminal apart from diurnal profiles; pressure did not affect customer demand. Four coupling iterations were used without convergence checks. V4's pump disturbance was corrected to be sampled independently of leak status before its final run.
- **Events and labels:** leak onset was fixed at hour 24. Positive labels required a window to start at or after onset, so a window overlapping event onset was labelled negative. Severity classes were synthetic hole-diameter bands. Leak labels were generator truth, not independently observed events.
- **Sensors/features:** measurement noise, offsets, spikes, drift, dropout, stuck-at faults and up to two failed channels were randomized. The 5 flow sensors do not cover all 7 edges, so `FLOW_RESIDUAL_*` features are incomplete balances. V4 used per-window summaries and pressure gradients, but no explicit prior-history comparison.
- **Evaluation:** whole scenarios were separated before model fitting; overlapping windows did not cross splits. Imputation, class weights and thresholds were learned from training/validation only. Model selection used validation AP. The fixed onset and single test sample limited the strength of the conclusions; no confidence intervals were reported.

## V5 simulator and feature changes

V5 is a separate generator in `backend/ai/leakage/synthetic_scada_v5.py`; it does not replace v4. Its detailed assumptions and data semantics are in [SYNTHETIC_SCADA_V5.md](backend/ai/leakage/SYNTHETIC_SCADA_V5.md), and the exact configuration is stored with the run.

- Demand combines randomized daily peaks, shared and terminal-specific autocorrelated variation, and short pulses.
- Event onset varies from hours 16 through 24. Events can be sudden or ramp over 3–12 hours. Leak locations are selected from the tree; some scenarios contain two leaks.
- Leak flow and head are iterated up to 20 times as a bounded fixed-point approximation. Pipe length, diameter, roughness and source head vary by scenario.
- Pressure and flow channels include assumed Gaussian noise, offsets/gain error, slow drift, spikes, dropout, stuck-at and drift failures. Assumed instrument ranges are not tied to a named manufacturer or measured utility.
- Every sample has a six-hour pre-window reference using strictly earlier readings. First-six-hour warm-up windows are excluded. Added features include sensor-specific median deltas, robust standardized deviations and pressure/flow summaries. Imputation/scaling is fitted only on training data.
- Four classical models are evaluated (Logistic Regression, Random Forest, Gradient Boosting, HistGradientBoosting), along with a validation-calibrated pressure/flow rule. Deep models were not repeated: v4's CNN/LSTM results were weak and the controlled v5 question concerned causal baseline features.
- Thresholds use the validation clean-window 95th percentile. Selection uses validation AP only. Confidence intervals resample test scenarios as clusters.

## Controlled paired feature ablation

Each row below uses the same v5-generated scenarios and train/validation/test split. “V4-style” means the existing v4 per-window features applied to v5 data; it is **not** the frozen v4 experiment. Each model was retrained on each feature set with the same model family/settings and training-only preprocessing. The threshold policy was the same and independently calibrated on validation.

| Model | V4-style ROC-AUC / AP | V5-feature ROC-AUC / AP | V4-style → V5 recall | V4-style → V5 FPR |
|---|---:|---:|---:|---:|
| Logistic Regression | 0.586 / 0.433 | 0.612 / 0.462 | 0.178 → 0.205 | 0.048 → 0.052 |
| Random Forest | 0.566 / 0.469 | 0.567 / 0.467 | 0.227 → 0.229 | 0.041 → 0.054 |
| Gradient Boosting | 0.561 / 0.455 | 0.576 / 0.466 | 0.218 → 0.224 | 0.043 → 0.048 |
| HistGradientBoosting | 0.595 / 0.485 | **0.613 / 0.506** | 0.245 → 0.253 | 0.053 → 0.048 |

V5 temporal features improve ranking/AP modestly for Logistic Regression, Gradient Boosting and HistGradientBoosting on this fixed synthetic test. Random Forest changes are mixed. The selected HGB feature ablation raises event recall from 26/48 to 29/48 while reducing its per-window FPR from 0.053 to 0.048. It still misses 1,026 positive windows and 19 of 48 leak events.

The simple validation-calibrated pressure-drop/flow-rise rule achieved test ROC-AUC 0.498, AP 0.279, recall 0.050, and 0.052 FPR; 29/48 events were detected but 46/72 normal scenarios had at least one false alarm. The rule illustrates why event recall alone is insufficient.

### Comparison with frozen v4

Frozen v4's selected model had ROC-AUC 0.526, AP 0.284, recall 0.141, FPR 0.052 and event recall 19/48. Final v5 has numerically higher ROC-AUC/AP and event recall. **This is not a controlled v4-versus-v5 test:** generator physics/variability, event timing/labels, warm-up handling, test windows and positive prevalence changed. The fair controlled evidence is the paired feature ablation above, which demonstrates modest improvement within v5, not that v5 is a more accurate real-world leakage detector.

V5-002 is retained as an exploratory run but excluded from final claims: a coefficient audit showed that its initial all-missing six-hour baseline feature encoded scenario warm-up time. The corrected v5-003 discards warm-up windows. V5-001 failed at evaluation because the no-history rule emitted NaN; it produced no result artifact. Both logs are retained.

## Limitations and conclusion

- The model remains weak for small leaks and has broad uncertainty. Per-window FPR near 5% still yields a false alarm in 43% of normal scenarios over repeated windows.
- Flow residual features are incomplete because two edge flows are unobserved. The pressure/flow heuristic is not strong by itself.
- Randomized sensor/demand ranges are assumptions, not calibrated distributions. The model omits transient hydraulics, loops, control actions, pressure-dependent demand, and real instrument behavior.
- The test includes 120 simulated scenarios and 48 leak events. Scenario-cluster bootstrap intervals are broad and conditional on a single trained model and generator family.
- No real BattLeDIM/KIOS data were used in v5. Its metrics are not merged with historical real-data results. Independent real-network validation remains essential.
- V5 is not connected to FastAPI, not approved, and not registered as an application model. The prediction-free application workflow remains unchanged.

**Decision:** V5 is a better controlled research prototype for studying causal temporal features in this particular simulator. It does not meet a deployment or real-world capability bar. The result supports further validation work, not operational use.

## Reproduction and artifacts

Run from `backend/` in the existing `.venv-detection` environment. The output path must not already contain files:

```powershell
.\.venv-detection\Scripts\python.exe -m ai.leakage.synthetic_benchmark_v5 `
  --scenarios 600 --seed 20261205 `
  --out ai\leakage\experiments\synthetic-leakage-v5-004
```

Final v5-003 artifacts are in `backend/ai/leakage/experiments/synthetic-leakage-v5-003/`: generated windows (git-ignored), scenario split manifest, generation configuration, training configuration, evaluation results, selected HistGradientBoosting artifact (git-ignored), and SHA-256 inventory. Run log: `backend/test-results/synthetic-leakage-v5-003.log` (exit code 0; elapsed 3,205.33 seconds). The earlier exploratory and failed runs are preserved in v5-001/v5-002 and their logs.
