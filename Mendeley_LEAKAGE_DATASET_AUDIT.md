# Mendeley Water Leakage Dataset — Acquisition Gate Audit

**Review date:** 2026-11-27  
**Source:** [Mendeley Data record, DOI 10.17632/xz2nykszbs.1](https://data.mendeley.com/datasets/xz2nykszbs/1)  
**Disposition:** **BLOCKED — not downloaded, not staged, not suitable for annotation yet.**

## Executive finding

The official record currently lists the dataset as **CC BY 4.0** and shows a “Download All” control. The original study by Xue et al. links the exact Mendeley DOI and says the images used in the study are freely downloadable there. The record describes files named `water leakage.rar`, `train_json.zip`, and `val_json.zip` and says the JSON archives contain labels for training and validation images. The images are reported as shield-tunnel lining leakage material, so they could be a visual `LEAKAGE` proxy, but not evidence about water-distribution pipeline leaks.

I did **not** download the archive. The Mendeley record lists its depositor as **“xy c”** and does not identify that account as one of the source-paper authors. When I queried Mendeley’s documented public file API for file names, sizes, IDs, and download metadata, the API returned **HTTP 401 Unauthorized**. The landing page advertises download access, but the actual archive binary and its included rights/provenance notices were not obtained in this environment. Given the project’s requirement to confirm source authority before acquisition, the rights chain and file-level provenance are not yet sufficiently documented for staging or annotation.

This is a source-level blocker, not a claim that the publisher’s CC BY 4.0 listing is absent. If the license is validly applied to these images, CC BY 4.0 permits commercial and non-commercial reuse with attribution and other license conditions, including resume/portfolio use. The missing element is evidence that the depositor was authorized to license the actual images and any included third-party material.

## Publisher and rights evidence

| Check | Finding |
|---|---|
| Official dataset record | [Mendeley Data, version 1](https://data.mendeley.com/datasets/xz2nykszbs/1), DOI `10.17632/xz2nykszbs.1`, published 2020-05-22. |
| License shown on record | **Creative Commons Attribution 4.0 International (CC BY 4.0)**. This license permits commercial reuse if the licensed material is actually covered by the grant and attribution/license conditions are met. |
| Record contributor | Displayed as `xy c`; no full name or direct affiliation is shown on the record. |
| Source provenance | [Xue et al., “Deep learning-based automatic recognition of water leakage area in shield tunnel lining”](https://doi.org/10.1016/j.tust.2020.103524) links to this exact DOI and says the images used in the study can be downloaded there. The paper describes image collection for shield tunnel surfaces. This corroborates dataset use and subject matter, but does not resolve the Mendeley depositor account’s identity or independently establish its licensing authority. |
| Other research use | A later paper also cites this Mendeley DOI as its public water-leakage dataset source: [Co-MixPL](https://uwaterloo.ca/geospatial-intelligence/sites/default/files/uploads/documents/co_mixpl_an_optimized_semi_supervised_learning_method_for_tunnel.pdf). This confirms use of the record, not the depositor’s legal authority. |
| Resume/portfolio use | **Conditionally permitted** under the stated CC BY 4.0 license, including commercial contexts, only if the record’s license grant applies to all included images. Attribution must be retained. Because the depositor authority remains unresolved, the project has not accepted this permission for its own use yet. |
| Current rights decision | `PENDING_SOURCE_AUTHORITY`; do not download/import/annotate until depositor authority and any third-party-content terms are confirmed. |

## Availability and archive access

The record’s visible publisher page says the images may be downloaded freely and lists:

- `water leakage.rar`
- `train_json.zip`
- `val_json.zip`

It also states that training and validation image labels are in the respective JSON archives. The browser-accessible landing page confirms the published files are offered, but no file sizes, archive checksums, file IDs, or content inventory were exposed in the record text available during this review.

The official API request used to retrieve public file metadata was denied with HTTP 401. No archive request could be constructed safely without a verified file identifier/download URL, and no archive binary was downloaded. No files were written under `dataset/private_staging/` for this source.

## Inventory and image-quality audit status

No archive contents were available for inspection. Therefore these values are **unknown**, not zero:

| Measure | Actual result |
|---|---|
| Archive size / SHA-256 | Unknown; no archive downloaded. |
| Actual image count | Unknown; no archive downloaded. |
| Formats, dimensions, color modes | Unknown; no images decoded. |
| Image quality / unsuitable images | Unknown; no images viewed or measured. |
| Exact duplicate count | Unknown; no source files to hash. |
| Perceptual duplicate count | Unknown; no images to compare. |
| Image-to-label completeness | Unknown; annotation archives not obtained. |
| Capture/session/site identifiers | Unknown; archive metadata unavailable. |
| Existing train/validation/test group leakage | Unknown; no file list, group IDs, or split mapping. |

### Published count discrepancies

The Mendeley record itself publishes **no image count**. Secondary material is inconsistent and cannot substitute for archive inventory:

- A 2025 review reports **711 original and 3,555 augmented** leakage images ([review DOI](https://doi.org/10.1016/j.treng.2025.100385)).
- A 2026 challenge guideline describes **711 training and 200 validation** original images for the Xue et al. source ([guideline PDF](https://www.monash.edu/__data/assets/pdf_file/0011/4029527/UIDC-2026-Competition-Guideline-2025.06.08.pdf)).
- Another academic overview cites a **4,359-image** tunnel leakage dataset at 2330×1747 ([overview table](https://academic.oup.com/view-large/531688670)).

These may refer to original, augmented, or differently assembled versions. The project will not select one number as the Mendeley archive’s actual count. The only acceptable count is a fresh inventory of the exact versioned downloaded archive and its label files.

## Labels, class mapping, and capture groups

- The official record names `train_json.zip` and `val_json.zip` as annotation files, but does not document the JSON structure or label semantics on its landing page.
- The source research describes pixel-level segmentation of water leakage areas. Do not assume its JSON annotations are directly compatible with the project’s current image-level single-class label contract.
- The publisher record does not describe a test split or expose recording/session identifiers. The archive may contain source-group metadata, but that has not been established.
- Original images and augmented derivatives may coexist across data packages. They must be linked into groups before any split; augmented variants of one original must never cross train, validation, or test.
- Do not infer missing labels from filenames, folder names, or nearby images. Any imported image would require independent JalRakshak annotation and review after rights approval.

## Suitability for further annotation

**Not suitable for annotation yet.** No image is staged, and annotation would be premature while source authority, actual package contents, label structure, and capture groups remain unverified.

If the source rights are clarified and the archive becomes accessible, the dataset may be considered for a **controlled `LEAKAGE` annotation pilot** because the reported imagery depicts visible tunnel seepage and the record states CC BY 4.0. It remains a domain proxy rather than a municipal distribution-pipe dataset. The images should only be assigned a JalRakshak label after human inspection; segmentation masks, if present, must not be represented as independently verified image-level annotations.

## Required next steps

1. Ask Mendeley support or the record depositor to identify the `xy c` account and confirm it is authorized to license the archive contents under CC BY 4.0; request the original archive provenance and any included third-party image notices.
2. Obtain a file manifest with exact sizes/checksums and a working official download method. Do not use mirrors or scrape/rehost copies.
3. Once those rights checks pass, acquire the archive into a private, access-controlled staging directory; preserve it unchanged and record the exact source version, timestamp, size, and SHA-256.
4. Extract only into a separate private directory and inventory actual image counts, file formats, dimensions, decode errors, quality flags, labels, source groups, exact hashes, perceptual duplicates, and split leakage.
5. Keep the source rights decision and human annotation/review as separate gates. Do not import into a release or train from this candidate without both approvals and group-disjoint splits.

## Changes made in this review

- No dataset image archive was downloaded or extracted.
- No staging files, database records, application code, schema, dependencies, Blender avatar, or JalSaathi assistant were changed.
- Updated `ALTERNATIVE_DATASET_RESEARCH.md`, `PHASE_7B_DATA_SOURCE_REVIEW.md`, and `backend/ai/inspection/dataset/source_acquisition_manifest.json` to remove TUBERS from active/planned sources and record the rejection/abandonment decision.
- The Athens ZIP, extracted image directory, and prior audit files were left untouched.
