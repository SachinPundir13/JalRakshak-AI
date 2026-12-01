# Infrastructure Image Annotation Guide

## Scope

Annotate only visible water-infrastructure evidence in the supplied frame. Use the stable identifiers and criteria in `backend/ai/inspection/taxonomy.py`. Do not infer cause, contamination, potability, ownership, severity, urgency, or whether a repair is complete. A photograph alone cannot establish water safety. Choose `UNCERTAIN` if the relevant object/evidence is absent, obscured, ambiguous, or too poor to assess.

## Classes

| ID | Positive visual evidence | Do not label from |
|---|---|---|
| `LEAKAGE` | Visible water escaping a pipe, fitting, valve, or tap while not in intended use | Wet pavement, rain, condensation without a visible source |
| `PIPE_DAMAGE` | Visible pipe crack, hole, collapse, deformation, or separated joint | Age, dirt, or partial occlusion |
| `TAP_DAMAGE` | Broken/missing public tap handle, spout, or fixture | Closed tap or absent flow alone |
| `WATERLOGGING` | Standing water associated with a documented water-service incident | Unattributed rainwater pooling |
| `TANK_OVERFLOW` | Water visibly crosses tank rim or overflow outlet | Full tank with no visible overflow |
| `TANK_DAMAGE` | Visible structural crack, hole, or broken tank component | Staining or normal surface variation alone |
| `CORROSION` | Clearly visible corrosion on water infrastructure | Unexplained discoloration |
| `VALVE_DAMAGE` | Valve/fitting body or handle visibly broken, detached, or deformed | Unknown operating state |
| `OTHER_DAMAGE` | Clear physical water-infrastructure defect outside named classes | Unrelated object damage or unclear scenes |
| `UNCERTAIN` | Insufficient evidence or ambiguous scene | Do not force a damage label |

This release workflow currently records one image-level class. If multiple defects are visible, use the agreed project annotation policy and notes; do not silently convert a multi-label scene into a single class. Bounding boxes and segmentation masks are not collected by this workflow.

## Review protocol

1. Confirm task assignment and use only the assigned image.
2. Identify visible infrastructure and directly visible evidence. Keep notes factual and concise.
3. Submit one category. The system records actor identity and UTC timestamp.
4. A different reviewer independently labels the image without treating the first answer as ground truth.
5. Agreement is marked verified. Disagreement goes to an independent adjudicator, who records a final category and written rationale; re-annotation or rejection are also valid outcomes.
6. Do not erase or overwrite a decision. Corrections are new events and future dataset versions.

A task is not a verified training label until independent review or adjudication is complete. Reviewers must be trained against these definitions. Periodically double-label a sample and report class-wise disagreement. The tooling records disagreement counts but does not calculate a validated inter-rater reliability statistic.

## Data protection

Do not capture or add faces, vehicle plates, addresses, household interiors, or unrelated people unless essential and authorized. Minimize/redact personal content while preserving defect evidence. Citizen complaint media requires explicit documented purpose-specific consent and separately verified training rights; app upload consent alone is not assumed. Follow retention/withdrawal rules and record rights revocation. Keep images and case ledgers in private access-controlled storage.

## Application integration status

The authenticated Phase 3D increment currently manages collection metadata only. Database-backed assignment, annotation submission, review, and adjudication endpoints are not yet implemented; continue using the controlled Phase 3C offline workflow. Do not treat an application collection as an assigned review task. See [AI_DATASET_MANAGEMENT.md](AI_DATASET_MANAGEMENT.md).
