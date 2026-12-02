# TUBERS Athens Dataset Acquisition and Quality Audit

> **Final disposition (2026-11-27): REJECTED / ABANDONED for JalRakshak AI.** The archive metadata inconsistencies documented below caused the user to cancel this source. Do not use any of these images for JalRakshak annotation, import, training, validation, or testing. This report is retained as a historical audit only. The original ZIP, extracted staging files, and generated audit artifacts remain untouched.

**Audit date:** 2026-11-27  
**Status:** Historical private-stage audit; **rejected/abandoned for JalRakshak AI** due archive metadata inconsistencies. No future intake, annotation, training, validation, or test use is permitted by the project decision below.

## Provenance, license, and archive integrity

- Official source description: [TUBERS — From inspection to repair: new TUBERS soft-robot image dataset from Athens](https://tubers-project.eu/from-inspection-to-repair-new-tubers-soft-robot-image-dataset-from-athens/).
- Official dataset record: [Zenodo DOI 10.5281/zenodo.22831268](https://doi.org/10.5281/zenodo.22831268).
- Attribution named by the publisher: **University of Essex, Bendabl, and Alsymex**.
- License stated on the TUBERS source page: **Creative Commons Attribution 4.0 International (CC BY 4.0)**. Preserve source attribution and license notice with any permitted copies or derivatives.
- User-supplied original archive: `C:\Users\sachin\Downloads\DS7_DS8_ALS-Field_Trials_Data.zip`.
- Archive size: **113,964,936 bytes**.
- Archive SHA-256: `5294F3F8BAB88105EAB4ADE4437D71B42564AC351F474127F71128817941EAC5`.
- The archive was readable as ZIP with 397 entries and 113,847,937 uncompressed bytes. No absolute or parent-traversal paths were found.
- The archive hash was checked again after extraction and remained identical. The archive was not modified.
- The Zenodo file checksum could not be independently compared in this environment; the locally computed SHA-256 proves identity for this staged copy only.
- Acquisition date recorded: **2026-11-27**. The local file timestamp was 2026-11-27 22:38:41 Asia/Calcutta; it is filesystem metadata, not independent evidence of the download time.
- The archive includes `README.md` and `labels.csv`, but no separate license file was found. License evidence is retained by the official source page and DOI above.

## Extraction and image inventory

Extracted under `dataset/private_staging/tubers_athens/DS7_DS8_ALS-Field_Trials_Data/`. Original images were only read for inspection; none were edited, recompressed, or renamed.

| Check | Actual result |
|---|---:|
| Image files found | **381** |
| Valid decoded images | **381** |
| PNG | **381** |
| Other image formats | 0 |
| Dimensions | **512 × 512: 381** |
| Color mode | RGB: 381 |
| Exact duplicate groups by SHA-256 | **0** |
| Extra files | 3 `.DS_Store` files, 1 README, 1 CSV |

Per-image byte SHA-256, perceptual hash, dimensions, mode, source path, filename-derived group ID, and CSV label are in the private [`image_inventory.csv`](dataset/private_staging/tubers_athens/image_inventory.csv). No image path was placed into the application import/release workflow.

## README and label reconciliation

The README claims 361 labelled 512×512 PNGs, with label counts `defect=29`, `no_defect=280`, and `after_repair=52`. `labels.csv` has 361 rows with exactly those label counts. However, the archive content does **not** reconcile with that manifest:

| Label status in archive | Count |
|---|---:|
| `defect` rows pointing to present images | 29 |
| `no_defect` rows pointing to present images | 280 |
| `after_repair` rows pointing to present images | 30 |
| `after_repair` label rows whose image file is missing | **22** |
| Present image files with no `labels.csv` row | **42** |
| Total present images | **381** |

The 42 unlabeled files are 37 files under `after_repair/transparent_nowater/` and 5 under `images/transparent_nowater_nodefect/`. The README declares 16 and 0 files in those respective folders. The actual folders contain 37 and 5. In `after_repair/pvc_water/`, the README and CSV expect 36, but only 30 files are present; six CSV-referenced files are missing. All 16 CSV references under `after_repair/transparent_nowater/` are missing. No duplicate CSV paths or conflicting labels were found.

Detailed path-level mismatches are recorded in private [`label_path_discrepancies.csv`](dataset/private_staging/tubers_athens/label_path_discrepancies.csv). The 42 unlabeled images must not inherit labels from folder names without source-owner clarification and independent human review.

## Candidate category mapping

- Source `defect` is a broad label and does not specify which visible defect is present. It is a **candidate pool** for `PIPE_DAMAGE`, not a verified JalRakshak mapping. All 29 present `defect` images require independent image-level human annotation; do not automatically assign `PIPE_DAMAGE`.
- Source `no_defect` is a candidate normal/undamaged pool (280 present files). The current JalRakshak taxonomy has no trainable `NORMAL`/`NO_DAMAGE` class; `UNCERTAIN` is not a negative class. Keep these out of training until the model/annotation contract explicitly supports negatives.
- Source `after_repair` (30 labeled files present) describes repaired appearance, not necessarily normal or damaged. Keep it out of both target classes pending a documented annotation rule and human review.
- The 42 unlisted files have no CSV label and must remain unlabeled until the publisher/source owner resolves the mismatch.
- This visual image set does not provide a `LEAKAGE` label. No images are approved as `LEAKAGE` examples.

The current annotation interface expects a single image-level taxonomy class and independent reviewer verification. No bounding boxes or pixel masks are in this package's published schema. Do not copy the source label into JalRakshak as a verified annotation.

## Capture groups and split leakage

The README says each filename follows `<video-name>_<frameindex>.png` and maps to its source recording; timestamps/indexes distinguish frames. Parsing that documented filename convention yields **22 filename-derived capture identifiers** across the 381 present images, with no unparseable image names. These are provisional group IDs derived from names, not external recording metadata verified from the README's promised source map; preserve them and confirm against the recording map before a release. Four groups contain both `defect` and `no_defect` labels, so splitting by image would leak capture context. Several still-like timestamp identifiers are single-image groups.

The package has **no train/validation/test split** or split field in `labels.csv`; therefore no supplied split passed or failed a leakage test. The 22 pHash near-duplicate candidates (threshold Hamming distance ≤4) are all within a single filename-derived group. Their candidate pairs are in private [`perceptual_duplicate_candidates.csv`](dataset/private_staging/tubers_athens/perceptual_duplicate_candidates.csv). These are not confirmed duplicates; human visual comparison is required, especially for the three pairs with pHash distance 0 but different file SHA-256.

## Disposition and required follow-up

**Do not import this archive into a dataset collection, create a release, or train on it yet.** The discrepancy between package files, README, and labels is material. Request a corrected archive or written clarification from the source maintainers for the 22 missing CSV-referenced images, 42 unlisted image files, and conflicting folder counts. Then rerun hash/inventory checks against the corrected, versioned archive. Separately:

1. Have a human annotator review the 29 labeled defect candidates, with an independent reviewer for every annotation.
2. Confirm all capture IDs against the source recording map; hold entire recording groups together in future splits.
3. Manually review the perceptual duplicate candidate pairs; quarantine confirmed duplicates.
4. Decide and implement a legitimate `NORMAL`/`NO_DAMAGE` training category before using the 280 normal candidates.
5. Keep repaired-state and unlabeled images quarantined unless the publisher clarifies their intended labels and the annotation policy covers them.
6. Preserve CC BY 4.0 attribution, archive SHA-256, source DOI, license evidence, and all review history.

No database, application code, dependencies, avatar assets, JalSaathi assistant, approved release, or model was changed. Machine-readable audit summaries and hash lists are kept in private staging only.
