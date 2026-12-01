"""Leakage-safe, group-aware split preparation for the Kaggle Pipeline Defect archive.

Source data: sewer CCTV images with YOLO boxes (6 source classes). Private, non-commercial academic
experiment under an owner risk-acceptance (see KAGGLE_PIPELINE_DEFECT_LICENSING_AUDIT.md).

Related images are merged with union-find on three signals, then whole families are assigned to a split:
  1. filename root (base + _0/_1/_2 variants, inferred augmentation family),
  2. identical SHA-256 (exact duplicates, also across filename roots),
  3. perceptual-hash candidates (Hamming distance <= --max-phash-distance).
Groups are inferred, not authoritative capture IDs: val/test results may still be optimistic.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import random
import shutil
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Iterable

SCRIPT_VERSION = "1.0.0"
CLASS_NAMES = ["Deformation", "Obstacle", "Rupture", "Disconnect", "Misalignment", "Deposition"]
SPLITS = ("train", "val", "test")
TOLERANCE = 1e-6


class UnionFind:
    def __init__(self, items: Iterable[str]):
        self.parent = {i: i for i in items}

    def find(self, x: str) -> str:
        root = x
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[x] != root:
            self.parent[x], x = root, self.parent[x]
        return root

    def union(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            # deterministic: lexicographically smaller root wins
            if rb < ra:
                ra, rb = rb, ra
            self.parent[rb] = ra


def parse_label_text(text: str, num_classes: int = len(CLASS_NAMES)):
    """Return (valid_rows, invalid_rows). A valid row is (class_id, x, y, w, h)."""
    valid, invalid = [], []
    for line_no, raw in enumerate(text.splitlines(), start=1):
        raw = raw.strip()
        if not raw:
            continue
        parts = raw.split()
        try:
            if len(parts) != 5:
                raise ValueError("field_count")
            cls = int(parts[0])
            x, y, w, h = (float(p) for p in parts[1:])
            if not 0 <= cls < num_classes:
                raise ValueError("class_out_of_range")
            if w <= 0 or h <= 0:
                raise ValueError("nonpositive_box_size")
            if x - w / 2 < -TOLERANCE or y - h / 2 < -TOLERANCE or x + w / 2 > 1 + TOLERANCE or y + h / 2 > 1 + TOLERANCE:
                raise ValueError("box_outside_image")
        except ValueError as exc:
            invalid.append((line_no, str(exc), raw))
            continue
        valid.append((cls, x, y, w, h, raw))
    return valid, invalid


def assign_splits(groups: dict[str, dict], ratios: tuple[float, float, float], seed: int) -> dict[str, str]:
    """Greedy, deterministic, multi-signal balancing of whole groups.

    groups: {group_key: {"images": [...], "vec": [n_images, box_count_class0..class5]}}
    Returns {group_key: split}.
    """
    keys = sorted(groups)
    rng = random.Random(seed)
    rng.shuffle(keys)
    keys.sort(key=lambda k: -groups[k]["vec"][0])  # stable: largest groups first
    width = len(next(iter(groups.values()))["vec"])
    totals = [sum(groups[k]["vec"][i] for k in groups) for i in range(width)]
    current = {s: [0] * width for s in SPLITS}

    def cost(split: str, vec: list[int]) -> float:
        ratio = ratios[SPLITS.index(split)]
        return sum((vec[i] / (ratio * totals[i]) - 1) ** 2 for i in range(width) if totals[i] > 0)

    assignment: dict[str, str] = {}
    for key in keys:
        vec = groups[key]["vec"]
        best, best_delta = None, None
        for split in SPLITS:
            after = [current[split][i] + vec[i] for i in range(width)]
            delta = cost(split, after) - cost(split, current[split])
            if best_delta is None or delta < best_delta - 1e-12:
                best, best_delta = split, delta
        assignment[key] = best
        current[best] = [current[best][i] + vec[i] for i in range(width)]
    return assignment


def verify_no_leakage(split_of: dict[str, str], edges: Iterable[tuple[str, str, str]]) -> dict:
    """Independently re-check every relationship edge (kind, a, b) against the final split map."""
    checked, violations = Counter(), []
    for kind, a, b in edges:
        if a not in split_of or b not in split_of:
            continue  # edge touches an excluded image
        checked[kind] += 1
        if split_of[a] != split_of[b]:
            violations.append({"kind": kind, "a": a, "b": b, "splits": [split_of[a], split_of[b]]})
    return {"edges_checked": dict(checked), "violation_count": len(violations), "violations": violations[:50]}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _read_csv(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def build(staging: Path, out: Path, seed: int, ratios: tuple[float, float, float], max_phash: int, link_mode: str) -> dict:
    audit = staging / "audit"
    inventory_path = audit / "image_inventory.csv"
    candidates_path = audit / "perceptual_duplicate_candidates.csv"
    extracted = staging / "extracted"
    for required in (inventory_path, candidates_path):
        if not required.is_file():
            raise SystemExit(f"Missing required audit file: {required}")
    config = {}
    archive_sha = None
    summary = audit / "audit_summary.txt"
    if summary.is_file():
        for line in summary.read_text(encoding="utf-8-sig").splitlines():
            if line.startswith("archive_sha256="):
                archive_sha = line.split("=", 1)[1].strip()

    inventory = _read_csv(inventory_path)
    labels: dict[str, list] = {}
    dropped_rows: list[dict] = []
    excluded: list[dict] = []
    for row in inventory:
        if row["decode_status"] != "ok":
            excluded.append({"image": row["image_path"], "reason": "decode_failed"})
            continue
        label_file = extracted / row["label_path"]
        if not label_file.is_file():
            excluded.append({"image": row["image_path"], "reason": "label_missing"})
            continue
        valid, invalid = parse_label_text(label_file.read_text(encoding="utf-8"))
        for line_no, reason, raw in invalid:
            dropped_rows.append({"image": row["image_path"], "line": line_no, "reason": reason, "raw": raw})
        if not valid:
            excluded.append({"image": row["image_path"], "reason": "no_valid_boxes_after_cleaning"})
            continue
        labels[row["image_path"]] = valid

    by_path = {r["image_path"]: r for r in inventory if r["image_path"] in labels}
    uf = UnionFind(by_path)
    edges: list[tuple[str, str, str]] = []

    by_group, by_sha = defaultdict(list), defaultdict(list)
    for path, row in by_path.items():
        by_group[row["group_id_inferred_from_filename"]].append(path)
        by_sha[row["sha256"]].append(path)
    for kind, buckets in (("filename_group", by_group), ("exact_sha256", by_sha)):
        for members in buckets.values():
            members.sort()
            for other in members[1:]:
                uf.union(members[0], other)
                edges.append((kind, members[0], other))
    phash_pairs = 0
    for row in _read_csv(candidates_path):
        if int(row["hamming_distance"]) <= max_phash and row["image_a"] in by_path and row["image_b"] in by_path:
            uf.union(row["image_a"], row["image_b"])
            edges.append(("perceptual_hash", row["image_a"], row["image_b"]))
            phash_pairs += 1

    families: dict[str, list[str]] = defaultdict(list)
    for path in by_path:
        families[uf.find(path)].append(path)
    groups = {}
    for key, members in families.items():
        counts = Counter()
        for path in members:
            counts.update(box[0] for box in labels[path])
        groups[key] = {"images": sorted(members), "vec": [len(members)] + [counts[c] for c in range(len(CLASS_NAMES))]}

    assignment = assign_splits(groups, ratios, seed)
    split_of = {path: assignment[key] for key, g in groups.items() for path in g["images"]}
    leakage = verify_no_leakage(split_of, edges)

    stats = {s: {"images": 0, "groups": 0, "boxes": Counter(), "images_with_class": Counter()} for s in SPLITS}
    for key, g in groups.items():
        stats[assignment[key]]["groups"] += 1
    for path, split in split_of.items():
        stats[split]["images"] += 1
        stats[split]["boxes"].update(b[0] for b in labels[path])
        stats[split]["images_with_class"].update({b[0] for b in labels[path]})
    sizes = sorted((len(g["images"]) for g in groups.values()), reverse=True)

    out.mkdir(parents=True, exist_ok=True)
    split_dir = out / "splits"
    split_dir.mkdir(exist_ok=True)
    split_hashes = {}
    for split in SPLITS:
        members = sorted(p for p, s in split_of.items() if s == split)
        target = split_dir / f"{split}.txt"
        target.write_text("\n".join(members) + "\n", encoding="utf-8")
        split_hashes[split] = sha256_file(target)

    materialized = False
    if link_mode != "none":
        dataset = out / "dataset"
        for split in SPLITS:
            (dataset / "images" / split).mkdir(parents=True, exist_ok=True)
            (dataset / "labels" / split).mkdir(parents=True, exist_ok=True)
        for path, split in split_of.items():
            src = extracted / path
            if not src.is_file():
                raise SystemExit(f"Image missing for materialization: {src}")
            dst = dataset / "images" / split / src.name
            if not dst.exists():
                if link_mode == "hardlink":
                    try:
                        os.link(src, dst)
                    except OSError:
                        shutil.copy2(src, dst)
                else:
                    shutil.copy2(src, dst)
            rows = "\n".join(b[5] for b in labels[path]) + "\n"
            (dataset / "labels" / split / (Path(path).stem + ".txt")).write_text(rows, encoding="utf-8")
        yaml_lines = [f"path: {dataset.resolve().as_posix()}", "train: images/train", "val: images/val", "test: images/test",
                      f"nc: {len(CLASS_NAMES)}", "names:"] + [f"  {i}: {n}" for i, n in enumerate(CLASS_NAMES)]
        (out / "data.yaml").write_text("\n".join(yaml_lines) + "\n", encoding="utf-8")
        materialized = True

    def fmt(split):
        s = stats[split]
        return {"images": s["images"], "groups": s["groups"],
                "boxes_per_class": {CLASS_NAMES[c]: s["boxes"][c] for c in range(len(CLASS_NAMES))},
                "images_with_class": {CLASS_NAMES[c]: s["images_with_class"][c] for c in range(len(CLASS_NAMES))}}

    manifest = {
        "script_version": SCRIPT_VERSION, "seed": seed, "ratios": dict(zip(SPLITS, ratios)), "max_phash_distance": max_phash,
        "source": "Kaggle Pipeline Defect Dataset (simplexitypipeline), sewer CCTV, YOLO boxes, 6 source classes",
        "archive_sha256": archive_sha, "inventory_sha256": sha256_file(inventory_path), "phash_candidates_sha256": sha256_file(candidates_path),
        "rights_status": "private non-commercial academic experiment; owner risk-acceptance; NOT legal clearance; no publication of images/labels/crops/weights",
        "group_basis": "inferred (filename root + exact SHA-256 + perceptual hash); not authoritative capture/session IDs",
        "images_total_in_inventory": len(inventory), "images_used": len(split_of), "images_excluded": excluded,
        "invalid_label_rows_dropped": dropped_rows, "phash_pairs_used": phash_pairs,
        "family_count": len(groups), "largest_families": sizes[:10], "singleton_families": sum(1 for s in sizes if s == 1),
        "splits": {s: fmt(s) for s in SPLITS}, "split_file_sha256": split_hashes, "dataset_materialized": materialized,
        "limitation": "val/test are inferred-group splits and may be optimistic; no independent source-level test set exists.",
    }
    manifest["leakage"] = leakage
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")
    (out / "leakage_report.json").write_text(json.dumps(leakage, indent=2, sort_keys=True), encoding="utf-8")
    return manifest


def main(argv=None) -> int:
    root = Path(__file__).resolve().parents[4]
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--staging", type=Path, default=root / "dataset/private_staging/kaggle_pipeline_defect")
    parser.add_argument("--out", type=Path, default=None, help="default: <staging>/detection_split")
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--ratios", type=float, nargs=3, default=(0.70, 0.15, 0.15))
    parser.add_argument("--max-phash-distance", type=int, default=4)
    parser.add_argument("--link-mode", choices=("hardlink", "copy", "none"), default="hardlink",
                        help="none = write manifest/split lists only (no images needed)")
    args = parser.parse_args(argv)
    if abs(sum(args.ratios) - 1) > 1e-6:
        raise SystemExit("ratios must sum to 1")
    out = args.out or args.staging / "detection_split"
    manifest = build(args.staging, out, args.seed, tuple(args.ratios), args.max_phash_distance, args.link_mode)
    print(json.dumps({k: manifest[k] for k in ("images_used", "family_count", "largest_families", "singleton_families", "splits", "leakage")}, indent=2))
    if manifest["leakage"]["violation_count"]:
        print("GATE FAILED: split leakage detected", file=sys.stderr)
        return 2
    print("GATE PASSED: zero cross-split leakage across all relationship edges.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
