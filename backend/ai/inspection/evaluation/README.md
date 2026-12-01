# Offline model evaluation

`metrics.py` calculates per-class classification metrics and refuses non-testing input. When record metadata is provided, it checks verified annotations and dataset version. It preserves missing classes and reports explicitly unavailable tasks/metrics.

`registry.py` stores append-only model candidate metadata and validates state transitions. Registry approval is descriptive governance state only; no registry operation configures the runtime inference adapter.

No training/evaluation dataset or candidate model is present. Detection AP/mAP needs box labels; segmentation IoU/Dice needs masks. Classification metrics are not a substitute for calibration, subgroup review, failure analysis or operational approval. See root `AI_MODEL_EVALUATION.md`.

