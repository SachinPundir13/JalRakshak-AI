# Kaggle Pipeline Defect Dataset — Licensing and Provenance Audit

**Audit date:** 2026-11-28 (Asia/Kolkata)  
**Dataset page:** [Kaggle — Pipeline Defect Dataset](https://www.kaggle.com/datasets/simplexitypipeline/pipeline-defect-dataset)  
**Uploader profile:** [simplexity-Pipeline on Kaggle](https://www.kaggle.com/simplexitypipeline)  
**Research reference:** [Zhang, Qin & Zhu, “PDS-YOLO: A Real-Time Detection Algorithm for Pipeline Defect Detection”](https://www.mdpi.com/2079-9292/14/1/208)  
**Classification: `PERMISSION_REQUIRED`**

## Decision

The dataset is not cleared for JalRakshak AI use at this time. The Kaggle page is reported in the project record as displaying **CC BY-NC-SA 4.0**, and the paper by researchers who cite this Kaggle dataset confirms that publicly accessible Kaggle images formed part of their data. Those facts establish a plausible research source and a stated license, but do not establish that the Kaggle uploader owns or is authorized to license every image in the archive.

For this noncommercial student project, the license terms could permit copying and adaptation if the license applies validly to these images and is followed. The unresolved rights chain prevents relying on that condition as established. Written confirmation or suitable provenance/licensing evidence is needed before processing the images into a project dataset, publishing model artifacts, or publicly displaying image examples. No images were downloaded in this audit; the already-held archive and its extracted files were not modified.

This is a practical rights-risk assessment, not legal advice.

## Uploader identity and provenance

- The Kaggle owner identifier is the account slug **`simplexitypipeline`**; the Kaggle profile renders the display name **“simplexity-Pipeline.”** The profile page is publicly addressable, but its current biography, legal identity, affiliation, and rights statement were not readable in the available page response. No legal person or organization is inferred from the handle.
- A public GitHub repository linked to a pipeline-defect implementation points readers to the same Kaggle account for models. This supports an association between the account and the research implementation, but does not establish authorship or ownership of the source images.
- The 2025 PDS-YOLO article lists Ke Zhang and Longxiao Qin at Shanghai Institute of Technology and Liming Zhu at SGlDl Engineering Consulting (Group) Co., Ltd. Its data availability statement says that **a portion** of the study's defective dataset is publicly available on this Kaggle page; another portion and original contributions are included in the article. It does not name the Kaggle uploader as the copyright holder, explain image-by-image provenance, or state that the uploader received permission to sublicense all underlying images. [Article authors and affiliations](https://www.mdpi.com/2079-9292/14/1/208), [data availability statement](https://www.mdpi.com/2079-9292/14/1/208#data_availability_statement)
- The article says its study combines Kaggle material with CCTV/QV-periscope inspection images used by SGlDl Engineering Consulting. It focuses on underground concrete drainage systems. This does not prove that every image in the Kaggle archive came from that company, nor that its customers or inspection contractors transferred publication and training rights. [Study dataset description](https://www.mdpi.com/2079-9292/14/1/208)
- The available record therefore supports **sewer CCTV / underground drainage imagery**, not external drinking-water pipelines. It must not be described as a dataset of external potable-water pipe defects.

## License evidence and limits

### What is confirmed

- The supplied project record reports the Kaggle page's displayed license as **CC BY-NC-SA 4.0**. This audit records that claim, but automated access to the Kaggle dataset/profile pages did not expose the current metadata text, so the display was not independently re-read during this audit. The license and exact dataset version should be captured directly from Kaggle before relying on it.
- The official [CC BY-NC-SA 4.0 deed](https://creativecommons.org/licenses/by-nc-sa/4.0/) grants permission to share and adapt covered material subject to its terms. It requires appropriate attribution, a license link and change indication; prohibits commercial use; and requires adaptations to be distributed under the same or a compatible license. [License permissions and conditions](https://creativecommons.org/licenses/by-nc-sa/4.0/)
- CC's deed explains that attribution should retain supplied creator/attribution information, copyright and license notices, disclaimers, and a link to the material; changes must be indicated. The deed also cautions that other rights may apply and that it is a summary rather than the legal code. [Attribution and notice details](https://creativecommons.org/licenses/by-nc-sa/4.0/)
- CC BY-NC-SA defines NonCommercial as use not primarily intended for commercial advantage or monetary compensation. A student's non-commercial educational experiment may fit, but a public portfolio or career-promotion context is not automatically resolved by the phrase “resume project”; assess the actual use and avoid representing that the license clearly settles it.

### What is not confirmed

- Whether the uploader took the images, commissioned them, received a license to redistribute them, or has authority to apply CC BY-NC-SA to the underlying image copyrights.
- Whether inspection customers, municipalities, contractors, or other third parties retain rights in some images, and whether confidentiality, privacy, or contractual restrictions apply.
- Whether all archive components, including labels, configuration, and any embedded overlays, are covered by the Kaggle license or have separate terms.
- Whether the Kaggle license metadata is unchanged for the exact archive version whose SHA-256 is `68a365ed31fc4e684edc988ccc3bd3abfed5f92863e6ad165df8d50f01229295`. The hash identifies the local file but does not prove the license that accompanied that particular version.

The paper itself is an open-access publication, but its article license does **not** automatically license the separate Kaggle images or other third-party material referenced by the article. The article's data availability statement is useful provenance evidence, not a rights warranty.

## Attribution and share-alike implications

If valid permission is established and the dataset is later used, the minimum prudent attribution record should include the dataset title, Kaggle URL, uploader handle as shown by Kaggle, the CC BY-NC-SA 4.0 link, access/version date, archive hash, and a clear description of modifications (for example, filtering, relabeling, or split creation). Do not imply endorsement by the uploader, researchers, institution, or company.

If redistributed annotations or a modified dataset constitute adaptations of licensed material, CC BY-NC-SA requires those contributions to use the same or a compatible license and to preserve required notices. Whether particular annotation conversions are adaptations depends on the facts; do not assume a new format removes the obligation. Keep all such materials private until the rights chain and applicable terms are established.

## Model weights and public demonstration

- The license grants rights over material it covers; it does not specifically resolve whether trained model weights are an adaptation of the images, a separate output, or otherwise subject to the dataset license. That is fact- and jurisdiction-dependent. The Kaggle page and cited paper, as evidenced here, do not expressly authorize public release of weights trained on these images.
- Publishing weights may enable downstream use beyond the dataset's NonCommercial restriction. Do not publish weights or claim they are openly reusable without written clarification from an authorized rights holder or a documented legal analysis.
- A public GitHub README, portfolio, screenshots, or hosted demo that reproduces sample frames would redistribute or display the images. CC BY-NC-SA could permit this if the license is validly applied and all conditions are met, but uploader authority and the project's noncommercial status are not established here. Do not publish sample images, labels, crops, or image-backed prediction screenshots pending clarification.
- A demo that only describes the method without exposing source imagery may avoid some image redistribution concerns, but does not itself resolve whether training was authorized.

## Local archive reference

The existing archive audit records the privately held ZIP as `dataset/private_staging/kaggle_pipeline_defect/archive.zip`, 1,289,534,485 bytes, SHA-256 `68a365ed31fc4e684edc988ccc3bd3abfed5f92863e6ad165df8d50f01229295`. The earlier technical audit found 22,120 sewer CCTV JPEGs and matching YOLO label files for six classes. Those technical findings are included only to identify the audited artifact; this licensing audit did not reopen, alter, extract, or redistribute it.

## Required next step

Before using this dataset for JalRakshak preprocessing, obtain authoritative evidence that the uploader or underlying rights holder is entitled to license the complete image collection for noncommercial research/training and derivative annotations. Separately ask whether public display of sample images and distribution of trained weights are allowed, and preserve the response or license evidence with the dataset provenance record. No contact or request was made as part of this audit.

Until that evidence is available, keep the source **blocked**: no preprocessing, annotation, training, dataset release, public sample display, or weight publication. TUBERS/Athens remains rejected; the Mendeley leakage source remains blocked.

## Sources

1. [Kaggle dataset page](https://www.kaggle.com/datasets/simplexitypipeline/pipeline-defect-dataset) — official dataset record; page metadata was not readable in the audit tool. License shown as CC BY-NC-SA 4.0 per the project-provided record.
2. [Kaggle uploader profile](https://www.kaggle.com/simplexitypipeline) — public account page; legal identity and profile details not independently recoverable from the available response.
3. [Zhang, Qin & Zhu, PDS-YOLO (MDPI)](https://www.mdpi.com/2079-9292/14/1/208) — author affiliations, underground drainage/CCTV data description, and statement that a portion of the study dataset is available via Kaggle.
4. [Creative Commons CC BY-NC-SA 4.0 deed](https://creativecommons.org/licenses/by-nc-sa/4.0/) — license summary and attribution, noncommercial, share-alike, and additional-rights notices.
5. [Public GitHub implementation reference](https://github.com/Custom-Pipeline-Defect-Detector/A-Customized-Deep-Learning-based-Real-time-Diagnostic-Method-towards-Pipeline-Defects-and-Diseases) — points to the same Kaggle account for models; not proof of image ownership or licensing authority.

**Changed files:** this report only. No archive, extracted image, annotation, application code, database, manifest, dependency, avatar, or assistant was changed.

## Owner risk-acceptance (recorded 2026-11-28)

**This is an owner decision, not legal clearance, and it does not change the `PERMISSION_REQUIRED` classification of the source.**

The project owner has directed that the Kaggle Pipeline Defect archive (SHA-256 `68a365ed31fc4e684edc988ccc3bd3abfed5f92863e6ad165df8d50f01229295`) may be used **only** for a private, non-commercial academic experiment. The owner states the work is not commercial. The owner accepts the residual risk that the uploader's authority to license every image is unverified.

Conditions that apply to this use:

- Keep the archive, extracted files, derived splits, trained weights and run outputs private under the Git-ignored `dataset/private_staging/` tree.
- **No publication** of images, labels, crops, prediction screenshots, sample frames or trained weights, including in a public repository, portfolio, README or hosted demo.
- Preserve attribution (dataset title, Kaggle URL, uploader handle, CC BY-NC-SA 4.0 link, access date 2026-11-28, archive hash) and describe modifications (box-row cleaning, regrouping, group-aware splitting).
- The experiment is a separate sewer-CCTV **detection** research candidate. It is registered `UNAPPROVED_RESEARCH_CANDIDATE`, is not wired into application inference, and never changes complaint status or assignments.
- If any of this must become public or commercial, stop and obtain written rights evidence first.

### Draft rights-inquiry message to the uploader

> Subject: Rights/provenance question about "Pipeline Defect Dataset" on Kaggle
>
> Hello, I am a student using your Kaggle dataset "Pipeline Defect Dataset" (simplexitypipeline) for a private, non-commercial academic project on sewer CCTV defect detection. The page shows CC BY-NC-SA 4.0. Could you please confirm: (1) that you are the rights holder or are authorised to license all images and labels in this archive under that licence; (2) the original source or capture provenance of the images (and whether any come from third-party inspection contractors or utilities); (3) whether there are source/video/inspection identifiers that would let me avoid train/test leakage; and (4) whether publishing trained model weights or a few example frames is allowed. I will attribute your dataset and keep the data private until I hear back. Thank you.
