# Co-UDlabs Sewer Defects Sample — Audit

**Audit date:** 2026-11-28 (Asia/Kolkata)  
**Official repository:** [Co-UDlabs/sewer_defects, `coudlabs` branch](https://github.com/Co-UDlabs/sewer_defects/tree/coudlabs)  
**README:** [README.md](https://github.com/Co-UDlabs/sewer_defects/blob/coudlabs/README.md)  
**License:** [LICENSE](https://github.com/Co-UDlabs/sewer_defects/blob/coudlabs/LICENSE)  
**Sample folder linked by README:** [Official Co-UDlabs Google Drive sample-data folder](https://drive.google.com/drive/folders/1BoLSWbCj6WimaW4-Wca3CPkpgW5HJUqH)

## Outcome

The source is promising and the project documentation states that its small labeled sewer-defect sample is freely usable, including for educational and commercial purposes, provided the project is cited. However, the sample was **not downloaded**: this environment could not connect to `drive.google.com` (`curl` returned connection failure; the PowerShell request also failed). Therefore no archive is present in `dataset/private_staging/co_udlabs_sewer_defects/`, and archive hash, contents, image count, annotation counts, class balance, duplicates, and sample-level data quality remain **unknown**. This is an access blocker, not evidence that the sample is unavailable to the user in a browser.

No third-party mirror or alternate download was used. No training or application changes were made.

## Source, license, and attribution

The repository describes **Sewer Defects**, a Python project for CCTV sewer imagery, automated defect detection, camera calibration, and defect-size estimation. The README links the labeled demonstration sample directly to the Google Drive folder above and cautions that it is a small demonstration set that should not be expected to yield accurate training or prediction results. The README says the data are freely available for use with citation. [README data section](https://github.com/Co-UDlabs/sewer_defects/blob/coudlabs/README.md)

The repository's `LICENSE` is a project-specific “Sewer Defect Model License,” not a standard SPDX license identifier. It expressly permits use, modification, and distribution of repository code and data for personal, educational, or commercial purposes, conditioned on attribution by citing the project and linking to the original repository. It disclaims warranties. The README specifically applies the license statement to the sample data. [Project license](https://github.com/Co-UDlabs/sewer_defects/blob/coudlabs/LICENSE)

The repository citation metadata names:

- Ehsan Kazemi, University of Sheffield (email and profile are listed in the citation file).
- Simon Tait, University of Sheffield.
- Citation title: “Automated detection of in-pipe defects in CCTV sewer surveys,” version 3.0.0, released 2023-06-10.

The project is hosted under the Co-UDlabs GitHub organization; its license page states that it is licensed under the Co-UDlabs project and links to the project site. Use the exact attribution in the current [CITATION.cff](https://github.com/Co-UDlabs/sewer_defects/blob/coudlabs/CITATION.cff) and cite the repository URL. The README/license do not provide a separate machine-readable license identifier or checksum for the Drive sample. The repository documentation is explicit about permission for the project data, but the files themselves and any embedded third-party content still need inspection after access.

The README's sample is sewer-pipe CCTV imagery. It is not evidence of external drinking-water pipe imagery, and any demonstration should describe this domain accurately.

## Acquisition and file audit

The README-linked official folder was checked as the sole permitted source. It could not be reached from this environment. Consequently:

| Audit item | Result |
|---|---|
| Archive downloaded | No |
| Archive path | None; requested staging folder was absent before the attempt |
| Archive size / SHA-256 | Unknown |
| Image count, formats, dimensions, color channels | Unknown |
| Annotation files, counts, format, classes | Unknown at archive level |
| Corrupt files / invalid labels | Unknown |
| Exact / perceptual duplicates | Unknown |
| Supplied train/validation/test splits | Unknown |
| Capture/video/inspection group metadata | Unknown |

The README describes the project model's label names as `ObsPlc`, `ObsDep`, `ObsRot`, `Jnt`, `Crk`, `DmgHol`, `DmgSev`, and `Cor` (obstacle-block, obstacle-deposited, obstacle-tree-root, joint, crack, damage-hole, severe damage/deformation/collapse, corrosion). These are documented as the current project model's label vocabulary; they are **not verified as the exact class distribution or annotation vocabulary of the linked small sample** until its files can be inspected. The README says to use YoloLabel and describes YOLOv8 training, which suggests a YOLO-oriented workflow, but the actual sample format remains unverified.

The repository README and code examples describe an optional user-driven split into training, validation, and test subsets. This does not establish that the sample folder itself supplies such splits or group IDs. A safe experiment must first identify source sequence/session metadata, inspect repeated/adjacent frames, and split by capture group (and deduplicated image family), not randomly by image. If reliable groups are absent, report the limitation and avoid claiming an independent generalization test.

## JalRakshak pipeline compatibility

Inspection of the existing `backend/ai/inspection` modules found:

- `training.py` implements an **image-classification** MobileNetV3-Small baseline over verified image-level category records. It does not train a bounding-box detector.
- `run_experiment.py` exposes readiness, training, and held-out evaluation for that classification workflow. Dataset readiness expects the existing category labels, group/split metadata, and rights/annotation gates.
- `evaluation/metrics.py` evaluates classification labels and explicitly reports detection AP/mAP unavailable where box annotations are absent.
- The Co-UDlabs README instead documents a YOLOv8 object-detection workflow using box labels and offers its own checking, split preparation, training, and prediction examples.

Therefore the sample may be a **technically suitable small smoke-test for an object-detection pipeline** if the downloaded annotations are valid YOLO boxes, but it is **not directly compatible with JalRakshak's current MobileNet image-classification trainer**. Preserve the existing classifier. Minimum work for a separate detection experiment would be:

1. Inspect actual files and source-group metadata; validate image/label basename pairs, class IDs, normalized box coordinates, and empty-label semantics.
2. Create a deterministic, hash-recorded, group-aware train/validation/test manifest without splitting related frames, augmentations, or duplicates across partitions.
3. Map the verified source defect labels to a detection taxonomy. Do not collapse distinct sewer classes into `PIPE_DAMAGE` without recording that this is a broad prototype mapping; preserve source classes where possible.
4. Add a separate detection training/evaluation entry point and metrics (per-class precision/recall, AP at stated IoU thresholds, mAP, confusion/error review). Keep the existing classification trainer and inference demo unchanged.
5. Register artifacts as an unapproved candidate and do not activate predictions until evaluation and review gates pass.

Because this is documented as a small demonstration sample, a successful training run would prove pipeline execution only; it would not establish reliable performance. A meaningful holdout may be impossible if the sample has too few independent capture groups.

## Blockers and next action

1. **Acquisition:** the official Drive folder must be reachable from a networked environment. The current environment's outbound connection to `drive.google.com` failed. No retry or mirror was attempted.
2. **Archive audit:** all counts, annotation validation, duplicate analysis, grouping, and split-leakage findings await the actual official archive.
3. **Detection support:** the current JalRakshak training/evaluation path is classification-only; a separate detection experiment path is needed after the archive has been audited.
4. **Evidence capture:** after an authorized download, preserve the original archive, record source URL/date/size/SHA-256, extract without overwriting, and keep all material under Git-ignored `dataset/private_staging/`.

**Technical suitability:** promising for a first **detection-pipeline smoke test**, contingent on direct archive validation. Not enough evidence yet to confirm its actual labels, quality, group-safe splits, or meaningful evaluation capacity.

**Training status:** not started. No model or metrics were produced. No archive was acquired.

**Changed files:** `CO_UDLABS_DATASET_AUDIT.md` only. No dataset, application code, database, manifest, dependency, Blender avatar, or JalSaathi component was changed.
