"""Private, non-extracting ZIP intake and append-only rights decisions."""
from __future__ import annotations
import csv, hashlib, io, json, os, re, stat, threading, uuid, zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any
from PIL import Image, UnidentifiedImageError
from ai.inspection.dataset.workflow import _phash
from ai.inspection.preprocessing.image_quality import assess_image_quality

RIGHTS_STATES={"PENDING_VERIFICATION","VERIFIED","REJECTED","EXPIRED","REVOKED"}
IMAGE_TYPES={".jpg":"image/jpeg",".jpeg":"image/jpeg",".png":"image/png",".webp":"image/webp"}
_DEFAULTS={"max_archive_bytes":100*1024*1024,"max_uncompressed_bytes":500*1024*1024,
          "max_archive_entries":2001,"max_images":1000,"max_file_bytes":10*1024*1024,"max_metadata_bytes":5*1024*1024,
          "max_pixels":30_000_000,"max_dimension":8000,"max_compression_ratio":100}
DEFAULT_MAX_ARCHIVE_BYTES=_DEFAULTS["max_archive_bytes"]
_LOCK=threading.Lock()
_ZERO_HASH="0"*64

def _read_rights_events(path: Path) -> list[dict[str,Any]]:
    if not path.exists(): return []
    events=[]; previous=_ZERO_HASH
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip(): continue
        event=json.loads(line); recorded=event.pop("event_sha256",None)
        if event.get("previous_event_sha256")!=previous: raise ValueError("rights ledger hash chain is invalid")
        digest=hashlib.sha256(json.dumps(event,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()
        if recorded!=digest: raise ValueError("rights ledger event integrity check failed")
        event["event_sha256"]=recorded; events.append(event); previous=recorded
    return events

def _rejected_archive(reason: str) -> dict[str,Any]:
    return {"dataset_version":None,"total_submitted_files":0,"successfully_imported":0,
        "rejected_files":[{"file":"archive","reason":reason}],"duplicate_images":0,
        "invalid_image_files":1,"missing_metadata":0,"missing_rights_information":0,
        "images_requiring_human_review":[],"imported_records":[],"training_eligible_images":0}

def _member_name(name: str) -> str:
    posix=PurePosixPath(name.replace("\\","/")); win=PureWindowsPath(name)
    if "\x00" in name or posix.is_absolute() or win.is_absolute() or win.drive or any(part in {"..",""} for part in posix.parts):
        raise ValueError("unsafe archive path")
    if any(ord(char)<32 for char in name): raise ValueError("control characters in archive path")
    return posix.as_posix()

def _read_bounded(archive: zipfile.ZipFile, info: zipfile.ZipInfo, limit: int) -> bytes:
    output=io.BytesIO()
    with archive.open(info,"r") as stream:
        while True:
            chunk=stream.read(min(64*1024,limit-output.tell()+1))
            if not chunk: break
            output.write(chunk)
            if output.tell()>limit: raise ValueError("archive entry exceeded its decompressed byte limit")
    return output.getvalue()

def _metadata_from_archive(archive: zipfile.ZipFile, entries: dict[str,zipfile.ZipInfo], max_bytes: int) -> tuple[str,list[dict[str,Any]]]:
    candidates=[name for name in entries if PurePosixPath(name).name.casefold() in {"manifest.json","manifest.csv"}]
    if len(candidates)!=1: raise ValueError("archive must contain exactly one root manifest.json or manifest.csv")
    name=candidates[0]
    if "/" in name or entries[name].file_size>max_bytes: raise ValueError("manifest must be at the archive root and within the size limit")
    raw=_read_bounded(archive,entries[name],max_bytes)
    if name.casefold().endswith(".json"):
        payload=json.loads(raw.decode("utf-8"))
        version=payload.get("dataset_version")
        rows=payload.get("records")
        if not isinstance(rows,list): raise ValueError("JSON manifest records must be an array")
    else:
        parsed=list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
        rows=[]
        version=None
        for row in parsed:
            if version is None: version=row.get("dataset_version")
            elif row.get("dataset_version")!=version: raise ValueError("CSV rows must use one dataset_version")
            rows.append(row)
    if not isinstance(version,str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}",version):
        raise ValueError("dataset_version is missing or unsafe")
    return version,rows

def _validate_metadata(row: dict[str,Any], version: str, uploader: str) -> tuple[dict[str,Any],list[str]]:
    required=("source_organization","source_type","source_reference","source_license","permission_reference","intended_usage","group_id")
    item=dict(row)
    item["permission_reference"]=item.get("permission_reference") or item.get("source_permission_reference")
    item["source_type"]=item.get("source_type") or item.get("image_source")
    missing=[key for key in required if not isinstance(item.get(key),str) or not str(item[key]).strip()]
    field_limits={"source_organization":180,"source_type":50,"source_reference":500,
        "source_license":200,"permission_reference":500,"intended_usage":500,"group_id":160}
    for field,limit in field_limits.items():
        if isinstance(item.get(field),str) and len(item[field])>limit:
            missing.append(f"{field} exceeds the {limit}-character limit")
    item["dataset_version"]=version
    for field in ("source_organization","source_reference","source_license","permission_reference"):
        if isinstance(row.get(field),str) and row[field].strip().casefold() in {"unknown","unverified","none","n/a"}:
            missing.append(f"{field} is not verified metadata")
    allowed_sources={"municipal_water_department","jal_board","rural_water_supply","public_works","authorized_field_team","approved_research","citizen_complaint","department_owned","approved_public"}
    if item.get("source_type") not in allowed_sources: missing.append("source_type is not an approved source category")
    item["permission_verification_status"]="PENDING_VERIFICATION"
    item["source_verification_status"]="PENDING_VERIFICATION"
    if row.get("responsible_uploader") and row.get("responsible_uploader")!=uploader:
        missing.append("responsible_uploader does not match the supplied import operator reference")
    item["responsible_uploader"]=uploader
    item["acquired_at"]=datetime.now(timezone.utc).isoformat()
    restrictions=item.get("restrictions",[])
    if isinstance(restrictions,str): restrictions=[x.strip() for x in restrictions.split(";") if x.strip()]
    if not isinstance(restrictions,list) or any(not isinstance(x,str) for x in restrictions):
        missing.append("restrictions must be a string list or semicolon-separated string")
    if isinstance(restrictions,list) and any(len(value)>500 for value in restrictions):
        missing.append("restriction text exceeds the 500-character limit")
    if isinstance(item.get("consent_reference"),str) and len(item["consent_reference"])>500:
        missing.append("consent_reference exceeds the 500-character limit")
    item["restrictions"]=restrictions if isinstance(restrictions,list) else []
    if item.get("source_type")=="citizen_complaint":
        if item.get("consent_status")!="documented" or not item.get("consent_reference"):
            missing.append("citizen images require purpose-specific consent_status=documented and consent_reference")
    return item,missing

def _restricted_directory(path: Path) -> Path:
    path.mkdir(parents=True,exist_ok=True)
    resolved=path.resolve()
    try: os.chmod(resolved,0o700)
    except OSError: pass
    return resolved

def import_zip(archive_bytes: bytes, *, storage_root: str|Path, records_file: str|Path,
               uploader_id: str, limits: dict[str,int]|None=None,
               existing_records: list[dict[str,Any]]|None=None,
               allowed_organizations: set[str]|None=None) -> dict[str,Any]:
    """Validate and privately store eligible image payloads without extracting ZIP paths.

    Rights remain PENDING_VERIFICATION regardless of submitted metadata. Import means
    safe intake only; it never implies rights approval, annotation, or release eligibility.
    """
    cfg={**_DEFAULTS,**(limits or {})}
    if len(archive_bytes)>cfg["max_archive_bytes"]: return _rejected_archive("archive exceeds configured compressed size limit")
    if not uploader_id.strip(): raise ValueError("authenticated uploader identity is required")
    try: archive=zipfile.ZipFile(io.BytesIO(archive_bytes))
    except (zipfile.BadZipFile, OSError): return _rejected_archive("invalid or corrupt ZIP archive")
    with archive:
        infos=archive.infolist(); entries={}; rejections=[]
        if len(infos)>cfg["max_archive_entries"]: return _rejected_archive("archive exceeds configured entry-count limit")
        submitted_count=sum(1 for info in infos if not info.is_dir())
        for info in infos:
            try: name=_member_name(info.filename)
            except ValueError as exc:
                rejections.append({"file":Path(info.filename).name[:120],"reason":str(exc)}); continue
            if name in entries:
                rejections.append({"file":Path(name).name[:120],"reason":"duplicate archive path"}); continue
            mode=(info.external_attr>>16)&0xFFFF
            if stat.S_ISLNK(mode):
                rejections.append({"file":Path(name).name[:120],"reason":"symbolic links are not permitted"}); continue
            if info.is_dir(): continue
            file_type=stat.S_IFMT(mode)
            if file_type not in {0,stat.S_IFREG}:
                rejections.append({"file":Path(name).name[:120],"reason":"special archive entries are not permitted"}); continue
            if info.flag_bits&0x1:
                rejections.append({"file":Path(name).name[:120],"reason":"encrypted ZIP entries are not supported"}); continue
            if info.file_size>cfg["max_file_bytes"] and PurePosixPath(name).suffix.casefold() in IMAGE_TYPES:
                rejections.append({"file":Path(name).name[:120],"reason":"image exceeds per-file byte limit"}); continue
            if info.file_size and (info.compress_size==0 or info.file_size/max(info.compress_size,1)>cfg["max_compression_ratio"]):
                rejections.append({"file":Path(name).name[:120],"reason":"compression ratio exceeds limit"}); continue
            entries[name]=info
        total_unpacked=sum(info.file_size for info in entries.values())
        if total_unpacked>cfg["max_uncompressed_bytes"]: return _rejected_archive("archive exceeds configured uncompressed size limit")
        try: version,metadata_rows=_metadata_from_archive(archive,entries,cfg["max_metadata_bytes"])
        except (ValueError,UnicodeError,json.JSONDecodeError,csv.Error) as exc: return _rejected_archive(str(exc)[:200])
        manifest_name=next(name for name in entries if PurePosixPath(name).name.casefold() in {"manifest.json","manifest.csv"})
        submitted_count=sum(1 for info in infos if not info.is_dir() and info.filename.replace("\\","/")!=manifest_name)
        for name in entries:
            if name!=manifest_name and PurePosixPath(name).suffix.casefold() not in IMAGE_TYPES:
                rejections.append({"file":Path(name).name[:120],"reason":"unsupported archive file type"})
        image_infos=[(name,info) for name,info in entries.items() if PurePosixPath(name).suffix.casefold() in IMAGE_TYPES]
        if submitted_count>cfg["max_images"]: return _rejected_archive("archive exceeds configured image-count limit")
        row_map={}
        for row in metadata_rows:
            try: key=_member_name(str(row.get("image_path","")))
            except ValueError: key=str(row.get("image_path",""))
            if key in row_map: rejections.append({"file":Path(key).name[:120],"reason":"duplicate metadata entry"})
            else: row_map[key]=row
        listed={name for name,_ in image_infos}
        for missing in sorted(listed-set(row_map)): rejections.append({"file":Path(missing).name[:120],"reason":"missing image metadata"})
        for extra in sorted(set(row_map)-listed): rejections.append({"file":Path(extra).name[:120],"reason":"metadata references a missing image"})
        root=_restricted_directory(Path(storage_root))
        records_path=Path(records_file)
        records_path.parent.mkdir(parents=True,exist_ok=True)
        try: os.chmod(records_path.parent.resolve(),0o700)
        except OSError: pass
        existing=list(existing_records or [])
        if records_path.exists():
            existing.extend(json.loads(line) for line in records_path.read_text(encoding="utf-8").splitlines() if line.strip())
        known_hashes={str(item.get("content_sha256")) for item in existing if item.get("content_sha256")}
        known_phashes=[(int(str(item["perceptual_hash"]),16),str(item.get("image_id"))) for item in existing if item.get("perceptual_hash") and re.fullmatch(r"[a-fA-F0-9]{16}",str(item["perceptual_hash"]))]
        imported=[]; duplicate_count=0; near_duplicate_count=0; actual_uncompressed=entries[manifest_name].file_size
        invalid_count=sum(1 for item in rejections if item.get("file")!="archive" and "missing image metadata" not in item.get("reason", ""))
        missing_metadata=0; missing_rights=0; manual=[]
        version_dir=root/version
        if version_dir.exists(): return _rejected_archive("dataset version already exists; create a new immutable version")
        version_dir.mkdir(mode=0o700)
        version_dir=version_dir.resolve()
        for name,info in image_infos:
            row=row_map.get(name)
            if row is None: missing_metadata+=1; invalid_count+=1; continue
            metadata,missing=_validate_metadata(row,version,uploader_id)
            if allowed_organizations is not None and str(metadata.get("source_organization","")).casefold() not in {value.casefold() for value in allowed_organizations}:
                missing.append("source organization is outside the import operator's authorized scope")
            if missing:
                missing_metadata+=1
                if any(any(token in reason.casefold() for token in ("right","license","permission","consent","source_reference")) for reason in missing): missing_rights+=1
                rejections.append({"file":Path(name).name[:120],"reason":"; ".join(missing)})
                continue
            try:
                data=_read_bounded(archive,info,cfg["max_file_bytes"])
                actual_uncompressed+=len(data)
                if actual_uncompressed>cfg["max_uncompressed_bytes"]: raise ValueError("archive exceeds configured total decompressed byte limit")
                suffix=PurePosixPath(name).suffix.casefold()
                if data.startswith((b"PK\x03\x04",b"PK\x05\x06",b"PK\x07\x08")):
                    raise ValueError("nested archives are not permitted")
                image=Image.open(io.BytesIO(data))
                image.verify()
                image=Image.open(io.BytesIO(data))
                width,height=image.size
                fmt=(image.format or "").upper()
                if fmt not in {"JPEG","PNG","WEBP"}: raise ValueError("unsupported image format")
                if width<32 or height<32 or width>cfg["max_dimension"] or height>cfg["max_dimension"] or width*height>cfg["max_pixels"]: raise ValueError("image dimensions outside configured limits")
                if Image.MIME.get(fmt)!=IMAGE_TYPES[suffix]: raise ValueError("extension does not match decoded image content")
                image.load()
                digest=hashlib.sha256(data).hexdigest()
                phash=_phash(data)
                if digest in known_hashes:
                    duplicate_count+=1
                    rejections.append({"file":Path(name).name[:120],"reason":"exact duplicate content"})
                    continue
                near_match=next(((previous,image_id) for previous,image_id in known_phashes if (int(phash,16)^previous).bit_count()<=4),None)
                quality=assess_image_quality(data)
                image_id=str(uuid.uuid4()); storage_name=f"{image_id}{suffix}"
                target=(version_dir/storage_name).resolve()
                if version_dir not in target.parents: raise ValueError("invalid generated storage path")
                with target.open("xb") as output: output.write(data)
                try: os.chmod(target,0o600)
                except OSError: pass
                metadata.update(image_id=image_id,storage_key=f"{version}/{storage_name}",image_path=f"{version}/{storage_name}",content_sha256=digest,
                    perceptual_hash=phash,image_width=width,image_height=height,content_type=IMAGE_TYPES[suffix],
                    annotation_status="PENDING",category_id=None,permission_verification_status="PENDING_VERIFICATION",
                    quality_assessment=quality.as_dict())
                if near_match:
                    duplicate_count+=1; near_duplicate_count+=1
                    metadata.update(near_duplicate_of=near_match[1],near_duplicate_review_status="PENDING")
                manual.append({"image_id":image_id,"review_types":["rights_verification","annotation"]+
                    (["image_quality"] if quality.is_usable is not True else [])+
                    (["near_duplicate_review"] if near_match else []),"warnings":quality.warnings})
                if metadata["permission_reference"].strip().casefold() in {"unknown","unverified","none"} or metadata["source_license"].strip().casefold() in {"unknown","unverified","none"}:
                    missing_rights+=1
                imported.append(metadata); known_hashes.add(digest); known_phashes.append((int(phash,16),image_id))
            except (UnidentifiedImageError, OSError, ValueError, zipfile.BadZipFile) as exc:
                invalid_count+=1
                rejections.append({"file":Path(name).name[:120],"reason":str(exc)[:200] or f"invalid image ({type(exc).__name__})"})
        if imported:
            with _LOCK:
                with records_path.open("a",encoding="utf-8") as ledger:
                    for row in imported: ledger.write(json.dumps(row,sort_keys=True)+"\n")
        # Avoid returning local storage keys or absolute paths as report fields.
        sanitized=[{"image_id":row["image_id"],"source_organization":row["source_organization"],
                    "rights_status":row["permission_verification_status"],"annotation_status":row["annotation_status"]}
                   for row in imported]
        return {"dataset_version":version,"total_submitted_files":submitted_count,"successfully_imported":len(imported),
            "rejected_files":rejections,"duplicate_images":duplicate_count,"suspected_near_duplicates":near_duplicate_count,
            "invalid_image_files":invalid_count,
            "missing_metadata":missing_metadata,"missing_rights_information":missing_rights,
            "images_requiring_human_review":manual,"imported_records":sanitized,
            "training_eligible_images":0}

def import_zip_file(archive_path: str|Path, **kwargs) -> dict[str,Any]:
    """Check compressed size before reading a local archive into memory."""
    path=Path(archive_path)
    try:
        size=path.stat().st_size
        if size>_DEFAULTS["max_archive_bytes"]: return _rejected_archive("archive exceeds configured compressed size limit")
        return import_zip(path.read_bytes(),**kwargs)
    except OSError:
        return _rejected_archive("archive file is unavailable")

def append_rights_decision(ledger_path: str|Path, *, image_id: str, actor_id: str, status: str,
                           reason: str, reference: str, records_file: str|Path,
                           at: datetime|None=None) -> dict[str,Any]:
    """Append a rights/audit event; never edits historical events or source files."""
    if status not in RIGHTS_STATES: raise ValueError("invalid rights state")
    if not actor_id.strip() or not reason.strip() or not reference.strip(): raise ValueError("actor, decision reason and evidence reference are required")
    records_path=Path(records_file)
    if not records_path.is_file(): raise ValueError("dataset intake record file is unavailable")
    known_ids={json.loads(line).get("image_id") for line in records_path.read_text(encoding="utf-8").splitlines() if line.strip()}
    if image_id not in known_ids: raise ValueError("rights decisions require an image present in the private intake registry")
    path=Path(ledger_path)
    events=_read_rights_events(path)
    history=[event for event in events if event["image_id"]==image_id]
    current=history[-1]["status"] if history else "PENDING_VERIFICATION"
    allowed={"PENDING_VERIFICATION":{"VERIFIED","REJECTED","EXPIRED","REVOKED"},
             "VERIFIED":{"EXPIRED","REVOKED","REJECTED"},"REJECTED":{"PENDING_VERIFICATION"},
             "EXPIRED":{"PENDING_VERIFICATION","REVOKED"},"REVOKED":{"PENDING_VERIFICATION"}}
    if status not in allowed[current]: raise ValueError(f"invalid rights transition {current} -> {status}")
    previous=events[-1]["event_sha256"] if events else _ZERO_HASH
    event={"event_id":str(uuid.uuid4()),"image_id":image_id,"status":status,"actor_id":actor_id,
           "reason":reason,"evidence_reference":reference,"timestamp":(at or datetime.now(timezone.utc)).isoformat(),
           "previous_event_sha256":previous}
    event["event_sha256"]=hashlib.sha256(json.dumps(event,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()
    path.parent.mkdir(parents=True,exist_ok=True)
    try: os.chmod(path.parent.resolve(),0o700)
    except OSError: pass
    with _LOCK:
        with path.open("a",encoding="utf-8") as stream: stream.write(json.dumps(event,sort_keys=True)+"\n")
    return event

def effective_rights_status(ledger_path: str|Path, image_id: str) -> str:
    path=Path(ledger_path)
    if not path.exists(): return "PENDING_VERIFICATION"
    current="PENDING_VERIFICATION"
    for event in _read_rights_events(path):
        if event["image_id"]==image_id: current=event["status"]
    return current

def append_near_duplicate_decision(ledger_path: str|Path, *, image_id: str,
                                   reviewer_id: str, decision: str, reason: str,
                                   records_file: str|Path,
                                   at: datetime|None=None) -> dict[str,Any]:
    """Record human resolution for a near duplicate without editing past history."""
    if decision not in {"DISTINCT","SAME_IMAGE"}: raise ValueError("decision must be DISTINCT or SAME_IMAGE")
    if not reviewer_id.strip() or not reason.strip(): raise ValueError("reviewer and rationale are required")
    registry=Path(records_file)
    rows=[json.loads(line) for line in registry.read_text(encoding="utf-8").splitlines() if line.strip()] if registry.is_file() else []
    record=next((row for row in rows if row.get("image_id")==image_id),None)
    if record is None or not record.get("near_duplicate_of"): raise ValueError("image has no registered near-duplicate candidate")
    target=Path(ledger_path); events=_read_rights_events(target)
    previous=events[-1]["event_sha256"] if events else _ZERO_HASH
    event={"event_id":str(uuid.uuid4()),"image_id":image_id,
        "status":"RESOLVED" if decision=="DISTINCT" else "DUPLICATE","decision":decision,
        "reviewer_id":reviewer_id,"reason":reason,"related_image_id":record["near_duplicate_of"],
        "timestamp":(at or datetime.now(timezone.utc)).isoformat(),"previous_event_sha256":previous}
    event["event_sha256"]=hashlib.sha256(json.dumps(event,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()
    target.parent.mkdir(parents=True,exist_ok=True)
    try: os.chmod(target.parent.resolve(),0o700)
    except OSError: pass
    with _LOCK:
        with target.open("a",encoding="utf-8") as stream: stream.write(json.dumps(event,sort_keys=True)+"\n")
    return event

def release_manifest_records(records_file: str|Path, rights_ledger: str|Path,
                             annotation_ledger: str|Path|None=None,
                             duplicate_review_ledger: str|Path|None=None,
                             dataset_version: str|None=None) -> list[dict[str,Any]]:
    """Build candidate rows from intake; only current verified training rights pass.

    This does not approve annotations or create splits. Revoked/expired rights are
    reflected immediately in every subsequent release attempt.
    """
    if not dataset_version: raise ValueError("Select one explicit immutable dataset_version for a release")
    path=Path(records_file)
    if not path.is_file(): return []
    output=[]; annotation_cases={}; duplicate_decisions={}
    if annotation_ledger and Path(annotation_ledger).is_file():
        for line in Path(annotation_ledger).read_text(encoding="utf-8").splitlines():
            if line.strip():
                case=json.loads(line); annotation_cases[case["image_id"]]=case
    if duplicate_review_ledger and Path(duplicate_review_ledger).is_file():
        for event in _read_rights_events(Path(duplicate_review_ledger)):
            duplicate_decisions[event["image_id"]]=event
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip(): continue
        row=json.loads(line)
        if dataset_version and row.get("dataset_version")!=dataset_version: continue
        rights=effective_rights_status(rights_ledger,row["image_id"])
        restrictions=row.get("restrictions",[])
        intended=row.get("intended_usage","")
        duplicate=duplicate_decisions.get(row["image_id"],{})
        duplicate_status=duplicate.get("status",row.get("near_duplicate_review_status"))
        duplicate_resolved=not row.get("near_duplicate_of") or duplicate_status=="RESOLVED"
        permitted=rights=="VERIFIED" and "training" in str(intended).casefold() and not restrictions and duplicate_resolved
        image_source="citizen_complaint" if row.get("source_type")=="citizen_complaint" else ("approved_public" if row.get("source_type") in {"approved_research","approved_public"} else "department_owned")
        case=annotation_cases.get(row["image_id"],{})
        submissions=case.get("submissions",[])
        labels={item.get("category_id") for item in submissions}
        verified_annotation=case.get("task_status")=="VERIFIED" and len(submissions)>=2 and (len(labels)==1 or bool(case.get("adjudication")))
        category=(case.get("adjudication") or {}).get("category_id") if verified_annotation else None
        if verified_annotation and category is None and len(labels)==1: category=next(iter(labels))
        history=case.get("history",[])
        final_event=next((event for event in reversed(history) if event.get("event") in {"INDEPENDENT_REVIEW","ADJUDICATED"}),None)
        first_annotation=next((event for event in history if event.get("event")=="ANNOTATION_SUBMITTED"),None)
        output.append({**row,"permission_verification_status":rights,
            "source_verification_status":"VERIFIED" if rights=="VERIFIED" else rights,
            "usage_rights_status":"approved" if permitted else "pending",
            "image_source":image_source,
            "consent_status":"documented" if row.get("consent_status")=="documented" else "missing",
            "source_permission_reference":row.get("permission_reference"),
            "category_id":category,
            "annotation_status":"approved" if verified_annotation else "pending",
            "annotator_id":first_annotation.get("actor_id") if first_annotation else None,
            "annotation_timestamp":first_annotation.get("timestamp") if first_annotation else None,
            "reviewer_id":final_event.get("actor_id") if final_event else None,
            "review_timestamp":final_event.get("timestamp") if final_event else None,
            "annotation_history":history,
            "near_duplicate_review_status":duplicate_status,
            "near_duplicate_review_reason":duplicate.get("reason",row.get("near_duplicate_review_reason")),
            "exclusion_reason":"confirmed duplicate" if duplicate_status=="DUPLICATE" else row.get("exclusion_reason")})
    return output

