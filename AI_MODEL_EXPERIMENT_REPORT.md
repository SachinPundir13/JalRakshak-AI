# Model Experiment Report

**Date:** 2026-11-24  
**Status:** NOT RUN

**Readiness update (2026-11-27):** No eligible dataset, approved release, image files, or pretrained checkpoint has since been established. The backend environment remains Python 3.14.3 with PyTorch and torchvision absent. The repository now pins the official CPU pair PyTorch 2.14.1 / torchvision 0.29.1 for a future install; the pair has not been installed or runtime-tested locally. Current package compatibility is documented in [AI_TRAINING_GUIDE.md](AI_TRAINING_GUIDE.md). RAM was not measurable in this update; 45.96 GiB was free on C: and an NVIDIA RTX 3050 Laptop GPU with 6 GiB VRAM was detected. Training and held-out evaluation remain **NOT RUN**, and all metrics remain **not measured**.

No locally available authorized images or verified annotations were found, so training remains blocked before model work. The configured PostgreSQL connection timed out; database-backed image/release counts are unknown. PyTorch and torchvision are not installed in the backend environment, and no locally supplied pretrained checkpoint with source, license, and matching SHA-256 is available. Environment inventory: Python 3.14.3, OpenCV and Pillow installed, 8 logical CPU threads, 23.69 GiB total / 9.33 GiB free RAM at inspection, NVIDIA RTX 3050 Laptop GPU with 6 GiB VRAM. CUDA availability cannot be tested without PyTorch.

| Evidence | Result |
|---|---|
| Dataset version | None |
| Model version/artifact | None |
| Training metrics | Not measured |
| Held-out evaluation metrics | Not measured |
| Test images opened | No |
| Model enabled in application | No |

The Phase 3C MobileNetV3-Small CPU training/evaluation runner is implemented but unexecuted. No predictions, confidence scores, or performance claims are produced by this report. A one-class classifier is blocked; the current baseline requires at least two ready categories including `LEAKAGE`. No pretrained weights or model artifact are bundled. The application inference loader now requires a matching evaluated candidate registry snapshot, testing approval record, matching artifact hash/path, model version and ordered labels; no candidate is currently approved or active. See [AI_TRAINING_GUIDE.md](AI_TRAINING_GUIDE.md) for the controlled procedure.
