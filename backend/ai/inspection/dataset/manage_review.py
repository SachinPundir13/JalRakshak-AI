"""Controlled local rights and duplicate review commands (not an HTTP API)."""
from __future__ import annotations
import argparse,json
from pathlib import Path
from ai.inspection.dataset.acquisition import append_near_duplicate_decision,append_rights_decision,effective_rights_status
from ai.inspection.dataset.operator_policy import resolve_current

def intake_record(path: Path,image_id: str) -> dict:
    rows=[json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    row=next((item for item in rows if item.get("image_id")==image_id),None)
    if row is None: raise KeyError("image not found in private intake")
    return row

def main():
    parser=argparse.ArgumentParser(description=__doc__); sub=parser.add_subparsers(dest="command",required=True)
    rights=sub.add_parser("rights"); rights.add_argument("--records",type=Path,required=True); rights.add_argument("--ledger",type=Path,required=True)
    rights.add_argument("--image-id",required=True); rights.add_argument("--operator-policy",type=Path,required=True)
    rights.add_argument("--status",choices=["VERIFIED","REJECTED","EXPIRED","REVOKED"],required=True)
    rights.add_argument("--reason",required=True); rights.add_argument("--evidence-reference",required=True)
    duplicate=sub.add_parser("duplicate"); duplicate.add_argument("--records",type=Path,required=True)
    duplicate.add_argument("--ledger",type=Path,required=True); duplicate.add_argument("--image-id",required=True)
    duplicate.add_argument("--operator-policy",type=Path,required=True); duplicate.add_argument("--decision",choices=["DISTINCT","SAME_IMAGE"],required=True)
    duplicate.add_argument("--reason",required=True)
    status=sub.add_parser("status"); status.add_argument("--ledger",type=Path,required=True); status.add_argument("--image-id",required=True)
    status.add_argument("--records",type=Path,required=True); status.add_argument("--operator-policy",type=Path,required=True)
    args=parser.parse_args()
    if args.command=="rights":
        row=intake_record(args.records,args.image_id)
        operator=resolve_current(args.operator_policy,allowed_roles={"DEPARTMENT_ADMIN","SUPER_ADMIN"},organization=row["source_organization"])
        event=append_rights_decision(args.ledger,image_id=args.image_id,actor_id=operator["actor_id"],status=args.status,
            reason=args.reason,reference=args.evidence_reference,records_file=args.records)
    elif args.command=="duplicate":
        row=intake_record(args.records,args.image_id)
        operator=resolve_current(args.operator_policy,allowed_roles={"DEPARTMENT_ADMIN","SUPER_ADMIN"},organization=row["source_organization"])
        event=append_near_duplicate_decision(args.ledger,image_id=args.image_id,reviewer_id=operator["actor_id"],
            decision=args.decision,reason=args.reason,records_file=args.records)
    else:
        row=intake_record(args.records,args.image_id)
        resolve_current(args.operator_policy,allowed_roles={"DEPARTMENT_ADMIN","SUPER_ADMIN"},organization=row["source_organization"])
        print(json.dumps({"image_id":args.image_id,"status":effective_rights_status(args.ledger,args.image_id)})); return 0
    print(json.dumps({k:v for k,v in event.items() if k not in {"previous_event_sha256","event_sha256"}},indent=2)); return 0

if __name__=="__main__": raise SystemExit(main())

