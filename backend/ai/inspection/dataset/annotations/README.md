# Annotation records

Use `AnnotationRecord` and `transition_annotation` in `workflow.py`. Each transition appends actor, timestamp, status, category, and notes. Valid states are PENDING, IN_PROGRESS, ANNOTATED, VERIFIED, and REJECTED. Verification requires an independent reviewer. Ambiguous images may be labeled UNCERTAIN and remain unsuitable for classifier release.

Annotate only visible evidence and follow positive/negative examples in `backend/ai/inspection/taxonomy.py`. Mark images unsuitable when the infrastructure is absent, obscured, too small, corrupt, unrelated, or when the visual evidence cannot distinguish the category. Do not infer contamination, safety, cause, ownership, or repair urgency from a photograph.

