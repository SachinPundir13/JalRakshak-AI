# LeakDB V3 alarm-policy report

## Decision: PARTIALLY IMPROVED

The selected policy materially reduced false alarm episodes on a fresh, group-isolated cohort. It did not eliminate alarms from normal scenarios and missed one small incipient leak. This is an experimental post-processing result on a simulated benchmark, not an operational claim.

## V2 false-alarm investigation

On the previously evaluated 20-scenario V2 holdout, all 10 normal scenarios had at least one false-positive timestamp. This replay was descriptive only; none of those labels, scores, or counts selected V3 settings.

A row-threshold rule is applied to 17,520 half-hour rows (365 simulated days) per scenario. A modest row-level FPR therefore yields many chances to alarm, making "any alarm in a year" a much stricter operational burden measure than row accuracy. False scores also vary substantially by network: Net1 generated 1,094 normal FP rows versus 189 in Hanoi. Two Net1 scenarios account for 973/1,094 Net1 FP rows. This supports network/scenario score-distribution heterogeneity as a diagnostic observation; it does not identify a physical cause.

| Network | Normal scenarios with any FP | FP timestamps | Mean FP timestamps / normal scenario | Bursts | 1-step | 2-3 steps | 4+ steps | Median burst duration | Longest burst |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Net1 | 5/5 | 1,094 | 218.8 | 573 | 344 | 161 | 68 | 30 min | 420 min |
| Hanoi | 5/5 | 189 | 37.8 | 146 | 135 | 5 | 6 | 30 min | 300 min |

Per-scenario V2 normal diagnostic:

| Scenario | Network | FP timestamps | Bursts | 1 step | 2-3 steps | 4+ steps | Longest |
|---|---|---:|---:|---:|---:|---:|---:|
| Net1:399 | Net1 | 696 | 331 | 182 | 102 | 47 | 420 min |
| Net1:221 | Net1 | 277 | 165 | 108 | 40 | 17 | 210 min |
| Net1:177 | Net1 | 59 | 29 | 15 | 11 | 3 | 300 min |
| Net1:649 | Net1 | 50 | 37 | 29 | 7 | 1 | 120 min |
| Net1:863 | Net1 | 12 | 11 | 10 | 1 | 0 | 60 min |
| Hanoi:251 | Hanoi | 30 | 24 | 22 | 1 | 1 | 180 min |
| Hanoi:651 | Hanoi | 19 | 10 | 9 | 0 | 1 | 300 min |
| Hanoi:297 | Hanoi | 96 | 81 | 76 | 3 | 2 | 270 min |
| Hanoi:14 | Hanoi | 10 | 2 | 1 | 0 | 1 | 270 min |
| Hanoi:418 | Hanoi | 34 | 29 | 27 | 1 | 1 | 150 min |

Most V2 false bursts were isolated half-hour bursts (Net1 344/573; Hanoi 135/146). Nevertheless, 68 Net1 and 6 Hanoi bursts lasted at least four steps; maxima were seven hours on Net1 and five hours on Hanoi. Requiring consecutive positives directly targets isolated spikes, but persistent score excursions can survive it. Net1's mean false timestamps per normal scenario were about 5.8 times Hanoi's (218.8 vs 37.8).

## Policy selection and test integrity

The frozen scorer is V2 pooled Logistic Regression (SHA-256 `8862a76aedc2f20cb985761f879b56a7956f0221f6416ac0f046efc1fd89ae21`); no retraining or feature changes were made. 20 causal policies were compared on the 22 V1 validation scenarios only. V1 test was not loaded. The old V2 holdout above was not used for selection. The selected policy (`consecutive_3_t0.65`) was frozen `2026-12-01T05:52:24.256526+00:00`: score >= 0.65 for three consecutive rows, one-negative off transition, no smoothing/cooldown, and no backfilled alarms.

A fresh official individual-scenario test cohort was acquired and validated: 60 unique groups, 30 each from Net1 and Hanoi; 30 normal and 30 leak scenarios. Archive hashes/sizes passed; scenario IDs and fingerprints do not overlap V1/V2. `Net1:793` was preserved but excluded because event metadata reports a leak while its source labels have zero positive rows; `Net1:309` replaced it in the same stratum, without altering labels. The frozen policy was evaluated once; it exited 0. The access marker, exact log, final result and timestamps are retained under `backend/ai/leakage/experiments/leakdb_v3/`.

## Fresh cohort comparison

| Policy | Accuracy | Balanced accuracy | Precision | Recall | F1 | Row FPR | Event recall | False alarms / normal scenario | False alarms / day |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| V2 fixed row threshold 0.449 | 93.70% | 84.96% | 77.00% | 73.17% | 0.750 | 3.25% | 30/30 | 190.97 | 0.52320 |
| V3 3-consecutive threshold 0.65 | 95.94% | 85.54% | 96.15% | 71.50% | 0.820 | 0.43% | 29/30 | 5.63 | 0.01543 |

False alarm episodes/scenario and/day declined **97.05%**, while precision and F1 improved. Row recall dropped by 1.67 pp; event recall went from 30/30 to 29/30; mean delay rose from 102.0 to 333.1 minutes (median 0 to 60). Normal scenarios with at least one alarm fell from 30/30 to 17/30, but remain common.

### Network results

| Network | P | R | F1 | FPR | Event recall | False episodes / normal scenario | Episodes / simulated day | Mean delay | Median delay |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Hanoi | 94.74% | 72.33% | 0.820 | 0.68% | 14/15 (93.33%) | 6.20 | 0.01699 | 606.4 min | 60.0 min |
| Net1 | 98.06% | 70.43% | 0.820 | 0.18% | 15/15 (100.00%) | 5.07 | 0.01388 | 78.0 min | 60.0 min |

Net1 event recall was 15/15; Hanoi was 14/15. Hanoi row FPR was 0.683% compared with Net1 0.178%. Mean delay was 606 min in Hanoi versus 78 min in Net1; median delay was 60 min in both, indicating a long-delay tail.

### Abrupt/incipient and size results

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

The missed case was one of six incipient-small events. All 12 abrupt events and all incipient medium/large events were detected. Small per-stratum denominators limit interpretation.

On the 30 normal scenarios, false episode duration averaged 56.5 minutes (median 30, max 4 hours) for V3; raw V2 averaged 63.2 minutes (median 30, max 19.5 hours). V3 reduced counts much more than it reduced per-episode duration. The metric labels an episode false when it starts on a negative row; an alarm can cross the given label boundary.

## Limitations and recommended next action

This balanced, deliberately stratified cohort is not natural operational prevalence. LeakDB is simulated; this evaluation has two network topologies and 30 leak scenarios, so it does not establish real utility performance or narrow uncertainty bounds. No confidence intervals/statistical significance claims are made.

**PARTIALLY IMPROVED** is the appropriate conclusion: substantial episode reduction, but residual normal-scenario alert incidence and a missed small incipient event. Keep application prediction-free and model unapproved. Do not retune on this opened cohort. Any further policy selection needs a new independent cohort or real utility SCADA.

Reproducibility artifacts: `LEAKDB_V3_RESULTS.json`, `backend/ai/leakage/experiments/leakdb_v3/experiment_config.json`, selected policy, validation comparison, and `final_evaluation_run.log`.
