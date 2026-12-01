"""Offline Phase 3C readiness, training and locked test evaluation commands."""
from __future__ import annotations
import argparse,json
from pathlib import Path
from ai.inspection.dataset.readiness import ReadinessThresholds,assess_readiness
from ai.inspection.training import TrainingConfig,train_baseline,evaluate_test_split
from ai.inspection.evaluation.registry import append_candidate_transition,get_candidate,transition_candidate
from ai.inspection.dataset.operator_policy import resolve_current

def require_testing_approval(candidate: dict) -> None:
    """Fail before loading/opening the locked testing split unless approved."""
    if candidate.get("status")!="APPROVED_FOR_TESTING" or candidate.get("approval_status")!="APPROVED_FOR_TESTING":
        raise PermissionError("held-out evaluation requires prior APPROVED_FOR_TESTING registry state")

def main() -> int:
    parser=argparse.ArgumentParser(description=__doc__); sub=parser.add_subparsers(dest="command",required=True)
    ready=sub.add_parser("readiness"); ready.add_argument("--manifest",type=Path,required=True); ready.add_argument("--categories",default="LEAKAGE")
    for option,default in (("min-training",100),("min-validation-groups",10),("min-testing-groups",20)): ready.add_argument(f"--{option}",type=int,default=default)
    train=sub.add_parser("train"); train.add_argument("--manifest",type=Path,required=True); train.add_argument("--images-root",type=Path,required=True)
    train.add_argument("--output-root",type=Path,required=True); train.add_argument("--model-version",required=True)
    train.add_argument("--pretrained-checkpoint",type=Path,required=True); train.add_argument("--pretrained-sha256",required=True)
    train.add_argument("--pretrained-source",required=True); train.add_argument("--pretrained-license",required=True)
    train.add_argument("--seed",type=int,default=2026); train.add_argument("--epochs",type=int,default=5)
    train.add_argument("--batch-size",type=int,default=8); train.add_argument("--learning-rate",type=float,default=.001)
    evaluate=sub.add_parser("evaluate"); evaluate.add_argument("--artifact",type=Path,required=True)
    evaluate.add_argument("--artifact-sha256",required=True); evaluate.add_argument("--manifest",type=Path,required=True)
    evaluate.add_argument("--images-root",type=Path,required=True); evaluate.add_argument("--model-id",required=True)
    evaluate.add_argument("--model-version",required=True); evaluate.add_argument("--categories",required=True)
    evaluate.add_argument("--registry",type=Path,required=True)
    evaluate.add_argument("--report",type=Path,required=True)
    approve=sub.add_parser("approve-testing"); approve.add_argument("--registry",type=Path,required=True)
    approve.add_argument("--model-id",required=True); approve.add_argument("--operator-policy",type=Path,required=True)
    approve.add_argument("--approval-reference",required=True); approve.add_argument("--rationale",required=True)
    args=parser.parse_args()
    if args.command=="readiness":
        manifest=json.loads(args.manifest.read_text(encoding="utf-8"))
        thresholds=ReadinessThresholds(args.min_training,args.min_validation_groups,args.min_testing_groups)
        result=assess_readiness(manifest.get("records",[]),categories=[c.strip() for c in args.categories.split(",") if c.strip()],thresholds=thresholds)
        print(json.dumps(result,indent=2)); return 0 if result["status"] in {"READY_FOR_BASELINE_TRAINING","READY_FOR_EVALUATION"} else 2
    if args.command=="train":
        result=train_baseline(manifest_path=args.manifest,images_root=args.images_root,output_root=args.output_root,
            model_version=args.model_version,pretrained_checkpoint=args.pretrained_checkpoint,
            pretrained_sha256=args.pretrained_sha256,pretrained_source=args.pretrained_source,
            pretrained_license=args.pretrained_license,config=TrainingConfig(args.seed,args.epochs,args.batch_size,args.learning_rate))
        print(json.dumps({k:v for k,v in result.items() if k!="training_metadata"},indent=2)); return 0
    if args.command=="approve-testing":
        candidate=get_candidate(args.registry,args.model_id)
        reviewer=resolve_current(args.operator_policy,allowed_roles={"SUPER_ADMIN"})
        updated=transition_candidate(candidate,"APPROVED_FOR_TESTING",reviewer_id=reviewer["actor_id"],
            reviewer_role=reviewer["role"],approval_reference=args.approval_reference,rationale=args.rationale)
        append_candidate_transition(args.registry,updated)
        print(json.dumps({"model_id":updated["model_id"],"status":updated["status"],"approval_status":updated["approval_status"]},indent=2)); return 0
    candidate=get_candidate(args.registry,args.model_id)
    if candidate.get("version")!=args.model_version or candidate.get("artifact_sha256")!=args.artifact_sha256.lower():
        raise ValueError("Evaluation metadata does not match the registered model version/artifact")
    require_testing_approval(candidate)
    result=evaluate_test_split(artifact_path=args.artifact,artifact_sha256=args.artifact_sha256,
        manifest_path=args.manifest,images_root=args.images_root,model_id=args.model_id,
        model_version=args.model_version,supported_categories=[c.strip() for c in args.categories.split(",") if c.strip()],
        report_path=args.report)
    updated=transition_candidate(candidate,"EVALUATED",evaluation_report=result)
    append_candidate_transition(args.registry,updated)
    print(json.dumps({k:v for k,v in result.items() if k!="misclassified_image_ids_private"},indent=2)); return 0

if __name__=="__main__": raise SystemExit(main())

