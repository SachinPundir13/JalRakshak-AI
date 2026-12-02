# WRc/Spring Sewer Image Library: Licensing, Provenance, and Access Audit

**Reviewed:** 2026-11-27  
**Purpose:** Determine whether the WRc/Spring sewer CCTV image library is suitable as a potential JalRakshak `PIPE_DAMAGE` source for model training, evaluation, and a public GitHub/resume demonstration.  
**Classification: `PERMISSION_REQUIRED`**

This is a source-page audit only. No image or archive was downloaded, no access form was submitted, and no person or organization was contacted. The classification means the library is a credible candidate for further review, but the project does not yet have adequate dataset-specific terms to clear all intended uses, especially public redistribution of images/annotations and publication of derived artifacts.

## Executive finding

WRc and Spring describe a real, manually checked sewer CCTV image library of over 27,000 images. WRc says it is freely available from Spring, may be downloaded in chunks, and is intended for training, validation, and evaluation of AI models. A free Spring account is reported as necessary by a research paper that identifies the official Spring case-study URL. These facts support practical access and the stated AI-training purpose.

However, the material reviewed does **not** expose a dataset-specific license or terms that clearly answer whether an individual student may copy images, create and distribute modified annotations, publish images or examples in a public GitHub repository, redistribute a subset, or publicly release trained weights. WRc’s general website terms reserve rights over material on that website and restrict commercial use, but they expressly concern the WRc website and cannot safely be assumed to be the Spring dataset's governing license. Conversely, descriptions such as “open,” “open-source,” “freely available,” and “for AI training” are not a substitute for an explicit license covering these downstream actions.

The source material is **sewer interior CCTV**, not external drinking-water distribution-pipe photographs. It can support a clearly scoped sewer-defect model/demo, but it cannot by itself substantiate performance for surface water-main damage.

## Official source, parties, and provenance

### Source links

