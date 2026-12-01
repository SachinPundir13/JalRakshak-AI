"""Gated, local-only MobileNetV3-small transfer-learning baseline."""
from __future__ import annotations
import hashlib, json, random, re, time
import platform
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from ai.inspection.taxonomy import BY_ID
from ai.inspection.dataset.readiness import ReadinessThresholds, assess_readiness

class TrainingBlocked(RuntimeError):
    def __init__(self, readiness: dict[str,Any]):
        self.readiness=readiness
        super().__init__("Training is blocked: "+"; ".join(readiness.get("reasons",[])))

@dataclass(frozen=True)
class TrainingConfig:
    seed: int=2026
    epochs: int=5
    batch_size: int=8
    learning_rate: float=0.001
    image_size: int=224
    def __post_init__(self):
        if self.seed<0 or not 1<=self.epochs<=30 or not 1<=self.batch_size<=64 or not 0<self.learning_rate<=0.1 or self.image_size!=224:
            raise ValueError("Training configuration outside safe baseline limits")

def _digest(path: Path) -> str:
    h=hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b""): h.update(chunk)
    return h.hexdigest()

def _load_release(path: str|Path) -> dict[str,Any]:
    from ai.inspection.dataset.validation import validate_manifest
    manifest=json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_manifest(manifest).model_dump(mode="json")

def _record_counts(records: list[dict[str,Any]]) -> dict[str,dict[str,int]]:
    return {split:{category:sum(r.get("split")==split and r.get("category_id")==category for r in records)
                   for category in sorted({r.get("category_id") for r in records if r.get("category_id")!="UNCERTAIN"})}
            for split in ("training","validation","testing")}

def _require_framework():
    try:
        import torch
        import torchvision
    except ImportError as exc:
        raise RuntimeError("Install backend/requirements-vision.txt and a compatible torchvision build before training") from exc
    return torch,torchvision

