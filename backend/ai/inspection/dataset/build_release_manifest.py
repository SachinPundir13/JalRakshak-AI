"""Build a private candidate manifest from intake, rights, duplicate and annotation ledgers."""
from __future__ import annotations
import argparse,json
from pathlib import Path
from ai.inspection.dataset.acquisition import release_manifest_records

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset-version",required=True)
    parser.add_argument("--records",type=Path,required=True)
    parser.add_argument("--rights-ledger",type=Path,required=True)
    parser.add_argument("--annotation-ledger",type=Path,required=True)
    parser.add_argument("--duplicate-ledger",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    if args.output.exists(): raise FileExistsError("Candidate manifest exists; use a new dataset version/output")
    rows=release_manifest_records(args.records,args.rights_ledger,args.annotation_ledger,args.duplicate_ledger,args.dataset_version)
    if any(row.get("dataset_version")!=args.dataset_version for row in rows): raise ValueError("mixed dataset version in release candidate")
    payload={"dataset_version":args.dataset_version,"records":rows}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(payload,indent=2,sort_keys=True),encoding="utf-8")
    counts={"records":len(rows),"rights_verified":sum(row.get("permission_verification_status")=="VERIFIED" and row.get("usage_rights_status")=="approved" for row in rows),
        "annotations_verified":sum(row.get("annotation_status")=="approved" for row in rows),
        "near_duplicates_pending":sum(row.get("near_duplicate_of") and row.get("near_duplicate_review_status")!="RESOLVED" for row in rows),
        "confirmed_duplicates":sum(row.get("exclusion_reason")=="confirmed duplicate" for row in rows)}
    print(json.dumps(counts,indent=2)); return 0

if __name__=="__main__": raise SystemExit(main())

