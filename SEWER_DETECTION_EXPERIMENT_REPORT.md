# Sewer-CCTV Defect Detection Experiment Report

**Date:** 2026-11-28 (Asia/Kolkata)
**Status:** DATA PREPARATION VERIFIED; MODEL `det-sewer-001` TRAINED AND EVALUATED ONCE ON THE LOCKED TEST SPLIT. **Registered as an UNAPPROVED research candidate. Not production-ready.**
**Rights basis:** owner risk-acceptance for a private, non-commercial academic experiment (see `KAGGLE_PIPELINE_DEFECT_LICENSING_AUDIT.md`). This is not legal clearance. Nothing from this experiment may be published.

## Scope and honest framing

- Source: Kaggle Pipeline Defect archive (SHA-256 `68a365ed31fc4e684edc988ccc3bd3abfed5f92863e6ad165df8d50f01229295`): sewer CCTV images, YOLO boxes, six source classes preserved: Deformation, Obstacle, Rupture, Disconnect, Misalignment, Deposition.
- This is a **separate detection experiment**. The existing MobileNetV3-Small classifier, the eight-class damage taxonomy, the prediction-free demo mode, the avatar, JalSaathi and migrations were not touched.
- The source classes are **not** relabelled as `LEAKAGE` or `PIPE_DAMAGE`. The domain is sewer CCTV, not drinking-water pipes.
- The resulting model, if trained, is an `UNAPPROVED_RESEARCH_CANDIDATE` and is not wired into application inference.

## What was built (`backend/ai/inspection/detection/`)

| File | Purpose |
|---|---|
| `prepare_split.py` | Cleans labels, builds duplicate/augmentation families, deterministic group-aware split, independent leakage gate, optional hardlinked YOLO dataset |
| `train_eval.py` | `train` (YOLOv8n, records weights source/license/SHA-256), single-use `evaluate` on the locked test split (lock file), automatic registration as unapproved |
| `backend/requirements-detection.txt`, `scripts/setup_detection_env.ps1` | Separate Python 3.12 venv with CUDA PyTorch; does not touch the app environment |
| `backend/tests/test_detection_split.py` | 5 targeted tests (split logic, leakage gate, error-summary logic with a fake model); 5 passed |

**Framework choice:** Ultralytics YOLOv8n, because the data is natively YOLO format, it trains quickly on an RTX 3050 (6 GiB) and it is the standard baseline. It is **AGPL-3.0**: acceptable for private academic work, but distributing or network-serving the code or weights carries AGPL obligations. The torchvision (BSD) detection alternative was not chosen, for speed and simplicity.

**Environment:** a separate Python 3.12 venv (`backend/.venv-detection`). The app's Python 3.14.3 environment is left alone. PyTorch publishes 3.14 wheels, but a reported CUDA-wheel failure on 3.14 and ecosystem lag make 3.12 the lower-risk choice for GPU training. The setup script tries CUDA builds in order and proceeds only if `torch.cuda.is_available()` and a GPU tensor operation succeed.

## Data preparation result (computed from the real labels and audit CSVs)

- Images used: **22,120** of 22,120; images excluded: **0**.
- Invalid label rows dropped: **3** (all `nonpositive_box_size`, matching the earlier audit exactly): `003548_1` line 1, `004209_0` line 1, `004383_2` line 3.
- Relationships merged: filename-root groups, exact SHA-256 duplicates, and perceptual-hash pairs with Hamming distance <= 4 (3,144 pairs, including exact-byte pairs).
- Result: **5,245 families** (down from 5,530 filename roots because cross-root duplicates merged); the largest family has 16 images, so there is no giant component.
- Split seed 2026, target 70/15/15 by images and by class boxes (greedy group balancing).

### Images and families per split, boxes per class

| Split | Images | Families | Deformation | Obstacle | Rupture | Disconnect | Misalignment | Deposition |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| train | 15,452 | 3,863 | 3,972 | 4,514 | 4,154 | 1,964 | 2,140 | 3,372 |
| val | 3,332 | 690 | 852 | 964 | 888 | 420 | 456 | 724 |
| test | 3,336 | 692 | 852 | 963 | 888 | 420 | 460 | 724 |

### Images containing each class

| Split | Images | Families | Deformation | Obstacle | Rupture | Disconnect | Misalignment | Deposition |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| train | 15,452 | 3,863 | 3,340 | 4,024 | 3,092 | 1,944 | 2,084 | 3,368 |
| val | 3,332 | 690 | 744 | 852 | 712 | 416 | 440 | 720 |
| test | 3,336 | 692 | 724 | 820 | 760 | 420 | 456 | 724 |

### Leakage gate

Every relationship edge was re-checked independently against the final split map: filename_group 16,590, exact_sha256 729, perceptual_hash 3,144. **Violations: 0. Gate PASSED.**

Split-file SHA-256 (the script reproduces these deterministically): `train` `bdaecc8b03c11dd35113e96304e688349a9137bce8384bd00f3775716f5df61e`, `val` `1ee6544a503b6a90a9ae8f65d726ab30138864323ba06b635951ef62878b1a80`, `test` `e71656585f77cc1277e36dd7e18ecbe1b41440a75c54950d8c6047cc8cfeae92`.

### Limitations that must accompany any result

1. Groups are **inferred** (filename roots plus duplicate signals), not authoritative video, pipe or site IDs. Different frames of the same pipe run may still sit in different splits, so val/test scores **may be optimistic**.
2. The archive has no independent test source. Its Kaggle `config.yaml` points validation at the training images and was not used.
3. Four-variant filename roots look like augmentations; the archive does not prove this.
4. 1,417 images were flagged by blur/contrast/darkness screening heuristics. They were kept and not reviewed by a human.
5. Labels are the uploader's, not reviewed by a second reviewer, and not verified through the JalRakshak annotation workflow.

