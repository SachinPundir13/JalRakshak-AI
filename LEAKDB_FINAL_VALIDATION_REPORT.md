# LeakDB Final Data Validation

Assessment date: 2026-11-30
Scope: read-only final data-quality review for the proposed first LeakDB baseline. No model was trained; source files, labels, split assignments, and application code were not changed.

## Decision

**GO FOR BASELINE TRAINING**, using the existing 98-group split only, retaining the provided `Labels.csv` targets unchanged, and excluding `Net1:126` and `Net1:911`. This is a go for a benchmark baseline experiment, not a claim that the labels are fully validated or that results will generalize to utility SCADA. The two excluded groups must remain out unless authoritative evidence resolves their conflicts.

## Review of disputed labels

`Labels.csv` uses one-based exported `Index` values and aligns with the 30-minute timestamp series. The event metadata stores `Leak Start` as a numeric simulation step. For both records, the metadata interval itself is represented in the label vector one index later at its start, consistent with the previously observed 0/+1 boundary ambiguity. That convention cannot explain the much earlier positive runs.

For signal context, the table below compares medians over the 48 half-hour samples immediately before and after each boundary (24 hours each). Pressure is from the metadata leak node; demand is that node's demand channel. “All-link flow sum” is the arithmetic sum of the Net1 link-flow channels and is only a descriptive diagnostic; it is not a conserved network-flow quantity. Net1:19 is a no-leak control with the same channel available. These comparisons are exploratory descriptions, not a basis for selecting model features.

| Scenario / boundary | Timestamp | Label positive runs (Index) | Pressure at leak node, before → after | Demand at leak node, before → after | Sum of link-flow channels, before → after |
|---|---|---|---:|---:|---:|
| Net1:126 first label start, 9232 | 2017-07-12 07:30 | `[9232, 14123]` | 103.29 → 62.74 | 46.8 → 50.4 | 1198.8 → 2291.4 |
| Net1:126 recorded start, 16151 | 2017-12-03 11:00 | `[16152, 17173]` is the later run | 118.80 → 68.61 | 36.0 → 36.0 | 851.4 → 2118.6 |
| Net1:911 first label start, 5764 | 2017-05-01 01:30 | `[5764, 7425]` | 109.09 → 75.97 | 36.0 → 39.6 | 1035.0 → 1539.0 |
| Net1:911 recorded start, 15353 | 2017-11-16 20:00 | `[15354, 15835]` is the later run | 110.70 → 81.70 | 36.0 → 32.4 | 995.4 → 1438.2 |

Recorded event metadata:

| Scenario | Event metadata | First positive label | Difference (label index − metadata start) | Direct metadata-interval mismatch |
|---|---|---|---:|---:|
| Net1:126 | Abrupt, node 23, diameter 0.062527 m; start 16151, end 17173 | 9232 | −6919 samples | 4893 samples |
| Net1:911 | Abrupt, node 21, diameter 0.051471 m; start 15353, end 15835 | 5764 | −9589 samples | 1663 samples |

Both label vectors contain two disjoint positive runs. The first runs begin about 144.1 days before the recorded start for Net1:126 and 199.8 days before it for Net1:911; their durations are about 101.9 and 34.6 days, respectively. These are not single-sample boundary differences. The later runs start one 30-minute sample after the recorded metadata start.

### Signal comparison and interpretation

At the early label starts, both disputed scenarios show a marked decrease in pressure at the leak node and an increase in the summed link-flow channels. At their later metadata starts, similar-direction changes are also present. For comparison, Net1:19 at the same indices has stable node pressure and summed link flows: at indices 9232 and 16151, pressure changes 106.30 → 107.19 and 120.28 → 120.60, while flow sums change 1146.6 → 1139.4 and 819.0 → 813.6. At Net1:911's first-label boundary, Net1:19 changes 112.45 → 111.17 in node-21 pressure and 959.4 → 984.6 in the flow sum; another no-leak-before-boundary comparison, Net1:13, is also stable there (112.45 → 112.64 pressure; 975.6 → 963.0 flow sum).

Other Net1 event scenarios show that the direction and magnitude of changes can be consistent with a leak-like simulated transition: examples include Net1:828 at node 23 (pressure 108.5 → 49.9; flow sum 1076.4 → 2460.6) and Net1:473 at node 21 (114.7 → 84.0; flow sum 945.0 → 1483.2). These examples do not establish the cause of either disputed interval.

**Conclusion:** a one-based/zero-based convention could explain the later +1 boundary, but cannot explain the early runs. The early runs are not at the beginning of the annual simulation, so a simple initial startup transient is not supported by their timing. The local files cannot determine whether the labels include an unrecorded second event, whether event metadata is incomplete, or whether labels are erroneous. The observed sensor changes do not settle that ambiguity. No correction or relabeling was made; both scenarios remain excluded.

## Repeated feature review

The three features listed in `feature_overlap_candidates_v1.csv` were checked directly against all 50 processed scenarios for their network. Each is the same full-length series in every scenario **and is identically zero at every timestep**:

| Network | Feature | Across-scenario result | Within-series result | Recommended treatment |
|---|---|---|---|---|
| Hanoi | `pressure__Node_1` | Same series across 50 scenarios | Constant 0 | Remove as zero-variance within each training fold |
| Net1 | `demand__Node_10` | Same series across 50 scenarios | Constant 0 | Remove as zero-variance within each training fold |
| Net1 | `pressure__Node_9` | Same series across 50 scenarios | Constant 0 | Remove as zero-variance within each training fold |

