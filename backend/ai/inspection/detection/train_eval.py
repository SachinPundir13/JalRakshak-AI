"""Train, evaluate (once) and register a sewer-defect DETECTION research candidate.

Runs only inside the separate detection venv (see scripts/setup_detection_env.ps1). Uses Ultralytics YOLOv8n
(AGPL-3.0). Fine for a private academic experiment; if the model/code is ever distributed or served over a
network, AGPL obligations apply. Outputs are UNAPPROVED research candidates and are never wired into the app.
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import time
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from ai.inspection.detection.prepare_split import CLASS_NAMES, sha256_file

RIGHTS_NOTE = ("Kaggle Pipeline Defect (simplexitypipeline) used under owner risk-acceptance for a private, non-commercial "
               "academic experiment. Not legal clearance. Do not publish images, labels, crops, prediction screenshots or weights.")
STATUS = "UNAPPROVED_RESEARCH_CANDIDATE"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _write_json(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True, default=str), encoding="utf-8")


def _device(requested: str | None):
    import torch
    if requested:
        return requested
    return 0 if torch.cuda.is_available() else "cpu"


def cmd_train(a) -> int:
    import torch
    import ultralytics
    from ultralytics import YOLO

    run_root = Path(a.output_root) / a.model_version
    if run_root.exists():
        raise SystemExit(f"Refusing to overwrite existing run: {run_root}")
    run_root.parent.mkdir(parents=True, exist_ok=True)
    device = _device(a.device)
    model = YOLO(a.weights)
    weights_file = Path(getattr(model, "ckpt_path", None) or a.weights)
    if not weights_file.is_file():
        raise SystemExit(f"Cannot locate pretrained weights file to hash: {weights_file}")
    weights_info = {"file": weights_file.name, "sha256": sha256_file(weights_file), "source": a.weights_source,
                    "license": "AGPL-3.0 (Ultralytics)"}
    started = time.time()
    model.train(data=a.data, epochs=a.epochs, imgsz=a.imgsz, batch=a.batch, device=device, seed=a.seed, deterministic=True,
                project=str(run_root.parent.resolve()), name=run_root.name, exist_ok=False, patience=a.patience,
                workers=a.workers, plots=True, val=True)
    best = run_root / "weights" / "best.pt"
    if not best.is_file():
        reported = getattr(getattr(model, "trainer", None), "best", None)
        if reported and Path(reported).is_file():
            best.parent.mkdir(parents=True, exist_ok=True)
            import shutil
            shutil.copy2(reported, best)  # Ultralytics wrote elsewhere; keep a copy in the run folder
        else:
            raise SystemExit(f"Training finished but best.pt not found at {best}")
    manifest = Path(a.data).parent / "manifest.json"
    _write_json(run_root / "training_record.json", {
        "model_version": a.model_version, "created_at": _now(), "duration_seconds": round(time.time() - started, 1),
        "args": vars(a), "device": str(device), "gpu": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
        "torch": torch.__version__, "ultralytics": ultralytics.__version__, "pretrained_weights": weights_info,
        "data_yaml_sha256": sha256_file(Path(a.data)), "split_manifest_sha256": sha256_file(manifest) if manifest.is_file() else None,
        "best_artifact": str(best), "best_artifact_sha256": sha256_file(best), "rights_note": RIGHTS_NOTE,
    })
    print(f"Training complete. Best artifact: {best}")
    return 0


def _iou(a, b) -> float:
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def _gt_boxes(label_file: Path):
    boxes = []
    for line in label_file.read_text(encoding="utf-8").splitlines():
        cls, x, y, w, h = line.split()[:5]
        x, y, w, h = float(x), float(y), float(w), float(h)
        boxes.append((int(cls), (x - w / 2, y - h / 2, x + w / 2, y + h / 2)))
    return boxes


def _error_summary(model, images: list[Path], labels_dir: Path, a, device) -> dict:
    tp, fp, fn = Counter(), Counter(), Counter()
    confusions = Counter()
    for start in range(0, len(images), a.batch):
        chunk = images[start:start + a.batch]
        results = model.predict([str(p) for p in chunk], imgsz=a.imgsz, device=device, conf=a.error_conf, iou=0.7, verbose=False)
        for path, result in zip(chunk, results):
            gt = _gt_boxes(labels_dir / (path.stem + ".txt"))
            matched = set()
            preds = sorted(zip(result.boxes.conf.tolist(), result.boxes.cls.tolist(), result.boxes.xyxyn.tolist()), key=lambda t: -t[0])
            for _, pcls, pbox in preds:
                pcls = int(pcls)
                best, best_iou = None, 0.5
                for gi, (gcls, gbox) in enumerate(gt):
                    if gi in matched:
                        continue
                    iou = _iou(pbox, gbox)
                    if iou >= best_iou:
                        best, best_iou = gi, iou
                if best is None:
                    fp[CLASS_NAMES[pcls]] += 1
                elif gt[best][0] == pcls:
                    tp[CLASS_NAMES[pcls]] += 1
                    matched.add(best)
                else:
                    fp[CLASS_NAMES[pcls]] += 1
                    confusions[f"{CLASS_NAMES[gt[best][0]]}->{CLASS_NAMES[pcls]}"] += 1
            for gi, (gcls, _) in enumerate(gt):
                if gi not in matched:
                    fn[CLASS_NAMES[gcls]] += 1
    per_class = {}
    for name in CLASS_NAMES:
        t, f, m = tp[name], fp[name], fn[name]
        per_class[name] = {"tp": t, "fp": f, "fn": m, "precision": round(t / (t + f), 4) if t + f else None,
                           "recall": round(t / (t + m), 4) if t + m else None}
    return {"operating_point": f"conf>={a.error_conf}, IoU>=0.5 matching", "per_class": per_class,
            "top_class_confusions_gt_to_pred": confusions.most_common(8)}


def _latency(model, images: list[Path], a, device) -> dict:
    sample = [str(p) for p in images[:a.latency_images]]
    for p in sample[:10]:
        model.predict(p, imgsz=a.imgsz, device=device, conf=0.25, verbose=False)
    times = []
    for p in sample:
        t0 = time.perf_counter()
        model.predict(p, imgsz=a.imgsz, device=device, conf=0.25, verbose=False)
        times.append((time.perf_counter() - t0) * 1000)
    times.sort()
    return {"images_timed": len(times), "mean_ms": round(statistics.mean(times), 2),
            "p95_ms": round(times[int(0.95 * (len(times) - 1))], 2), "includes": "preprocess+inference+postprocess, batch=1",
            "device": str(device)}


def cmd_evaluate(a) -> int:
    import torch
    from ultralytics import YOLO

    run_root = Path(a.output_root) / a.model_version
    record_path = run_root / "training_record.json"
    if not record_path.is_file():
        raise SystemExit("No training_record.json: train first.")
    lock = run_root / "TEST_EVALUATION.lock"
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise SystemExit("Test split already evaluated for this model version (lock exists). The test set is single-use.")
    os.write(fd, _now().encode())
    os.close(fd)

    record = json.loads(record_path.read_text(encoding="utf-8"))
    artifact = Path(record["best_artifact"])
    if sha256_file(artifact) != record["best_artifact_sha256"]:
        raise SystemExit("Artifact hash differs from training record; aborting.")
    device = _device(a.device)
    model = YOLO(str(artifact))
    dataset_root = Path(a.data).parent / "dataset"
    images = sorted((dataset_root / "images" / "test").glob("*.jpg"))
    m = model.val(data=a.data, split="test", imgsz=a.imgsz, batch=a.batch, conf=0.001, iou=0.6, device=device, plots=True,
                  project=str(run_root.resolve()), name="test_eval", exist_ok=False, verbose=False)
    b, names = m.box, m.names
    per_class = {}
    for i, ci in enumerate(b.ap_class_index):
        p, r = float(b.p[i]), float(b.r[i])
        per_class[names[int(ci)]] = {"precision": round(p, 4), "recall": round(r, 4), "f1": round(2 * p * r / (p + r), 4) if p + r else 0.0,
                                     "ap50": round(float(b.ap50[i]), 4), "ap50_95": round(float(b.ap[i]), 4)}
    metrics = {
        "model_version": a.model_version, "evaluated_at": _now(), "split": "test", "test_images": len(images),
        "note": "Precision/recall are at Ultralytics' max-F1 confidence point; AP computed at conf 0.001.",
        "overall": {"mAP50": round(float(b.map50), 4), "mAP50_95": round(float(b.map), 4),
                    "mean_precision": round(float(b.mp), 4), "mean_recall": round(float(b.mr), 4)},
        "per_class": per_class,
        "confusion_matrix": {"labels": CLASS_NAMES + ["background"], "matrix": m.confusion_matrix.matrix.tolist()},
        "latency": _latency(model, images, a, device),
        "artifact_size_mb": round(artifact.stat().st_size / 1e6, 3),
        "error_summary": _error_summary(model, images, dataset_root / "labels" / "test", a, device),
        "limitations": ["val/test are inferred-group splits (filename roots + exact + perceptual duplicates); results may be optimistic.",
                        "Domain is sewer CCTV; no evidence about drinking-water pipe imagery.",
                        "Single dataset, single capture domain; no external-site validation."],
        "torch": torch.__version__,
    }
    _write_json(run_root / "test_metrics.json", metrics)
    entry = {"model_id": str(uuid.uuid4()), "model_version": a.model_version, "registered_at": _now(), "status": STATUS,
             "approved_for_runtime": False, "task": "object_detection", "classes": CLASS_NAMES, "artifact_path": str(artifact),
             "artifact_sha256": record["best_artifact_sha256"], "artifact_size_mb": metrics["artifact_size_mb"],
             "training_record_sha256": sha256_file(record_path), "test_metrics_sha256": sha256_file(run_root / "test_metrics.json"),
             "split_manifest_sha256": record["split_manifest_sha256"], "pretrained_weights": record["pretrained_weights"],
             "rights_note": RIGHTS_NOTE, "model_license_note": "Ultralytics YOLOv8 is AGPL-3.0."}
    with (Path(a.output_root) / "registry_detection.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, sort_keys=True) + "\n")
    print(json.dumps({"overall": metrics["overall"], "per_class": per_class, "latency": metrics["latency"]}, indent=2))
    print(f"Registered as {STATUS}. Not enabled in the application.")
    return 0


def main(argv=None) -> int:
    root = Path(__file__).resolve().parents[4]
    staging = root / "dataset/private_staging/kaggle_pipeline_defect"
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("train", "evaluate"):
        p = sub.add_parser(name)
        p.add_argument("--data", default=str(staging / "detection_split" / "data.yaml"))
        p.add_argument("--output-root", default=str(staging / "detection_runs"))
        p.add_argument("--model-version", required=True)
        p.add_argument("--imgsz", type=int, default=640)
        p.add_argument("--batch", type=int, default=16)
        p.add_argument("--device", default=None)
        if name == "train":
            p.add_argument("--weights", default="yolov8n.pt")
            p.add_argument("--weights-source", default="Ultralytics assets release (auto-download of yolov8n.pt)")
            p.add_argument("--epochs", type=int, default=60)
            p.add_argument("--patience", type=int, default=15)
            p.add_argument("--workers", type=int, default=2)
            p.add_argument("--seed", type=int, default=2026)
        else:
            p.add_argument("--latency-images", type=int, default=200)
            p.add_argument("--error-conf", type=float, default=0.25)
    args = parser.parse_args(argv)
    return cmd_train(args) if args.command == "train" else cmd_evaluate(args)


if __name__ == "__main__":
    sys.exit(main())
