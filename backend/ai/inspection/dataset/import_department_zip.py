"""Safe department image ZIP intake. Intended for a controlled offline operator environment."""
from __future__ import annotations
import argparse,json
from pathlib import Path
from ai.inspection.dataset.acquisition import import_zip_file
from ai.inspection.dataset.operator_policy import resolve_current

def main() -> int:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive",type=Path,required=True)
    parser.add_argument("--storage-root",type=Path,required=True)
    parser.add_argument("--records-file",type=Path,required=True)
    parser.add_argument("--operator-policy",type=Path,required=True,help="IT-managed local dataset operator allow-list")
    parser.add_argument("--report",type=Path,required=True)
    args=parser.parse_args()
    operator=resolve_current(args.operator_policy,allowed_roles={"DEPARTMENT_ADMIN","SUPER_ADMIN"})
    allowed=None if operator["role"]=="SUPER_ADMIN" else set(operator.get("organizations",[]))
    result=import_zip_file(args.archive,storage_root=args.storage_root,
        records_file=args.records_file,uploader_id=operator["actor_id"],allowed_organizations=allowed)
    args.report.parent.mkdir(parents=True,exist_ok=True)
    args.report.write_text(json.dumps({k:v for k,v in result.items() if k!="imported_records"},indent=2),encoding="utf-8")
    print(json.dumps({k:v for k,v in result.items() if k!="imported_records"},indent=2))
    return 0

if __name__=="__main__": raise SystemExit(main())

