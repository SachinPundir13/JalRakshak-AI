# LeakDB V3 model and alarm-policy comparison

**Decision: PARTIALLY IMPROVED.** V3 keeps the frozen V2 Logistic Regression scorer and applies a validation-selected, causal episode rule. On a fresh group-isolated cohort it sharply reduces false alarm episodes, with modestly lower row recall and one missed leak event. Normal-scenario alarms remain common.

## Protocol

- Frozen scorer: `backend/ai/leakage/experiments/leakdb_v2/pooled_logisticregression.joblib`, SHA-256 `8862a76aedc2f20cb985761f879b56a7956f0221f6416ac0f046efc1fd89ae21`; no retraining.
- Policy selection used only the 22 V1 validation groups. The V1 test set was not loaded. The previously evaluated V2 holdout was used only for descriptive false-alarm diagnosis, not policy selection.
- 20 causal policies were evaluated: threshold/consecutive runs, rolling votes, trailing means/EWMA, hysteresis and cooldown. All use current/past samples only.
- Frozen policy: `consecutive_3_t0.65` - score >= 0.65 for 3 consecutive 30-minute rows; no smoothing/cooldown; deactivate after 1 negative row. The alarm starts on the third positive, never backdated.
- Final cohort: 60 verified official scenarios, 30 each from Net1/Hanoi, 30 normal and 30 leaking; scenario IDs and measurement fingerprints are disjoint from V1/V2. No test tuning.

## Validation comparison (policy selection data only)

| Validation policy | Event recall | FA/normal scenario | FA/day | P | R | F1 | Mean delay |
|---|---:|---:|---:|---:|---:|---:|---:|
| `consecutive_3_t0.65` | 12/12 | 2.20 | 0.00603 | 95.81% | 46.64% | 0.627 | 75.0 min |
| `consecutive_6_tbase` | 12/12 | 2.80 | 0.00767 | 95.21% | 46.65% | 0.626 | 225.0 min |
| `consecutive_3_t0.55` | 12/12 | 4.50 | 0.01233 | 95.22% | 46.85% | 0.628 | 72.5 min |
| `raw_t0.750` | 12/12 | 5.80 | 0.01589 | 95.10% | 47.03% | 0.629 | 17.5 min |
| `ewma_12_hysteresis_tbase` | 12/12 | 6.20 | 0.01699 | 82.69% | 49.37% | 0.618 | 95.0 min |
| `causal_mean_12_tbase` | 12/12 | 9.80 | 0.02685 | 91.03% | 48.19% | 0.630 | 147.5 min |
| `rolling_vote_6_of_12_tbase` | 12/12 | 11.10 | 0.03041 | 89.67% | 48.46% | 0.629 | 162.5 min |
| `ewma_6_hysteresis_tbase` | 12/12 | 11.20 | 0.03068 | 80.60% | 50.18% | 0.618 | 45.0 min |
| `raw_t0.650` | 12/12 | 11.40 | 0.03123 | 93.83% | 47.60% | 0.632 | 15.0 min |
| `hysteresis_on2_off3_cooldown24_tbase` | 12/12 | 16.20 | 0.04438 | 78.83% | 50.20% | 0.613 | 42.5 min |
| `consecutive_3_tbase` | 12/12 | 16.50 | 0.04521 | 92.62% | 47.32% | 0.626 | 72.5 min |
| `causal_mean_6_tbase` | 12/12 | 18.80 | 0.05151 | 89.04% | 48.53% | 0.628 | 75.0 min |
| `hysteresis_on2_off3_cooldown6_tbase` | 12/12 | 19.40 | 0.05315 | 75.67% | 50.95% | 0.609 | 42.5 min |
| `ewma_3_hysteresis_tbase` | 12/12 | 21.80 | 0.05973 | 74.61% | 51.62% | 0.610 | 15.0 min |
| `rolling_vote_3_of_5_tbase` | 12/12 | 22.90 | 0.06274 | 87.99% | 48.66% | 0.627 | 70.0 min |
| `raw_t0.550` | 12/12 | 33.50 | 0.09178 | 90.60% | 48.42% | 0.631 | 12.5 min |
| `consecutive_2_tbase` | 12/12 | 36.00 | 0.09863 | 89.77% | 47.92% | 0.625 | 42.5 min |
| `causal_mean_3_tbase` | 12/12 | 37.40 | 0.10247 | 86.63% | 48.89% | 0.625 | 40.0 min |
| `rolling_vote_2_of_3_tbase` | 12/12 | 39.60 | 0.10849 | 85.82% | 48.98% | 0.624 | 40.0 min |
| `raw_t0.449` | 12/12 | 104.90 | 0.28740 | 81.27% | 49.69% | 0.617 | 7.5 min |

