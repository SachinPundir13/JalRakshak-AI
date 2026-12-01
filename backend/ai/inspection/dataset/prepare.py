"""Command line entry point for offline dataset preparation."""
from __future__ import annotations
import argparse, json
from pathlib import Path
from ai.inspection.dataset.workflow import prepare_dataset, write_preparation_outputs

def main() -> int:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest",required=True,type=Path)
    parser.add_argument("--images-root",required=True,type=Path)
    parser.add_argument("--output",required=True,type=Path)
    parser.add_argument("--seed",type=int,default=2026)
    args=parser.parse_args()
    manifest=json.loads(args.manifest.read_text(encoding="utf-8"))
    result=prepare_dataset(manifest,args.images_root,seed=args.seed)
    write_preparation_outputs(result,args.output)
    print(json.dumps({key:value for key,value in result.items() if key!="records"},indent=2))
    return 0

if __name__=="__main__": raise SystemExit(main())

