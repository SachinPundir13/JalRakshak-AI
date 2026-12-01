"""Offline append-only annotation task decisions for a controlled review workstation."""
from __future__ import annotations
import argparse,json
from pathlib import Path
from ai.inspection.dataset.annotation_qc import (
    AnnotationCase,add_independent_review,adjudicate,append_case_snapshot,create_annotation_case,
    reject_annotation,request_reannotation,submit_annotation,
)
from ai.inspection.dataset.operator_policy import resolve_assignee,resolve_current

def latest_case(ledger: Path,image_id: str) -> AnnotationCase:
    if not ledger.is_file(): raise ValueError("annotation ledger is unavailable")
    found=None
    for line in ledger.read_text(encoding="utf-8").splitlines():
        if line.strip():
            row=json.loads(line)
            if row.get("image_id")==image_id: found=AnnotationCase.model_validate(row)
    if found is None: raise KeyError("annotation task not found")
    return found

def main():
    parser=argparse.ArgumentParser(description=__doc__); sub=parser.add_subparsers(dest="action",required=True)
    assign=sub.add_parser("assign"); assign.add_argument("--records",type=Path,required=True); assign.add_argument("--storage-root",type=Path,required=True)
    assign.add_argument("--ledger",type=Path,required=True); assign.add_argument("--image-id",required=True)
    assign.add_argument("--operator-policy",type=Path,required=True); assign.add_argument("--annotator-id",required=True)
    for action in ("annotate","review","adjudicate","reannotate","reject"):
        cmd=sub.add_parser(action); cmd.add_argument("--records",type=Path,required=True); cmd.add_argument("--ledger",type=Path,required=True)
        cmd.add_argument("--image-id",required=True); cmd.add_argument("--operator-policy",type=Path,required=True); cmd.add_argument("--reason",default="")
        if action in {"annotate","review","adjudicate"}: cmd.add_argument("--category",required=True)
        if action in {"annotate","review"}: cmd.add_argument("--notes")
    args=parser.parse_args()
    if args.action=="assign":
        rows=[json.loads(line) for line in args.records.read_text(encoding="utf-8").splitlines() if line.strip()]
        record=next((row for row in rows if row.get("image_id")==args.image_id),None)
        if record is None: raise KeyError("image is not in private validated intake")
        assigner=resolve_current(args.operator_policy,allowed_roles={"DEPARTMENT_ADMIN","SUPER_ADMIN"},organization=record["source_organization"])
        annotator=resolve_assignee(args.operator_policy,actor_id=args.annotator_id,organization=record["source_organization"])
        case=create_annotation_case(record,storage_root=args.storage_root,
            assigned_annotator_id=annotator["actor_id"],assigned_by_id=assigner["actor_id"])
    else:
        case=latest_case(args.ledger,args.image_id)
        rows=[json.loads(line) for line in args.records.read_text(encoding="utf-8").splitlines() if line.strip()]
        record=next((row for row in rows if row.get("image_id")==args.image_id),None)
        if record is None: raise KeyError("image is not in private intake")
        if args.action=="annotate":
            operator=resolve_current(args.operator_policy,allowed_roles={"FIELD_WORKER","DEPARTMENT_ADMIN","SUPER_ADMIN"},organization=record["source_organization"])
            case=submit_annotation(case,actor_id=operator["actor_id"],category_id=args.category,notes=args.notes)
        else:
            operator=resolve_current(args.operator_policy,allowed_roles={"DEPARTMENT_ADMIN","SUPER_ADMIN"},organization=record["source_organization"])
            if args.action=="review": case=add_independent_review(case,actor_id=operator["actor_id"],category_id=args.category,notes=args.notes)
            elif args.action=="adjudicate": case=adjudicate(case,reviewer_id=operator["actor_id"],final_category=args.category,rationale=args.reason)
            elif args.action=="reannotate": case=request_reannotation(case,reviewer_id=operator["actor_id"],reason=args.reason)
            else: case=reject_annotation(case,reviewer_id=operator["actor_id"],reason=args.reason)
    append_case_snapshot(args.ledger,case,intake_records=args.records)
    print(json.dumps({"image_id":case.image_id,"task_status":case.task_status,"submissions":len(case.submissions),
        "history_events":len(case.history)},indent=2)); return 0

if __name__=="__main__": raise SystemExit(main())

