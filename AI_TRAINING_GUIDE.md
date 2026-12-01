# Local Baseline Training Guide

## Before training

Training is disabled in practice until an authorized version has enough verified examples, independent groups, source permissions, usable image quality, reviewed duplicate handling, and clean splits. Review `AI_DATASET_READINESS_REPORT.md` and run the readiness command for every class. Defaults are 100 training images, 10 validation groups, and 20 test groups per class. Thresholds are gates only, not a quality guarantee.

The current classifier requires at least two ready damage categories and `LEAKAGE`. One class cannot distinguish leakage from other imagery; do not use `UNCERTAIN` as a proxy negative class. No pretrained weights are downloaded. Supply an authorized local MobileNetV3-Small-compatible checkpoint and document its source, license and SHA-256. Use trusted checkpoint files only.

The optional vision requirements pin **PyTorch 2.14.1 with torchvision 0.29.1**. This is an official matched pair and supports the repository's CPython 3.14 environment. The baseline trainer is CPU-only, so use the official CPU wheel index from `backend/`:

```powershell
python -m pip install -r requirements-vision.txt --index-url https://download.pytorch.org/whl/cpu
python -c "import torch, torchvision; print(torch.__version__, torchvision.__version__); print('CUDA available:', torch.cuda.is_available())"
```

Do not install into the application environment until the dataset, rights, release, split, and checkpoint gates are satisfied. No install was performed for this assessment. If using a GPU or a different Python/platform, select its wheel from the [official PyTorch version matrix](https://pytorch.org/get-started/previous-versions/) and record the exact installed pair. The pinned torchvision release is compatible with PyTorch 2.14.1 according to the [torchvision release notes](https://github.com/pytorch/vision/releases).

## Training

From `backend/`, after preparing a final release manifest and confirming it passes readiness:

```powershell
python -m ai.inspection.run_experiment train `
  --manifest D:\secure\jalrakshak\releases\dept-v1\manifest.json `
  --images-root D:\secure\jalrakshak\intake `
  --output-root D:\secure\jalrakshak\experiments `
  --model-version baseline-001 `
  --pretrained-checkpoint D:\secure\weights\mobilenet-v3-small.pt `
  --pretrained-sha256 YOUR_VERIFIED_64_CHARACTER_SHA256 `
  --pretrained-source "approved source URL or record" `
  --pretrained-license "license identifier" `
  --seed 2026 --epochs 5 --batch-size 8
```

The runner is CPU-only and bounded to 1–30 epochs, batch size 1–64, 224px input. It uses train data to fit and validation macro-F1 for checkpoint selection; it does not open testing images. It freezes the MobileNet feature extractor and trains the classifier head. It writes a TorchScript artifact, training config/dependency/split hashes, validation logs, artifact digest, and candidate registry record. Existing experiment versions are not overwritten. Training output is a research candidate, not a deployed model.

## Held-out test

Only evaluate a candidate once the registry and protocol are reviewed. Obtain Super Administrator approval for testing with the controlled operator policy, then evaluate against a locked testing split using a fresh report path. The evaluator creates a lock file to prevent reusing the test report path, stores per-class precision/recall/F1, support, confusion matrix, latency, artifact size and private misclassified image IDs. Do not tune and re-evaluate against the same test set. Do not publish image IDs or paths.

```powershell
python -m ai.inspection.run_experiment approve-testing --registry D:\secure\jalrakshak\experiments\registry.jsonl --model-id MODEL_UUID --operator-policy D:\secure\jalrakshak\operator-policy.json --approval-reference "review ticket" --rationale "Protocol and locked split reviewed"
python -m ai.inspection.run_experiment evaluate --artifact D:\secure\jalrakshak\experiments\...\model.ts --artifact-sha256 MODEL_ARTIFACT_SHA256 --manifest D:\secure\jalrakshak\releases\dept-v1\manifest.json --images-root D:\secure\jalrakshak\intake --model-id MODEL_UUID --model-version baseline-001 --categories LEAKAGE,PIPE_DAMAGE --registry D:\secure\jalrakshak\experiments\registry.jsonl --report D:\secure\jalrakshak\reports\model-eval-001.json
```

The local registry's `APPROVED_FOR_TESTING` state does not enable application inference and is not production certification. Model calibration, confidence intervals, external site/device/district generalization, thresholding/abstention, subgroup fairness, failure review, field validation, human oversight, and operational approval remain separate work.

## Current phase result

No training or held-out evaluation was run in Phase 3C: there are zero authorized images and zero verified annotations, and torch/torchvision are unavailable in the verified environment. No performance figures are claimed.

## SCADA leakage-risk research (separate from image inspection)

For a BattLeDIM **2018-only** feature/model comparison, use the separate research virtual environment and the original 2018 SCADA files:

```powershell
Set-Location backend
.\.venv-detection\Scripts\python.exe -m ai.leakage.cv_benchmark `
  --data D:\secure\datasets\BattLeDIM-2018 `
  --out ..\dataset\public\battledim_runs\advanced-2018-cv-001
```

This command does not read 2019, create a model artifact, register a candidate, or approve inference. It compares Logistic Regression, Random Forest, Gradient Boosting, HistGradientBoosting, XGBoost, and Isolation Forest; LightGBM and CatBoost are included only if already installed. Class weights are computed from each training fold, feature selection/imputation are fit inside folds, and Isolation Forest sees only clean training days. Do not add oversampling before cross-validation. The runner uses nested forward-chaining folds with a seven-day purge and calibrates a nominal 5% false-alarm threshold using inner training-period OOF clean scores. Its outer-fold metrics are model-development evidence, not a final external test.

The feature block includes per-sensor night pressure and flow residuals against a trailing same-time-of-week baseline, rolling mean/std/median, prior 28-day median/MAD deviations, one-sided CUSUM, short-vs-prior-window changes, compact cross-sensor summaries, and optional trailing correlations. Correlations are emitted only if verified sensor adjacency is provided; no network topology is inferred. Source readings are never backfilled from the future. See [LEAKAGE_ADVANCED_EXPERIMENT_REPORT.md](LEAKAGE_ADVANCED_EXPERIMENT_REPORT.md) for the current audit and data blocker. The BattLeDIM 2019 file is not loaded by this runner and remains a separate previously examined second-look result.
