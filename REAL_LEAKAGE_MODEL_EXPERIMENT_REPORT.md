# Real Leakage Model Experiment Report

**Status:** No new model experiment was run.  
**Reason:** None of the three requested dataset archives was acquired into this workspace, so actual file integrity, labels, null patterns, and leakage-safe groups could not be audited. Starting training from descriptive webpage metadata would be unjustified.

## Existing baseline

The frozen synthetic V5 HistGradientBoosting evaluation remains:

- Accuracy: 75.67%
- ROC-AUC: 0.613
- Precision: 0.670
- Recall: 0.253
- F1: 0.367

These metrics are from synthetic generated SCADA-like data. They are not real-world accuracy and are not combined with any dataset discussed in this report. V4, V5, and V6 artifacts and reports were preserved.

## Acquisition and training gate

The official Mendeley API connection and direct Zenodo CSV download attempts failed with `Unable to connect to the remote server`. No official dataset bytes were acquired. Training is therefore **not justified yet**. See [REAL_LEAKAGE_DATASET_AUDIT.md](REAL_LEAKAGE_DATASET_AUDIT.md) for source-level metadata and limitations.

Recommended experiment order after official files are staged and verified:

1. **Mendeley laboratory testbed:** a separate, group-held-out signal classification study using only the 280 recorded runs. Keep accelerometer, hydrophone, and dynamic-pressure modality analyses distinct initially. Group all signals from the same experimental run/configuration. Use a development/validation grouping for model/threshold choice and a locked configuration-held-out test. Report five class metrics and a binary leak-vs-no-leak secondary task, but do not call it field utility performance.
2. **Zenodo utility record:** only after examining the CSV and confirming anomaly-score generation is causal and independent of label windows. Use chronological splits by timestamp with a minimum seven-day label embargo plus feature lookback. Prefer raw measurement columns if the actual record contains them; the public README describes anomaly-score columns, not confirmed raw pressure/flow values. Treat `fault_d7` as a proximity target, not onset detection.
3. **LeakDB:** a separate scenario-grouped simulation benchmark after resolving the EUPL-1.2 versus CC BY 4.0 metadata discrepancy and confirming storage/extraction capacity. Do not pool its simulated rows with measured utility or lab testbed data.

## Reproducibility and metrics

No preprocessing pipeline, split, model, threshold, evaluation, or artifact was created in this acquisition-only stage. There are no new accuracy, balanced accuracy, precision, recall, F1, ROC-AUC, PR-AUC, confusion matrix, or false-positive results to report. The 90% accuracy target remains unverified and must not be presented as achieved.

When a source archive is acquired, preserve the source archive read-only, record the source URL/version/access date/license/archive size/SHA-256, and write source-specific preprocessing and split manifests. Keep each dataset and modality in its own experiment. Use scenario, event, inspection, or experiment groups for split isolation; fit imputers, scaling, feature selection, class weights/resampling, model choice, and threshold using training/validation only. Evaluate the test set once and report class prevalence and balanced metrics alongside accuracy.

## Changes and remaining action

Only research documentation and the project status entry were updated. No application, database, schema, dependency, dataset file, model, registry, or model-approval state was changed. An empty ignored Zenodo staging directory was created for the attempted download; no partial file remains. The next action is to acquire the Mendeley and Zenodo files from their official download pages (or restore outbound network access), then perform file-level checksums, label/group auditing, and a go/no-go review before training.