def train_baseline(*, manifest_path: str|Path, images_root: str|Path, output_root: str|Path,
                   model_version: str, pretrained_checkpoint: str|Path,
                   pretrained_sha256: str, pretrained_source: str, pretrained_license: str,
                   config: TrainingConfig|None=None, thresholds: ReadinessThresholds|None=None) -> dict[str,Any]:
    """Train only after readiness; reads train+validation, never opens testing images."""
    from ai.inspection.taxonomy import BY_ID
    manifest=_load_release(manifest_path); records=manifest["records"]; version=manifest["dataset_version"]
    labels_present=sorted({r["category_id"] for r in records if r["category_id"]!="UNCERTAIN"})
    labels_present.sort(key=lambda label:(label!="LEAKAGE",label))
    readiness=assess_readiness(records,categories=labels_present or ["LEAKAGE"],thresholds=thresholds)
    if readiness["status"]!="READY_FOR_BASELINE_TRAINING": raise TrainingBlocked(readiness)
    ready=[label for label in labels_present if readiness["categories"][label]["status"]=="READY_FOR_BASELINE_TRAINING"]
    if len(ready)<2:
        raise TrainingBlocked({**readiness,"status":"NOT_READY","reasons":[*readiness["reasons"],
            "A supervised classifier needs at least two sufficiently represented categories; a one-class softmax would always return its only class. Add independently verified negative-category examples; do not treat UNCERTAIN as a damage class."]})
    if "LEAKAGE" not in ready:
        raise TrainingBlocked({**readiness,"status":"NOT_READY","reasons":[*readiness["reasons"],"The initial Phase 3C experiment is leakage-focused; leakage does not meet readiness thresholds."]})
    cfg=config or TrainingConfig()
    checkpoint=Path(pretrained_checkpoint)
    if not checkpoint.is_file(): raise ValueError("Use a locally supplied, licensed pretrained checkpoint; network downloads are disabled")
    if not pretrained_source.strip() or not pretrained_license.strip(): raise ValueError("Pretrained weight source and license must be documented")
    if not re.fullmatch(r"[a-fA-F0-9]{64}",pretrained_sha256) or _digest(checkpoint)!=pretrained_sha256.lower():
        raise ValueError("Pretrained checkpoint SHA-256 is missing or does not match")
    experiment_id=f"mobilenet-v3-small-{version}-{model_version}"
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,120}",experiment_id): raise ValueError("Unsafe experiment version")
    torch,torchvision=_require_framework()
    root=Path(output_root); experiment=root/experiment_id
    if experiment.exists(): raise FileExistsError("Experiment output already exists; use a new version")
    experiment.mkdir(parents=True)
    random.seed(cfg.seed)
    import cv2, numpy as np, PIL
    np.random.seed(cfg.seed); torch.manual_seed(cfg.seed)
    torch.use_deterministic_algorithms(True,warn_only=True)
    try:
        torch.set_num_threads(min(4,max(1,torch.get_num_threads())))
    except RuntimeError: pass
    model=torchvision.models.mobilenet_v3_small(weights=None)
    last=model.classifier[-1]
    model.classifier[-1]=torch.nn.Linear(last.in_features,len(ready))
    loaded=torch.load(checkpoint,map_location="cpu",weights_only=True)
    state=loaded.get("state_dict",loaded) if isinstance(loaded,dict) else loaded
    state={key.removeprefix("module."):value for key,value in state.items()}
    compatible={key:value for key,value in state.items() if key in model.state_dict() and model.state_dict()[key].shape==value.shape}
    if not compatible: raise ValueError("Pretrained checkpoint has no compatible MobileNetV3-small parameters")
    model.load_state_dict(compatible,strict=False)
    for parameter in model.features.parameters(): parameter.requires_grad=False
    device=torch.device("cpu"); model.to(device)
    class_index={label:i for i,label in enumerate(ready)}
    root_images=Path(images_root).resolve()
    from PIL import Image
    import numpy as np
    from torch.utils.data import Dataset,DataLoader
    class SplitDataset(Dataset):
        def __init__(self, split):
            self.rows=[row for row in records if row["split"]==split and row["category_id"] in class_index]
            if not self.rows: raise ValueError(f"No {split} rows for selected categories")
        def __len__(self): return len(self.rows)
        def __getitem__(self,index):
            row=self.rows[index]
            image_path=(root_images/Path(*Path(row["image_path"].replace("\\","/")).parts)).resolve()
            if root_images not in image_path.parents: raise ValueError("Dataset image path escaped images root")
            with Image.open(image_path) as image: rgb=image.convert("RGB").resize((224,224),Image.Resampling.BILINEAR)
            array=np.asarray(rgb,dtype=np.float32)/255.0
            tensor=torch.from_numpy(array.transpose(2,0,1).copy())
            mean=tensor.new_tensor([.485,.456,.406]).view(3,1,1)
            std=tensor.new_tensor([.229,.224,.225]).view(3,1,1)
            return (tensor-mean)/std,class_index[row["category_id"]]
    train_ds=SplitDataset("training"); validation_ds=SplitDataset("validation")
    generator=torch.Generator().manual_seed(cfg.seed)
    train_loader=DataLoader(train_ds,batch_size=cfg.batch_size,shuffle=True,generator=generator,num_workers=0)
    validation_loader=DataLoader(validation_ds,batch_size=cfg.batch_size,shuffle=False,num_workers=0)
    counts={label:sum(row["category_id"]==label and row["split"]=="training" for row in records) for label in ready}
    weights=torch.tensor([len(train_ds)/max(1,len(ready)*counts[label]) for label in ready],dtype=torch.float32)
    optimizer=torch.optim.AdamW((p for p in model.parameters() if p.requires_grad),lr=cfg.learning_rate)
    loss_fn=torch.nn.CrossEntropyLoss(weight=weights)
    logs=[]; best_score=-1.0; best_state=None
    for epoch in range(cfg.epochs):
        model.train(); loss_sum=0.0; examples=0
        for inputs,targets in train_loader:
            optimizer.zero_grad(set_to_none=True); logits=model(inputs); loss=loss_fn(logits,targets)
            loss.backward(); optimizer.step(); loss_sum+=float(loss.item())*len(targets); examples+=len(targets)
        model.eval(); truths=[]; predictions=[]
        with torch.inference_mode():
            for inputs,targets in validation_loader:
                output=model(inputs); predictions.extend(output.argmax(dim=1).tolist()); truths.extend(targets.tolist())
        f1s=[]
        for class_id in range(len(ready)):
            tp=sum(t==class_id and p==class_id for t,p in zip(truths,predictions))
            fp=sum(t!=class_id and p==class_id for t,p in zip(truths,predictions))
            fn=sum(t==class_id and p!=class_id for t,p in zip(truths,predictions))
            f1s.append(2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0.0)
        macro_f1=sum(f1s)/len(f1s) if f1s else 0.0
        logs.append({"epoch":epoch+1,"training_loss":loss_sum/max(1,examples),"validation_macro_f1":macro_f1})
        if macro_f1>best_score:
            best_score=macro_f1; best_state={key:value.detach().cpu().clone() for key,value in model.state_dict().items()}
    model.load_state_dict(best_state); model.eval()
    scripted=torch.jit.script(model)
    artifact=experiment/"model.ts"; torch.jit.save(scripted,str(artifact))
    metadata={"experiment_id":experiment_id,"model_name":"MobileNetV3-Small JalRakshak baseline",
        "model_version":model_version,"architecture":"torchvision.mobilenet_v3_small",
        "task_type":"image_classification","supported_categories":ready,"dataset_version":version,
        "training_config":asdict(cfg),"optimizer":"AdamW","loss":"class-weighted CrossEntropyLoss",
        "feature_extractor_frozen":True,"selection_metric":"validation macro F1 (test split unopened)",
        "split_counts":_record_counts(records),
        "manifest_sha256":_digest(Path(manifest_path)),
        "split_record_sha256":{split:hashlib.sha256(json.dumps(sorted(
            (row["image_id"],row["content_sha256"]) for row in records if row["split"]==split),separators=(",",":")).encode()).hexdigest()
            for split in ("training","validation","testing")},
        "preprocessing":{"size":[224,224],"color":"RGB","scale":"[0,1]","mean":[.485,.456,.406],"std":[.229,.224,.225]},
        "pretrained_weights":{"source":pretrained_source,"license":pretrained_license,"sha256":pretrained_sha256.lower()},
        "dependencies":{"python":platform.python_version(),"torch":torch.__version__,
            "torchvision":torchvision.__version__,"pillow":PIL.__version__,"numpy":np.__version__,"opencv":cv2.__version__},
        "validation_epoch_logs":logs,"selected_validation_macro_f1":best_score,
        "test_split_read_during_training":False,"created_at":datetime.now(timezone.utc).isoformat(),
        "artifact_sha256":_digest(artifact),"status":"TRAINED_NOT_EVALUATED"}
    from ai.inspection.evaluation.registry import append_candidate,attach_artifact,create_candidate,transition_candidate
    candidate=create_candidate(name=metadata["model_name"],version=model_version,architecture=metadata["architecture"],
        task_type="image_classification",categories=ready,dataset_version=version,training_config=metadata["training_config"])
    candidate=transition_candidate(candidate,"TRAINED")
    candidate=attach_artifact(candidate,artifact)
    candidate.update(evaluation_status="NOT_EVALUATED",approval_status="NOT_APPROVED",
        training_metadata={k:v for k,v in metadata.items() if k!="artifact_sha256"})
    append_candidate(root/"registry.jsonl",candidate)
    (experiment/"training.json").write_text(json.dumps(metadata,indent=2,sort_keys=True),encoding="utf-8")
    return {"experiment_id":experiment_id,"artifact_sha256":metadata["artifact_sha256"],
        "registry_model_id":candidate["model_id"],"status":metadata["status"],"training_metadata":metadata}