The fixed V2 raw threshold baseline had 12/12 event recall and 104.90 false episodes per normal scenario. The selected policy retained 12/12 event recall and lowered false episodes to 2.20 (97.9% lower); validation row recall changed -3.05 percentage points.

## Fresh test: frozen V2 raw threshold vs selected V3 policy

| Policy | Accuracy | Balanced accuracy | Precision | Recall | F1 | Row FPR | TN | FP | FN | TP |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| V2 raw row threshold 0.449 | 93.70% | 84.96% | 77.00% | 73.17% | 0.750 | 3.25% | 885,324 | 29,753 | 36,524 | 99,599 |
| V3 3-consecutive rule at 0.65 | 95.94% | 85.54% | 96.15% | 71.50% | 0.820 | 0.43% | 911,177 | 3,900 | 38,793 | 97,330 |

| Alarm/event measure | V2 raw threshold | V3 policy |
|---|---:|---:|
| Detected leak scenarios | 30/30 | 29/30 |
| Normal scenarios with any alarm | 30/30 | 17/30 |
| False episodes in normal scenarios | 5,729 | 169 |
| False episodes / normal scenario | 190.97 | 5.63 |
| False episodes / simulated day | 0.52320 | 0.01543 |
| Event recall | 100.00% | 96.67% |
| Mean / median delay among detected events | 102.0 / 0.0 min | 333.1 / 60.0 min |
| Mean / median false episode duration, pure normal scenarios | 63.2 / 30 min | 56.5 / 30 min |

False episodes/scenario and per simulated day fell by 97.05%. Precision rose 77.00% -> 96.15%; F1 rose 0.750 -> 0.820. Row recall decreased by 1.67 percentage points and event recall lost one event. Seventeen of 30 normal scenarios still alarmed.

## Network and leak-type performance

| Network | P | R | F1 | FPR | Event recall | False episodes / normal scenario | Episodes / simulated day | Mean delay | Median delay |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Hanoi | 94.74% | 72.33% | 0.820 | 0.68% | 14/15 (93.33%) | 6.20 | 0.01699 | 606.4 min | 60.0 min |
| Net1 | 98.06% | 70.43% | 0.820 | 0.18% | 15/15 (100.00%) | 5.07 | 0.01388 | 78.0 min | 60.0 min |

| Type | Scenarios | Event recall | P | R | F1 | FPR |
|---|---:|---:|---:|---:|---:|---:|
| abrupt | 12 | 12/12 (100.00%) | 94.12% | 99.57% | 0.968 | 1.97% |
| incipient | 18 | 17/18 (94.44%) | 99.07% | 54.94% | 0.707 | 0.19% |

| Leak stratum | Event detected |
|---|---:|
| abrupt_large | 4/4 |
| abrupt_medium | 4/4 |
| abrupt_small | 4/4 |
| incipient_large | 6/6 |
| incipient_medium | 6/6 |
| incipient_small | 5/6 |

Net1 detected 15/15 leak scenarios; Hanoi 14/15. The missed event was incipient-small. Abrupt events were 12/12 and incipient events 17/18. Each size-stratum count is small (4 abrupt or 6 incipient scenarios), so these are descriptive only. Hanoi mean delay is pulled upward by long-delay events (median remains 60 minutes).

## Limitations and conclusion

The cohort is deliberately stratified, not a naturally sampled operational stream; its 50% leaking-scenario share does not represent deployment prevalence. LeakDB is simulated, with two network topologies and only 30 independent leak scenarios. No confidence interval or statistical significance claim is made. Episode filtering reduces fragmented alerts but does not establish physical leak evidence or real utility performance.

**Conclusion: PARTIALLY IMPROVED.** Alarm burden improved materially while detection remained high, but not unchanged; false alarms remain in over half of normal scenarios and one small incipient event was missed. Keep this as a research result only. Do not integrate, approve, or activate it. Preserve the opened test and do not tune against it. A new independent scenario cohort or real utility SCADA is required for further evaluation.

Full artifacts: `LEAKDB_V3_RESULTS.json`, `backend/ai/leakage/experiments/leakdb_v3/LEAKDB_V3_RESULTS.json`, `experiment_config.json`, `selected_policy.json`, `validation_policy_results.json`, and `final_evaluation_run.log`.