- [WRc project page: Ofwat Innovation Challenge – AI and sewer defects analysis](https://wrcgroup.com/projects/ofwat-innovation-challenge-ai-and-sewer-defects-analysis/)
- [WRc launch article: sewer inspection image library](https://wrcgroup.com/headlines/bite-sized-views/new-world-first-in-sewer-inspection-launches/)
- [Spring Innovation showcase describing the open dataset](https://spring-innovation.co.uk/events/wrc-united-utilities-showcase/)
- [Spring Knowledge Library case-study record](https://ukwir2021.my.site.com/spring/s/uservoice/a0JNz0000005dAPMAY/ofwat-innovation-challenge-artificial-intelligence-and-sewers)
- [WRc website terms of use](https://wrcgroup.com/terms-of-use/)
- [WRc contact details on official project page](https://wrcgroup.com/contact/)

### What is established by publisher/project sources

- WRc describes a collaboration among WRc, water companies, and AI vendors, funded as an Ofwat Innovation Challenge project. Ofwat is identified as the client/funder; that does not establish Ofwat as image owner.
- The WRc account says previously coded CCTV survey footage from several UK water companies was provided to WRc, collated, and used to splice images based on metadata. WRc says its staff manually validated the images and metadata and corrected some defect labels.
- The Spring showcase names United Utilities, Dŵr Cymru (Welsh Water), Scottish Water, Severn Trent Water, South West Water, Thames Water, WRc, and Yorkshire Water Services as project partners.
- A later academic benchmark paper says the source footage was contributed by seven UK water utilities and describes WRc engineers/consultants processing the images. This is useful corroborating provenance, but does not establish the contractual rights each utility granted.
- WRc identifies itself as part of RSK Group. WRc general terms describe the web operator as RSK Group Limited and say it owns or licenses intellectual property in material published on that site.

### What remains unverified

Public descriptions do not identify the legal owner of each source video or frame, the contractual basis on which each utility supplied footage, whether contractors or customers have relevant rights, or the exact rights granted to WRc, Spring, and downstream users. No dataset-specific rights schedule, contributor agreement, or chain-of-title statement was found in the accessible pages. WRc’s statement that the library was collated and hosted does not prove that WRc owns all underlying images or can sublicense every requested downstream use.

## Permissions matrix

| Activity | Evidence found | Audit conclusion |
|---|---|---|
| View the public project descriptions | Official WRc/Spring web pages | Permitted subject to each site’s web terms. This does not confer rights in dataset images. |
| Register and download the dataset | WRc says freely available from Spring; an academic paper gives the case-study URL and says a free Spring account is required | Practical access appears open to account holders, without a stated payment or institutional-affiliation requirement in the sources reviewed. Registration terms and any dataset-specific click-through conditions must be read before download. |
| Use images for AI training, validation, and evaluation | WRc expressly lists training, validating, and evaluating AI models as project uses; Spring calls it an open training dataset | These purposes are affirmatively described by the project. The exact binding license and any additional account terms remain unavailable here, so retain the terms shown at download and clarify scope before relying on this as a broad reuse grant. |
| Copy images into a private local research workspace | Access/download is advertised; the license terms for local copies are not surfaced in the public source pages | Likely consistent with the stated training purpose, but the dataset-specific copying/retention terms have not been inspected. Confirm in Spring before use. |
| Create/modify annotations | WRc says some metadata was corrected during curation and images were manually validated | This establishes project curation, not an express downstream right to create derivative annotations, publish them, or redistribute them. Obtain terms/permission. |
| Publish derived annotations | No dataset-specific license covering derivative labels/metadata was located | **Unresolved; written permission or explicit dataset terms needed before public release.** |
| Publish trained weights | Training is an intended use, but no text addresses model weights, embeddings, memorization, or downstream model licensing | Training permission alone does not conclusively settle weight publication. Confirm whether weights may be released and whether attribution, non-commercial, or other limits attach. |
| Display original images or crops in a public GitHub repository, README, portfolio, or demo | No express permission for public image redistribution/display was located | **Not cleared.** Public repository/demo display should wait for dataset-specific license or written permission. Use separately licensed examples or synthetic UI placeholders only if needed; do not include WRc images pending clearance. |
| Redistribute the complete dataset or selected image subsets | No explicit redistribution grant found | **Not cleared.** Do not mirror or redistribute any images. |
| Commercial use or use in a commercial product | WRc general website terms say its website materials may not be used commercially without a license; these terms are not clearly the Spring dataset terms. No explicit commercial dataset grant found | **Unresolved and not cleared.** A student portfolio may be non-commercial, but public visibility does not resolve rights. Do not infer permission. |

The general [WRc website terms](https://wrcgroup.com/terms-of-use/) say site material is owned or licensed by RSK Group, all rights are reserved, images/graphics may not be used separately from accompanying text, and commercial use requires a license. Those terms are explicitly for `wrcgroup.com`; the data are hosted on Spring. They create a reason to avoid reusing WRc-page images, but they do not prove that Spring data are prohibited or permitted. The Spring dataset-specific terms are the missing controlling evidence.

## Dataset contents and accessibility

### Counts and categories

- WRc’s project page says “more than 27,000” images and says the set contains 72 sewer defect codes. It also states that each code did not necessarily reach the project’s desired 1,000-image target.
- WRc’s launch article reports 27,262 curated images selected from 726,290 candidate images/frames. The Spring/United Utilities showcase also says “more than 27,000” classified CCTV images.
- A 2025 academic benchmark paper reports 27,257 images under 72 Manual of Sewer Condition Classification (MSCC) codes, with class imbalance ranging from over 1,000 for some codes to single digits for others. This five-image discrepancy from the WRc launch figure is not resolved by public metadata and may reflect a different version/counting stage. Treat the official downloadable package manifest as authoritative once available; do not assume either figure is the current archive count.
- The same paper reports fields such as sewer material, diameter, and approximate defect location within the frame. WRc’s launch article separately identifies a video reference, sewer material/diameter, defect code/description, and defect location metadata.
- The WRc pages describe an image library, but do not specify the downloadable archive’s formats, original image resolutions, compression, or per-image file schema. Do not infer those from example figures or from papers using the data.
- The official source materials indicate classified images/metadata, but the actual annotation file format (e.g. CSV, JSON, XML), whether labels are image-level or box-level for every class, and the exact annotation coverage must be checked in the package. References to “location of a defect in the frame” are not enough to claim standardized bounding boxes or segmentation masks.

### Download and account requirements

- WRc says the library is hosted by Spring, “freely available,” and can be downloaded in chunks because the overall library is large.
- The official Spring showcase calls it an open dataset and intended training source.
- A published sewer-imaging paper links the Spring case-study item and states a free Spring account is required. The Spring Knowledge Library page itself could not be inspected through the available web reader, so the current sign-up flow and any click-through terms were not directly verified in this audit.
- No official source reviewed states a fee or institutional-affiliation requirement. That is not proof that none exists; current registration and any account-level terms must be reviewed before access.
- WRc’s official project page lists [solutions@wrcgroup.com](mailto:solutions@wrcgroup.com) as its contact address via its contact page. The WRc launch article also directs questions to that address. No contact was made for this audit.

### Formats, image quality, splits, and access control

The project describes manual validation for image clarity and metadata correctness, which is favorable quality evidence. The accessible sources do not publish archive formats/resolutions, actual class counts in the current package, a dataset-provided train/validation/test split, or details on duplicate/capture-group rules. A video reference is reported as metadata and could support leakage-resistant grouping, but its uniqueness, stability, and coverage must be verified in the archive.

A 2025 benchmark paper constructs its own subset and randomly splits it by image after sampling/upsampling classes. That is the paper’s experimental split, not evidence that the official release supplies a group-disjoint split. Its random split should not be adopted without checking source-video overlap and duplicate families.

## Domain suitability for JalRakshak `PIPE_DAMAGE`

This library contains **internal sewer CCTV** images interpreted under the UK Manual of Sewer Condition Classification (MSCC). Defects include sewer wall cracks, fractures, roots, joints/connections, deposits, deformations, and other in-pipe conditions. It is directly relevant to a narrowly described sewer-inspection model.

It is not a set of external photographs of potable-water distribution assets such as exposed mains, household/service pipework, public taps, valve bodies, or fittings. Internal sewer camera appearance differs from external pipe photographs in viewpoint, lighting, scale, materials, image context, and defect semantics. Sewer defect labels therefore cannot be treated as interchangeable with JalRakshak `PIPE_DAMAGE`; class mapping needs documented human review. The separate `CORROSION` class should not be silently merged with `PIPE_DAMAGE`.

If later licensed and audited, describe any first model honestly as a **sewer CCTV defect classifier/detector** or as a cross-domain research experiment. Do not claim municipal drinking-water pipeline performance without independent target-domain data and evaluation.

## Risks and missing evidence

1. Dataset-specific license or terms governing image copying, annotation derivatives, trained weights, public display, and redistribution.
2. Rights chain from seven utility contributors and any inspection contractors or third-party capture providers to WRc/Spring and downstream users.
3. Current Spring account terms, download workflow, fees (if any), eligibility requirements, and acceptance/click-through restrictions.
4. Exact current archive count (27,262 vs 27,257 published counts), archive version/date, checksum/file manifest, and whether access is still active.
5. File formats, image dimensions, encoding, label formats, per-image annotation completeness, and class-count table.
6. Stable capture/video/pipe/site group identifiers and documented official split policy; duplicate and cross-split leakage need package-level audit.
7. Exact WRc/Spring requirements for attribution, publication, deletion/retention, and notices in a portfolio or public GitHub project.
8. Scope of the project taxonomy mapping, especially sewer-specific codes versus surface water-pipe issues and the separate `CORROSION` class.

## Decision and recommended next step

### Classification: `PERMISSION_REQUIRED`

This is not `REJECTED`: reputable project sources identify the collaborators, describe the source footage, state that curated images are available, and explicitly identify AI training/validation/evaluation as intended uses. A free Spring account appears sufficient for access according to published research.

It is not yet `ELIGIBLE_FOR_DETAILED_ARCHIVE_AUDIT` for the full intended JalRakshak use because the current task includes a public GitHub/resume demo and publication of derivatives. The public evidence does not establish the required rights for displaying/redistributing images, publishing derived annotations, or releasing model weights, and it does not document the rights chain for source footage. Archive access may be available without permission, but access is not the same as permission for all downstream use.

**Next step:** Before acquiring any data, review the current Spring case-study registration and dataset-specific terms, without accepting terms that are unclear. If those terms do not explicitly resolve student model training, derived labels, model-weight publication, and public display/redistribution, request written clarification from WRc at `solutions@wrcgroup.com` (and/or the Spring data contact) identifying the intended non-commercial student/resume project. Do not download until the applicable terms are preserved and reviewed. Do not publish images or annotations unless the resulting permission expressly covers those uses.

## Manifest and project changes

The existing [source acquisition manifest](backend/ai/inspection/dataset/source_acquisition_manifest.json) does not define a research-only candidate status. It was not changed. This report does not approve the WRc source, alter its acquisition status, or change prior project decisions: TUBERS remains rejected/abandoned, and the Mendeley leakage source remains blocked.

No images were downloaded. No application code, database, frontend, dependencies, Blender avatar, or JalSaathi assistant were changed. No annotations, model training, or evaluation were performed.

## Evidence links

- [WRc project description, use cases, size, and chunked download statement](https://wrcgroup.com/projects/ofwat-innovation-challenge-ai-and-sewer-defects-analysis/)
- [WRc launch article, 27,262 figure, Spring access, and contact](https://wrcgroup.com/headlines/bite-sized-views/new-world-first-in-sewer-inspection-launches/)
- [Spring/United Utilities showcase and partner list](https://spring-innovation.co.uk/events/wrc-united-utilities-showcase/)
- [Spring Knowledge Library case-study URL](https://ukwir2021.my.site.com/spring/s/uservoice/a0JNz0000005dAPMAY/ofwat-innovation-challenge-artificial-intelligence-and-sewers)
- [WRc website terms of use](https://wrcgroup.com/terms-of-use/)
- [WRc contact page](https://wrcgroup.com/contact/)
- [2025 benchmark paper: 27,257 images, MSCC codes, metadata, and Spring registration](https://eprints.whiterose.ac.uk/id/eprint/229125/1/Alex_CCWI2025_Paper_Final.pdf)
- [Research paper noting free Spring account requirement](https://iwaponline.com/wst/article-pdf/91/6/746/1548190/wst2025040.pdf)
