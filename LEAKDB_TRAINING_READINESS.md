# LeakDB Training Readiness

Assessment date: 2026-11-30  
Decision: **CONDITIONAL GO for a first scenario-held-out baseline after excluding two label-conflicted groups. No training has been run.**

## Dataset available for an experiment

- 100 unique `(network, scenario_id)` groups acquired and normalized.
- 98 groups are included in the proposed split; `Net1:126` and `Net1:911` remain staged but are marked `excluded_label_review` because their labels contain long positive runs well before their single event metadata start.
- 50 no-leak groups; 24 abrupt and 26 incipient leak groups before those two exclusions.
- Each scenario has 17,520 half-hour observations, 2017 timestamps, labels, and pressure/flow/demand features.
- Row-level target prevalence is 172,044 / 1,752,000 = **9.82% positive**. The selected group sample is intentionally balanced at the scenario level (50 no-leak / 50 leak), not representative of deployment prevalence.
- The data are simulated hydraulic benchmark outputs, not measured utility SCADA.

## Proposed grouped split

`scenario_split_manifest_v2.csv` assigns every `(network, scenario_id)` as a whole. It also keeps identical full measurement fingerprints together; none were found across these 100 groups. The two review cases are excluded from all partitions.

| Partition | Groups | Normal groups | Single-event leak groups | Net1 / Hanoi |
|---|---:|---:|---:|---:|
| Train | 56 | 32 | 24 | 27 / 29 |
| Validation | 22 | 10 | 12 | 11 / 11 |
| Test | 20 | 8 | 12 | 10 / 10 |
| Excluded for label review | 2 | 0 | 2 | 2 / 0 |

The validation and test sets contain both networks, normal scenarios, and abrupt/incipient scenarios across the small, medium, and large diameter strata. Never split rows or overlapping time windows across partitions. Fit scaling, imputation, feature filtering, class weights/resampling, model selection, and thresholds from training/validation data only. Keep the test manifest fixed and open it once for final evaluation. Report performance separately by network and use event-level recall, false alarms per scenario, and delay in addition to row metrics.

The split is scenario-grouped, not a proof of statistical independence of all scenario-generation parameters. The 100 distinct IDs have no exact full measurement-matrix duplicates, but the sample still derives from two simulated topologies and one benchmark generator.

## Label quality gate

The provided `Labels.csv` remains the model target. Compared with recorded event starts, 26 event scenarios start at the same exported index, 22 start one index later, and two Net1 cases start thousands of steps earlier and have two disjoint positive-label runs. EPyT-Flow source uses zero-based label slicing, but a universal CSV `Index` offset was not authoritatively established. For this first experiment:

1. Exclude Net1 126 and Net1 911, as the manifest does.
2. Do not edit any labels.
3. Define event detection onset from the first timestamp whose supplied label is positive; do not use the metadata step as the evaluation target until its indexing convention is resolved.
4. Record the 0/+1 start offset mix as a data limitation and run a sensitivity check for event-level metrics if needed.

## Input and feature design constraints

- Net1 provides 35 raw channel columns; Hanoi provides 98. Node/link IDs and topology are not interchangeable, so do not concatenate raw columns into one shared model without an explicit mapping. Begin with separate models per network or a common per-scenario summary representation fit within training folds.
- Preserve pressure, flow, and demand. The demand values are simulation outputs; do not describe them as independently measured field sensors.
- Event metadata, leak type/diameter/location, scenario IDs, labels, and modified `.inp` files are audit/group/target material, never model predictors.
- Exact channel traces repeat across files; this does not create identical scenarios, but redundant channels should be identified using training folds and documented. The whole-scenario split prevents row/window leakage.
- The audit identified three columns identical through all 50 scenarios of their network: Hanoi `pressure__Node_1` (all zero), Net1 `demand__Node_10`, and Net1 `pressure__Node_9`. Recompute this duplicate-channel mask from each training fold and exclude the affected columns for that fold; do not use the full-data audit list to choose features after viewing validation/test results. The source bundles retain these columns.
- Apply imbalance handling only within training folds; the row distribution is approximately 9.8% leak-positive.

## Suitable first experiment

After retaining the two exclusions, run a modest baseline per network (for example, logistic regression and a tree ensemble) with no test tuning. Keep scenario IDs and event metadata outside `X`. Model development should compare against simple baselines and report ROC-AUC, PR-AUC, balanced accuracy, precision, recall, F1, confusion matrix, false-positive rate, event recall, detection delay, and false alarms per normal scenario. Confidence intervals should resample scenario groups rather than individual rows.

The test groups are small (10 per network), so uncertainty will be substantial. Treat results as a benchmark-mechanics demonstration, not field generalization. The two-network setup allows a separate train-Net1/test-Hanoi and reverse stress test, but those cross-topology tests have only one network on each side and cannot establish broad transfer.

## Readiness conditions and next actions

Before the first model run:

1. Have a human review the two excluded label/event conflicts and keep them excluded unless authoritative evidence resolves them.
2. Freeze `scenario_split_manifest_v2.csv` and the sensor-feature exclusion policy before fitting.
3. Add fold-local data loading and baseline evaluation around the normalized per-scenario bundles; do not alter the application prediction-free workflow.
4. Keep results under a new LeakDB experiment directory and label them simulated LeakDB results.

The adapter, processed files, manifests, and reports are not an approved model release. **No training, model approval, API activation, or production prediction has occurred.**