## Training and test results (`det-sewer-001`)

**Run:** YOLOv8n (3.13 M parameters), 39 epochs in 2.37 hours on an NVIDIA RTX 3050 6 GB Laptop GPU, Ultralytics 8.4.220, torch 2.14.1+cu126. Early stopping fired with the best checkpoint at epoch 24. Artifact: 6.511 MB.
**Evaluation:** once, on the locked test split (3,336 images, produced by the leakage-checked group split). Evaluated at 2026-11-28.

### Overall (test)

| mAP50 | mAP50-95 | Mean precision | Mean recall |
|---:|---:|---:|---:|
| 0.599 | 0.335 | 0.644 | 0.574 |

For reference, the validation split (used to pick the checkpoint) scored mAP50 0.591 and mAP50-95 0.340, so test and validation agree closely. That does not remove the inferred-group optimism noted below.

### Per class (test)

| Class | AP50 | AP50-95 | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|
| Deformation | 0.456 | 0.168 | 0.558 | 0.432 | 0.487 |
| Obstacle | 0.518 | 0.238 | 0.608 | 0.499 | 0.548 |
| Rupture | 0.470 | 0.220 | 0.622 | 0.447 | 0.520 |
| Disconnect | 0.806 | 0.676 | 0.710 | 0.802 | 0.754 |
| Misalignment | 0.585 | 0.334 | 0.603 | 0.539 | 0.569 |
| Deposition | 0.759 | 0.370 | 0.761 | 0.727 | 0.744 |

Precision and recall here are at Ultralytics' max-F1 confidence point; AP is computed at confidence 0.001.

### Error summary at a fixed operating point (confidence >= 0.25, IoU >= 0.5)

| Class | True positives | False positives | Missed (FN) | Precision | Recall |
|---|---:|---:|---:|---:|---:|
| Deformation | 427 | 499 | 425 | 0.461 | 0.501 |
| Obstacle | 526 | 508 | 437 | 0.509 | 0.546 |
| Rupture | 417 | 384 | 471 | 0.521 | 0.470 |
| Disconnect | 347 | 158 | 73 | 0.687 | 0.826 |
| Misalignment | 269 | 244 | 191 | 0.524 | 0.585 |
| Deposition | 554 | 312 | 170 | 0.640 | 0.765 |

Most frequent wrong-class matches (ground truth -> prediction), counts of boxes:

- Deposition->Obstacle: 74
- Rupture->Deformation: 60
- Misalignment->Disconnect: 56
- Obstacle->Deposition: 54
- Disconnect->Misalignment: 45
- Deformation->Rupture: 27
- Rupture->Misalignment: 23
- Rupture->Obstacle: 9

### Confusion matrix orientation

The stored matrix has **rows = predicted class and columns = true class**, with `background` as the last row and column. It is computed at confidence 0.001, so the `background` column (false positives) is very large by design. The column sums reproduce the test-set ground-truth instance counts, which confirms this orientation.

### Speed and size

Batch-1 end-to-end latency (preprocess + inference + postprocess, Python call, GPU): mean 16.18 ms, p95 22.71 ms over 200 images. Ultralytics' batched validation speed was about 2.2 ms per image for inference alone. These are GPU numbers on a laptop RTX 3050; no CPU or edge-device latency was measured.

## Interpretation

- This is a **modest research baseline**, not a reliable inspection tool. Roughly half the objects in the weaker classes are missed or mislabelled at the 0.25 operating point.
- **Disconnect** is the strongest class (AP50 0.81) and **Deposition** is decent (AP50 0.76). **Obstacle, Rupture and Deformation** are weak (AP50 0.52 / 0.47 / 0.46).
- Confusions are visually plausible pairs: Deposition vs Obstacle, Rupture vs Deformation, Misalignment vs Disconnect.
- Disconnect AP50 fell from 0.892 (validation) to 0.806 (test), showing run-to-run and split-to-split variance on small classes.
- Nothing here is evidence about drinking-water pipes, other cities, other cameras or night/field conditions.

## What has still NOT been done

- No external-site or source-level validation, and no human review of labels or of model errors.
- No calibration of confidence thresholds, no CPU or edge benchmarking, no robustness testing, and no fairness or operational-risk review.
- No detection-aware application inference path; the application is unchanged and prediction-free.

## Run on your PC (repository root, PowerShell)

```powershell
# 1) separate GPU environment (one time)
powershell -ExecutionPolicy Bypass -File scripts\setup_detection_env.ps1

# 2) build the YOLO dataset + leakage gate (hardlinks; falls back to copying)
cd backend
.\.venv-detection\Scripts\python.exe -m ai.inspection.detection.prepare_split

# 3) train (60 epochs max, early stopping)
.\.venv-detection\Scripts\python.exe -m ai.inspection.detection.train_eval train --model-version det-sewer-001

# 4) single-use test evaluation + unapproved registration
.\.venv-detection\Scripts\python.exe -m ai.inspection.detection.train_eval evaluate --model-version det-sewer-001
```

If step 3 runs out of GPU memory, add `--batch 8`; if Windows data loading errors, add `--workers 0`. Outputs go to `dataset/private_staging/kaggle_pipeline_defect/detection_runs/` (Git-ignored). Evaluation refuses to run twice for the same model version because the test split is single-use. Steps 3 and 4 have been run once for `det-sewer-001`; the results are above.

## Decision status

Prediction-free demo mode remains in force. Production readiness is not claimed. Enabling any model in the application would require a separate detection-aware inference path, evaluation review and explicit operator approval, none of which exist.