Their names refer to distinct node/property channels, not three demonstrated duplicate physical sensors. The dataset has no sensor instrumentation metadata sufficient to infer sensor identity. Since each feature is constant zero, it cannot discriminate labels; keeping it may clutter feature-importance outputs or interact awkwardly with some preprocessing, but it should not create useful model signal. Apply a deterministic zero-variance filter fit on each training fold and apply that fold's mask unchanged to its validation/test data. Do not use the global candidate CSV or held-out values to choose features. Source bundles remain unchanged.

## Existing split integrity

Read-only validation of `scenario_split_manifest_v2.csv` found 100 manifest groups: 56 train, 22 validation, 20 test, and two separately marked `manual_review` exclusions. No group key occurs in more than one partition. Among the 98 assigned groups, all 98 full-measurement fingerprints are unique and no fingerprint crosses partitions.

| Partition | Groups | Net1 / Hanoi | Normal / leak groups | Abrupt / incipient leak groups | Positive / negative rows |
|---|---:|---:|---:|---:|---:|
| Train | 56 | 27 / 29 | 32 / 24 | 10 / 14 | 82,067 / 899,053 |
| Validation | 22 | 11 / 11 | 10 / 12 | 6 / 6 | 33,622 / 351,818 |
| Test | 20 | 10 / 10 | 8 / 12 | 6 / 6 | 48,297 / 302,103 |
| Excluded for label review | 2 | 2 / 0 | 0 / 2 | 2 / 0 | 8,058 / 26,982 |

Each assigned partition contains both networks, normal groups, abrupt and incipient cases, and small/medium/large leak-diameter strata. By event-type/diameter stratum, train has 3–4 groups in each of the six strata, validation has 2 in each, and test has 2 in each; normal groups are 32, 10, and 8, respectively. Group counts are balanced for coverage, not representative of operational prevalence. Across the 98 assigned groups, 163,986 of 1,716,960 rows are positive (about 9.55%). Rows and overlapping windows must remain grouped by scenario in all model evaluation.

The split manifest is internally consistent for this baseline. Its test set is small (20 scenarios, 10 per network), so event-level metrics and confidence intervals will be uncertain. Full-matrix fingerprinting rules out exact duplicate scenario matrices in this acquired sample, not all simulator-parameter similarity or dependence between scenarios.

## Recommended baseline preprocessing and evaluation policy

1. Freeze the current manifest and keep `Net1:126` and `Net1:911` excluded.
2. Use `Labels.csv` unchanged as the timestep target. Exclude event metadata, scenario/network IDs, labels, leak location/type/diameter, and modified network files from predictors.
3. Fit any feature screening, normalization, imputation, and class weighting using training groups only; apply fitted transformations to validation/test. For the three zero channels, fit a zero-variance mask on the training fold.
4. Start with separate per-network baselines or a deliberately designed common representation; raw node/link IDs are not aligned across Net1 and Hanoi.
5. Use validation only for model/threshold choices. Evaluate the fixed test partition once after choices are frozen. Keep scenario groups indivisible.
6. For event onset/delay, define onset from the first positive timestamp in the supplied labels for included groups, and state the unresolved 0/+1 metadata boundary convention. Do not score onset against metadata until that convention is authoritatively clarified.
7. Report row metrics alongside event recall, false alarms per normal scenario, and scenario-group bootstrap uncertainty. Describe this as performance on simulated LeakDB scenarios, not real utility SCADA.

## Remaining limitations

- Two abrupt Net1 scenarios remain materially label/metadata-conflicted and are excluded.
- Other 48 leak scenarios exhibit a 0 or +1 sample start offset; the precise exporter convention is not authoritatively documented in the staged records.
- LeakDB is simulated, with only two network configurations and one benchmark-generation context.
- The scenario split has only 20 test groups; confidence intervals will be wide, especially by network and leak subtype.
- The sample is scenario-stratified rather than deployment-prevalence-representative.
- Channel IDs and units are not a shared feature schema across networks; the flow sum above is diagnostic only.

## Verification performed

- Read the three requested LeakDB readiness/acquisition reports.
- Read the two processed metadata sidecars and the corresponding raw `Labels.csv`, `Timestamps.csv`, pressure, demand, and flow series.
- Computed contiguous positive-label intervals and 24-hour pre/post medians around each label and metadata boundary; compared with same-network scenario series.
- Recomputed the three flagged feature traces directly from the processed bundles.
- Rechecked split group counts, partition overlap, full-matrix fingerprint overlap, network/class/stratum coverage, and row-label counts from the split manifest.
- No model training, data transformation, relabeling, application/database access, or test-set feature selection was performed.

## Sources reviewed

- `LEAKDB_INGESTION_REPORT.md`
- `LEAKDB_EXPANDED_ACQUISITION_REPORT.md`
- `LEAKDB_TRAINING_READINESS.md`
- `dataset/private_staging/leakdb/scenario_split_manifest_v2.csv`
- `dataset/private_staging/leakdb/processed_npz_v2/Net1_Scenario-126.metadata.json`
- `dataset/private_staging/leakdb/processed_npz_v2/Net1_Scenario-911.metadata.json`
- Corresponding staged original extracted scenario files under `dataset/private_staging/leakdb/extracted/Net1/`
- `dataset/private_staging/leakdb/feature_overlap_candidates_v1.csv`