def evaluate_test_split(*, artifact_path: str|Path, artifact_sha256: str,
                        manifest_path: str|Path, images_root: str|Path,
                        model_id: str, model_version: str, supported_categories: list[str],
                        report_path: str|Path, thresholds: ReadinessThresholds|None=None) -> dict[str,Any]:
    """Run final held-out evaluation only; emits image IDs, never image paths or pixels."""
    from ai.inspection.dataset.validation import validate_manifest
    from ai.inspection.evaluation.metrics import classification_report
    from ai.inspection.taxonomy import BY_ID
    torch,_=_require_framework()
    artifact=Path(artifact_path)
    if not artifact.is_file() or _digest(artifact)!=artifact_sha256.lower(): raise ValueError("Model artifact SHA-256 mismatch")
    manifest=_load_release(manifest_path); validated=validate_manifest(manifest)
    labels=list(supported_categories)
    if not labels or len(set(labels))!=len(labels) or any(label not in BY_ID or label=="UNCERTAIN" for label in labels):
        raise ValueError("Supported categories must match the trained model class order")
    readiness=assess_readiness(manifest["records"],categories=labels,thresholds=thresholds,model_status="TRAINED")
    if readiness["status"]!="READY_FOR_EVALUATION": raise TrainingBlocked(readiness)
    records=[row.model_dump(mode="json") for row in validated.records if row.split=="testing" and row.category_id in labels]
    test_rows=[row for row in manifest["records"] if row["split"]=="testing" and row["category_id"] in labels]
    if not test_rows: raise ValueError("No held-out testing records are available")
    target=Path(report_path)
    if target.exists(): raise FileExistsError("Evaluation report already exists; preserve previous experiment evidence")
    target.parent.mkdir(parents=True,exist_ok=True)
    lock=target.with_suffix(target.suffix+".test.lock")
    with lock.open("x",encoding="utf-8") as stream:
        stream.write(json.dumps({"model_id":model_id,"dataset_version":manifest["dataset_version"],
            "artifact_sha256":artifact_sha256.lower(),"started_at":datetime.now(timezone.utc).isoformat()}))
    model=torch.jit.load(str(artifact),map_location="cpu"); model.eval()
    import numpy as np
    from PIL import Image
    root=Path(images_root).resolve(); truths=[]; predictions=[]; latencies=[]; error_ids=[]
    mean=np.array([.485,.456,.406],dtype=np.float32).reshape(3,1,1)
    std=np.array([.229,.224,.225],dtype=np.float32).reshape(3,1,1)
    with torch.inference_mode():
        for row in test_rows:
            path=(root/Path(*Path(row["image_path"].replace("\\","/")).parts)).resolve()
            if root not in path.parents: raise ValueError("Test image path escaped images root")
            with Image.open(path) as image: image=image.convert("RGB").resize((224,224),Image.Resampling.BILINEAR)
            tensor=torch.from_numpy(((np.asarray(image,dtype=np.float32)/255.0).transpose(2,0,1)-mean)/std).unsqueeze(0)
            start=time.perf_counter(); result=model(tensor); latencies.append((time.perf_counter()-start)*1000)
            pred=labels[int(result.argmax(1).item())]; truth=row["category_id"]
            truths.append(truth); predictions.append(pred)
            if truth!=pred: error_ids.append({"image_id":row["image_id"],"true_category":truth,"predicted_category":pred})
    report=classification_report(y_true=truths,y_pred=predictions,labels=labels,dataset_version=manifest["dataset_version"],
        model_id=model_id,model_version=model_version,inference_ms=latencies,model_size_bytes=artifact.stat().st_size,
        records=records)
    report["model_artifact_sha256"]=artifact_sha256.lower()
    report["report_location"]=str(target.resolve())
    report["class_definitions"]={label:BY_ID[label].description for label in labels}
    report["testing_class_support"]={label:truths.count(label) for label in labels}
    report["misclassified_image_ids_private"] = error_ids
    target.write_text(json.dumps(report,indent=2,sort_keys=True),encoding="utf-8")
    return report

