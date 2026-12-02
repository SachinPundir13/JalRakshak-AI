# Kaggle Pipeline Defect Dataset: Private Archive Audit

**Audit updated:** 2026-11-28 (Asia/Kolkata)  
**Official source:** [Kaggle Pipeline Defect Dataset](https://www.kaggle.com/datasets/simplexitypipeline/pipeline-defect-dataset)  
**Research reference:** [Zhang, Qin, and Zhu, *PDS-YOLO: A Real-Time Detection Algorithm for Pipeline Defect Detection*](https://www.mdpi.com/2079-9292/14/1/208)  
**Recommendation:** Technically useful sewer CCTV detection data, but **not ready for JalRakshak model training** without rights clarification, duplicate/group cleanup, annotation review, and a compatible training/release path.

This update supersedes the earlier note that the archive transfer failed. The user supplied a complete archive downloaded manually through Kaggle; it was audited privately. No model was trained, no dataset release was approved, and no images or annotations were published.

## Download, integrity, and private storage

- Archive discovered in the requested staging directory: `dataset/private_staging/kaggle_pipeline_defect/archive.zip` (filename discovered, not assumed).
- Download/access date recorded for this audit: **2026-11-28**. User states it was downloaded through the official Kaggle website.
- Archive size: **1,289,534,485 bytes**.
- SHA-256: **`68a365ed31fc4e684edc988ccc3bd3abfed5f92863e6ad165df8d50f01229295`**.
- ZIP integrity: `zipfile.testzip()` completed with no CRC failure; 44,242 entries; 1,298,358,626 declared uncompressed bytes; no absolute, drive-rooted, or `..` archive paths were found.
- Safe extraction completed to `dataset/private_staging/kaggle_pipeline_defect/extracted/`; the directory did not exist beforehand. Extraction rejected traversal paths and symlinks and used exclusive file creation. The original archive remains present and unchanged.
- `.gitignore` contains `dataset/private_staging/`, so the archive, extraction, and audit CSVs are covered by the existing ignore rule. No Git add was performed.
- The earlier failed partial API transfer was not reused; no new download was performed for this audit.

## Actual contents

### Images and annotations

| Finding | Verified result |
|---|---:|
| Image files | **22,120** |
| Format / decoded mode | 22,120 JPEG / RGB |
| Dimensions | 31 distinct width-height pairs; minimum 320x240, maximum 875x700 |
| Most common dimensions | 720x576: 14,536; 480x360: 3,964; 640x480: 1,072; 511x383: 840 |
| Successfully decoded | 22,120 |
| Paired YOLO label files | 22,120 `.txt`, paired by identical basename |
| Missing label files | 0 |
| Empty label files | 0 |
| Valid box rows | **28,727** |
| Invalid box rows | **3**, each a zero-width or zero-height box |
| Images with at least one invalid row | 3 |

The annotation syntax is YOLO object detection: `class_id x_center y_center width height`, normalized to the image dimensions. All 22,120 files had a matching nonempty label file. Three rows are invalid because the box has a zero dimension:

- `003548_1.txt`: class 2, width 0.206250, height 0.000000.
- `004209_0.txt`: class 2, width 0.000000, height 0.344444.
- `004383_2.txt`: class 2, width 0.000000, height 0.208333.

An initial strict floating-point boundary check flagged 764 files because some decimal boxes exceed the normalized boundary by at most 0.0000005 due to rounding. Rechecking with a 1e-6 numerical tolerance showed those are rounding artifacts; only the three zero-area boxes above are genuinely invalid. The detailed `image_inventory.csv` was corrected to reflect the tolerant validation.

### Actual class names and distribution

Names below come from the archive's `config.yaml`; counts come from parsing the actual labels, excluding the three invalid box rows.

| ID | Archive class | Valid boxes | Images containing class | Single-class images | Multi-class images |
|---:|---|---:|---:|---:|---:|
| 0 | Deformation | 5,676 | 4,808 | 3,400 | 1,408 |
| 1 | Obstacle | 6,441 | 5,696 | 4,228 | 1,468 |
| 2 | Rupture | 5,930 | 4,564 | 2,872 | 1,692 |
| 3 | Disconnect | 2,804 | 2,780 | 2,240 | 540 |
| 4 | Misalignment | 3,056 | 2,980 | 2,248 | 732 |
| 5 | Deposition | 4,820 | 4,812 | 3,872 | 940 |

There are **3,260 images with multiple classes**. Box-count imbalance is 6,441:2,804, or about **2.30:1**; image-presence imbalance is 5,696:2,780, or about **2.05:1**. These are archive counts, not independent reviewed-label counts.

### Comparison with the research paper

The archive config actually lists `Deformation`, `Obstacle`, `Rupture`, `Disconnect`, `Misalignment`, and `Deposition`, in that order. The paper describes six categories as deformation, scale formation, deposition, misalignment, obstacle, and rupture. Five names overlap, but the archive's `Disconnect` does not match the paper's `scale formation`. The order also differs. The paper discusses a combined/enhanced experimental dataset, so its reported 3,909 images must not be attributed to this Kaggle archive. The archive count is 22,120 images as audited here.

## Image quality and duplicate audit

- Every image was opened and decoded; there were no corrupt/unreadable images.
- A single image (`000001.jpg`) was manually viewed and shows an internal sewer CCTV view with inspection overlay text. Automated quality screening was run over all images using the existing project-style indicators (Laplacian blur variance 80, grayscale brightness 25-230, contrast standard deviation 20, minimum dimension 64). **1,417 images** triggered at least one warning: 1,408 soft-blur warnings (including 12 also flagged low contrast), 19 low-contrast warnings total, and 2 dark warnings. These are screening heuristics, not human quality judgments or rejection decisions.
- Exact duplicates by SHA-256: **658 duplicate groups**, containing 1,387 files (729 copies beyond one per group). Of those duplicate groups, 263 span multiple filename-inferred group IDs, yielding 347 exact duplicate image pairs across inferred groups.
- Perceptual hash used the existing project-compatible 64-bit DCT hash, with Hamming distance <=4 as a candidate threshold. It found 3,144 candidate pairs, including exact-byte duplicates. Excluding exact-byte duplicate pairs leaves **2,334 non-exact near-duplicate candidate pairs**: 2,087 within a filename-inferred group and **247 across inferred groups**. These candidates require review; they were not automatically deleted or excluded.
- Four files exist for each of 5,530 inferred filename roots: base stem plus `_0`, `_1`, and `_2` variants. This pattern is consistent with image augmentation, but the archive provides no provenance manifest proving the transformation or source-frame relationship. Grouping by root is therefore an inferred safeguard, not an authoritative capture-session ID.

## Capture groups and split leakage

- Files are stored only under `images/images/train/` and `labels/labels/train/`.
- `config.yaml` says `train: images/train` and **`val: images/train`**. There is no `images/images/val` or test image directory. The configured validation path points to the training images; there is no independent validation or test split.
- The archive contains no README, source-video manifest, inspection ID list, or explicit capture/session group field. Filename roots provide 5,530 provisional augmentation groups of four images each; embedded CCTV overlay text is not a structured group manifest.
- Exact duplicates cross inferred filename groups and 247 non-exact near-duplicate candidates also cross those groups. A random image-level split would leak related/duplicate images. A future split must group all four variants and all cross-group duplicate/near-duplicate families together; true video/pipe/site grouping cannot be done reliably unless source metadata is obtained.
- `config.yaml` also contains a machine-specific `D:/yolov8/data` path and a `train.cache` file is present. These are not provenance or split evidence.

## JalRakshak taxonomy and ML compatibility

### Taxonomy fit

The project's `PIPE_DAMAGE` definition includes a visible crack, hole, collapse, or separated pipe joint. `Deformation` and `Rupture` may be possible positive examples after human verification. `Disconnect` may or may not mean a separated joint and must be clarified; it must not be silently mapped. `Obstacle` and `Deposition` describe obstruction/material accumulation, not necessarily physical pipe damage. `Misalignment` is not an automatic match to the project's narrow qualifying examples. The archive labels cannot be mapped wholesale to one verified `PIPE_DAMAGE` label without a documented mapping and independent human review.

### Existing pipeline fit

- Existing governance tooling validates image bytes, source rights, labels, hashes, duplicates, human review, and deterministic group-aware splits. It requires per-image records with one JalRakshak taxonomy `category_id`, rights references, independent annotation approval, and group metadata.
- The archive provides YOLO boxes and potentially multiple classes per image. The current strict release manifest is image-classification oriented; it does not preserve YOLO box annotations as first-class reviewed labels.
- The current local training baseline in `backend/ai/inspection/training.py` is MobileNetV3-Small image classification, not an object detector. It requires an approved release, verified annotations, sufficient coverage in at least two categories, a locally supplied licensed checkpoint, and currently has a leakage-focused gate that requires `LEAKAGE`. This PIPE_DAMAGE-only archive cannot pass that gate unchanged.
- The evaluator reports classification metrics; detection AP/mAP requires detection-aware labels and an evaluator. The archive's YOLO boxes are technically suitable input for a detection experiment after cleaning, but not directly usable by the current classification trainer/release schema.
- A classification conversion would need a documented, human-reviewed image-level policy for multi-class labels and a compatible release; it would discard localization unless boxes are retained separately. A real detector path would need detection-format governance, training, and evaluation support. No such code change was made here.

## Licensing and provenance limitations

- The displayed Kaggle license was provided as **CC BY-NC-SA 4.0**. The download was manually performed by the user through the official Kaggle website. The audit did not independently record a screenshot or dataset-page license snapshot.
- Kaggle uploader slug: `simplexitypipeline`; legal identity and right to sublicense every underlying frame remain unverified.
- The paper's data statement says a portion of its data is available at this Kaggle source, while another portion and original contributions are included in the article. The article describes a combination of CCTV/periscope imagery and publicly accessible Kaggle data for underground concrete drainage pipes. It does not prove the rights chain for every archive file.
- The research article's own CC BY license applies to the article, not automatically to the separate Kaggle archive.
- Before importing images or publishing derived artifacts, preserve the Kaggle license notice and attribution/version metadata, establish source authorization where possible, and resolve whether the intended model weights/demo count as share-alike adaptations and whether noncommercial limits are compatible with the planned portfolio. Do not publish images, annotations, or weights until those questions are resolved.
- This is sewer CCTV imagery, not external photographs of potable-water mains, taps, or valves. A detector trained on it must be represented as a sewer-inspection model unless independently validated on the target surface-water domain.

## Detailed private audit artifacts

All generated artifacts are under the ignored directory `dataset/private_staging/kaggle_pipeline_defect/audit/`:

- `audit_summary.txt` - compact inventory and duplicate summary.
- `image_inventory.csv` - per-image dimensions, decode, hashes, filename-derived group/variant, paired label, parsed class IDs, boxes, and quality proxies.
- `class_distribution.csv` - box and image counts by class.
- `label_issues.csv` - invalid YOLO rows (3 degenerate boxes).
- `groups.csv` - inferred filename groups and variants, explicitly marked as inferred.
- `exact_duplicate_groups.csv` - SHA-256 duplicate groups.
- `perceptual_duplicate_candidates.csv` - pHash pairs at Hamming distance <=4, with inferred-group relation.

These files and the image archive remain private and must not be committed or published.

## Final recommendation

**Technically suitable for further processing as a sewer CCTV object-detection candidate, but not suitable for training through the current JalRakshak training pipeline as-is.** The archive has real image files and box labels, but has three invalid boxes, substantial augmentation/duplicate relationships, no independent held-out split, no authoritative capture group manifest, class-to-taxonomy ambiguity, and a source class mismatch with the research paper.

**Do not proceed directly to model training.** Preprocessing may proceed only as a private, non-release cleaning and audit step after rights review. Before training, the minimum gates are: clarify dataset rights/provenance; decide whether the project will explicitly target sewer CCTV; review/remediate invalid labels; resolve duplicate/near-duplicate families and capture grouping; create group-disjoint train/validation/test sets; independently verify JalRakshak label mappings; and implement or select an approved detection-compatible governance/training/evaluation route. Do not bypass the existing approval gates or map unrelated labels to `UNCERTAIN`/`PIPE_DAMAGE` for convenience.

## Changes and safety

- Updated this report and wrote audit CSV/TXT outputs only inside Git-ignored private staging.
- Archive is preserved at `dataset/private_staging/kaggle_pipeline_defect/archive.zip`; extracted data remains under `.../extracted/`.
- No model training, model approval, dataset release, dependency installation, database operation, or application/frontend/backend/avatar/assistant modification occurred.
- TUBERS remains rejected/abandoned; Mendeley remains blocked.
