"""Authenticated foundation APIs for department-owned dataset collections."""
import json
import os
import shutil
import stat
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath, PureWindowsPath
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from ai.inspection.dataset.acquisition import import_zip
from app.api.deps import accessible_jurisdiction_ids, get_current_user, require_roles
from app.core.config import settings
from app.db import get_db
from app.models.entities import DatasetCollection, DatasetImage, DatasetImport, Department, DepartmentJurisdiction, Jurisdiction, User, UserRole
from app.schemas.datasets import DatasetCollectionCreate, DatasetCollectionRead, DatasetCollectionUpdate, DatasetImageRead, DatasetImportRead
from app.services.auth_rate_limit import enforce_user_rate_limit
from app.services.audit import record_audit

router = APIRouter(prefix="/datasets", tags=["Dataset management"])
_DATASET_MANAGERS = (UserRole.DEPARTMENT_ADMIN, UserRole.SUPER_ADMIN)


def _department_covers_jurisdiction(db: Session, department_id: UUID, jurisdiction_id: UUID) -> bool:
    # Collection ownership has a composite database FK to this exact mandate.
    # Require an explicit link so authorization cannot outpace the DB invariant.
    return db.scalar(select(DepartmentJurisdiction.department_id).join(
        Jurisdiction, Jurisdiction.id == DepartmentJurisdiction.jurisdiction_id,
    ).where(
        DepartmentJurisdiction.department_id == department_id,
        DepartmentJurisdiction.jurisdiction_id == jurisdiction_id,
        Jurisdiction.is_active.is_(True),
    ).limit(1)) is not None


def _authorize_scope(db: Session, user: User, department_id: UUID, jurisdiction_id: UUID) -> None:
    department = db.get(Department, department_id)
    jurisdiction = db.get(Jurisdiction, jurisdiction_id)
    if not department or not department.is_active:
        raise HTTPException(status_code=422, detail="An active department is required")
    if not jurisdiction or not jurisdiction.is_active:
        raise HTTPException(status_code=422, detail="An active jurisdiction is required")
    if user.role == UserRole.DEPARTMENT_ADMIN and user.department_id != department_id:
        raise HTTPException(status_code=403, detail="Dataset department is outside your authorized department")
    if user.role != UserRole.SUPER_ADMIN:
        allowed = accessible_jurisdiction_ids(db, user)
        if not allowed or jurisdiction_id not in allowed:
            raise HTTPException(status_code=403, detail="Dataset jurisdiction is outside your authorized scope")
    if not _department_covers_jurisdiction(db, department_id, jurisdiction_id):
        raise HTTPException(status_code=403, detail="Department is not authorized for this jurisdiction")


def _visible_collection(db: Session, user: User, collection_id: UUID) -> DatasetCollection:
    query = select(DatasetCollection).options(
        joinedload(DatasetCollection.department),
        joinedload(DatasetCollection.jurisdiction_record),
    ).join(Department, DatasetCollection.department_id == Department.id).join(
        Jurisdiction, DatasetCollection.jurisdiction_id == Jurisdiction.id,
    ).where(
        DatasetCollection.id == collection_id,
        Department.is_active.is_(True),
        Jurisdiction.is_active.is_(True),
    )
    if user.role == UserRole.DEPARTMENT_ADMIN:
        allowed = accessible_jurisdiction_ids(db, user)
        if not allowed or user.department_id is None:
            raise HTTPException(status_code=404, detail="Dataset collection not found")
        query = query.where(
            DatasetCollection.department_id == user.department_id,
            DatasetCollection.jurisdiction_id.in_(allowed),
        )
    collection = db.scalar(query)
    if not collection:
        raise HTTPException(status_code=404, detail="Dataset collection not found")
    if not _department_covers_jurisdiction(db, collection.department_id, collection.jurisdiction_id):
        raise HTTPException(status_code=404, detail="Dataset collection not found")
    return collection


def _read(collection: DatasetCollection) -> DatasetCollectionRead:
    return DatasetCollectionRead(
        id=collection.id,
        name=collection.name,
        description=collection.description,
        department_id=collection.department_id,
        department_name=collection.department.name,
        jurisdiction_id=collection.jurisdiction_id,
        jurisdiction_name=collection.jurisdiction_record.name,
        created_by_id=collection.created_by_id,
        status=collection.status,
        created_at=collection.created_at,
        updated_at=collection.updated_at,
    )


def _read_import(record: DatasetImport) -> DatasetImportRead:
    return DatasetImportRead(
        id=record.id, collection_id=record.collection_id, uploaded_by_id=record.uploaded_by_id,
        dataset_version=record.dataset_version, status=record.status,
        submitted_count=record.submitted_count, accepted_count=record.accepted_count,
        rejected_count=record.rejected_count, duplicate_count=record.duplicate_count,
        summary=record.summary or {}, created_at=record.created_at, completed_at=record.completed_at,
    )


def _private_storage_root() -> Path:
    root = Path(settings.dataset_storage_dir).resolve()
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    if os.name != "nt":
        os.chmod(root, stat.S_IRWXU)
    return root


def _safe_private_path(storage_key: str) -> Path:
    relative = PurePosixPath(storage_key.replace("\\", "/"))
    windows = PureWindowsPath(storage_key)
    if relative.is_absolute() or windows.is_absolute() or windows.drive or ".." in relative.parts:
        raise HTTPException(status_code=404, detail="Dataset image not found")
    root = _private_storage_root()
    path = (root / Path(*relative.parts)).resolve()
    if root not in path.parents or not path.is_file():
        raise HTTPException(status_code=404, detail="Dataset image not found")
    return path


def _safe_import_summary(report: dict) -> dict:
    rejected = []
    for index, item in enumerate(report.get("rejected_files", []), start=1):
        rejected.append({"file_ref": f"rejected-{index:05d}", "reason": str(item.get("reason", "rejected"))[:240]})
    return {
        "rejected_files": rejected,
        "invalid_image_files": int(report.get("invalid_image_files", 0)),
        "missing_metadata": int(report.get("missing_metadata", 0)),
        "missing_rights_information": int(report.get("missing_rights_information", 0)),
        "suspected_near_duplicates": int(report.get("suspected_near_duplicates", 0)),
        "images_requiring_human_review": report.get("images_requiring_human_review", []),
        "training_eligible_images": 0,
    }


def _dataset_import_limits() -> dict[str, int]:
    return {
        "max_archive_bytes": settings.dataset_import_max_archive_bytes,
        "max_uncompressed_bytes": settings.dataset_import_max_uncompressed_bytes,
        "max_archive_entries": settings.dataset_import_max_entries,
        "max_images": settings.dataset_import_max_images,
        "max_file_bytes": settings.dataset_import_max_file_bytes,
        "max_metadata_bytes": settings.dataset_import_max_metadata_bytes,
        "max_pixels": settings.upload_image_max_pixels,
        "max_dimension": settings.upload_image_max_dimension,
        "max_compression_ratio": settings.dataset_import_max_compression_ratio,
    }


def _persist_import_images(db: Session, *, report: dict, record_file: Path, temp_root: Path,
                           collection: DatasetCollection, import_record: DatasetImport,
                           uploader: User, storage_root: Path) -> tuple[list[DatasetImage], Path | None]:
    if report.get("successfully_imported", 0) == 0:
        return [], None
    rows = [json.loads(line) for line in record_file.read_text(encoding="utf-8").splitlines() if line.strip()]
    staging = storage_root / f".staging-{uuid.uuid4().hex}"
    final_directory = storage_root / str(collection.id) / str(import_record.id)
    staging.mkdir(mode=0o700)
    if os.name != "nt":
        os.chmod(staging, stat.S_IRWXU)
    images: list[DatasetImage] = []
    try:
        for row in rows:
            image_id = UUID(row["image_id"])
            suffix = Path(row["storage_key"]).suffix.casefold()
            storage_key = f"{collection.id}/{import_record.id}/{image_id}{suffix}"
            relative_source = PurePosixPath(row["image_path"].replace("\\", "/"))
            if relative_source.is_absolute() or PureWindowsPath(row["image_path"]).drive or ".." in relative_source.parts:
                raise ValueError("Validated image storage reference escaped its private intake directory")
            source = (temp_root / Path(*relative_source.parts)).resolve()
            if temp_root.resolve() not in source.parents or not source.is_file():
                raise ValueError("Validated intake image is unavailable")
            staged_path = staging / f"{image_id}{suffix}"
            shutil.copyfile(source, staged_path)
            if os.name != "nt":
                os.chmod(staged_path, stat.S_IRUSR | stat.S_IWUSR)
            image = DatasetImage(
                id=image_id, import_id=import_record.id, collection_id=collection.id,
                department_id=collection.department_id, jurisdiction_id=collection.jurisdiction_id,
                uploaded_by_id=uploader.id, storage_key=storage_key,
                content_sha256=row["content_sha256"], perceptual_hash=row["perceptual_hash"],
                content_type=row["content_type"], file_size_bytes=staged_path.stat().st_size,
                image_width=row["image_width"], image_height=row["image_height"],
                quality_assessment=row["quality_assessment"],
                source_organization=row["source_organization"], source_type=row["source_type"],
                source_reference=row["source_reference"], source_license=row["source_license"],
                permission_reference=row["permission_reference"], intended_usage=row["intended_usage"],
                restrictions=row.get("restrictions", []),
                consent_status=row.get("consent_status", "not_required"),
                consent_reference=row.get("consent_reference"),
                rights_status="PENDING_VERIFICATION", annotation_status="PENDING",
                ingestion_status="ACCEPTED",
                near_duplicate_image_id=UUID(row["near_duplicate_of"]) if row.get("near_duplicate_of") else None,
            )
            db.add(image)
            images.append(image)
        final_directory.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if os.name != "nt":
            os.chmod(final_directory.parent, stat.S_IRWXU)
        if final_directory.exists():
            raise FileExistsError("Generated dataset import storage identifier already exists")
        os.replace(staging, final_directory)
        return images, final_directory
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise


@router.get("", response_model=list[DatasetCollectionRead])
def list_dataset_collections(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*_DATASET_MANAGERS)),
):
    query = select(DatasetCollection).options(
        joinedload(DatasetCollection.department),
        joinedload(DatasetCollection.jurisdiction_record),
    ).join(Department, DatasetCollection.department_id == Department.id).join(
        Jurisdiction, DatasetCollection.jurisdiction_id == Jurisdiction.id,
    ).where(Department.is_active.is_(True), Jurisdiction.is_active.is_(True))
    if user.role == UserRole.DEPARTMENT_ADMIN:
        allowed = accessible_jurisdiction_ids(db, user)
        if not allowed or user.department_id is None:
            return []
        query = query.where(
            DatasetCollection.department_id == user.department_id,
            DatasetCollection.jurisdiction_id.in_(allowed),
        )
    rows = db.scalars(query.order_by(DatasetCollection.created_at.desc(), DatasetCollection.id).offset(offset).limit(limit)).all()
    return [_read(row) for row in rows]


@router.post("", response_model=DatasetCollectionRead, status_code=201)
def create_dataset_collection(
    payload: DatasetCollectionCreate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*_DATASET_MANAGERS)),
):
    _authorize_scope(db, user, payload.department_id, payload.jurisdiction_id)
    collection = DatasetCollection(
        name=payload.name,
        description=payload.description,
        department_id=payload.department_id,
        jurisdiction_id=payload.jurisdiction_id,
        created_by_id=user.id,
    )
    db.add(collection)
    try:
        db.flush()
        record_audit(db, request, user, "dataset_collection.created", "dataset_collection", str(collection.id), {
            "department_id": str(collection.department_id),
            "jurisdiction_id": str(collection.jurisdiction_id),
        })
        db.commit()
        db.refresh(collection)
        db.refresh(collection, attribute_names=["department", "jurisdiction_record"])
        return _read(collection)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A collection with this name already exists in the department jurisdiction") from None


@router.get("/{collection_id}", response_model=DatasetCollectionRead)
def get_dataset_collection(
    collection_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*_DATASET_MANAGERS)),
):
    return _read(_visible_collection(db, user, collection_id))


@router.patch("/{collection_id}", response_model=DatasetCollectionRead)
def update_dataset_collection(
    collection_id: UUID,
    payload: DatasetCollectionUpdate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*_DATASET_MANAGERS)),
):
    collection = _visible_collection(db, user, collection_id)
    values = payload.model_dump(exclude_unset=True)
    if not values:
        raise HTTPException(status_code=422, detail="No collection fields were supplied")
    if "name" in values and values["name"] is None:
        raise HTTPException(status_code=422, detail="Collection name cannot be null")
    for field, value in values.items():
        setattr(collection, field, value)
    record_audit(db, request, user, "dataset_collection.updated", "dataset_collection", str(collection.id), {
        "updated_fields": sorted(values),
        "department_id": str(collection.department_id),
        "jurisdiction_id": str(collection.jurisdiction_id),
    })
    try:
        db.commit()
        db.refresh(collection)
        db.refresh(collection, attribute_names=["department", "jurisdiction_record"])
        return _read(collection)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A collection with this name already exists in the department jurisdiction") from None


@router.post("/{collection_id}/imports", response_model=DatasetImportRead, status_code=201)
def create_dataset_import(
    collection_id: UUID,
    request: Request,
    archive: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*_DATASET_MANAGERS)),
):
    collection = _visible_collection(db, user, collection_id)
    if collection.status != "active":
        raise HTTPException(status_code=409, detail="Archived collections cannot receive imports")
    content_length = request.headers.get("content-length")
    if content_length and content_length.isdecimal() and int(content_length) > settings.dataset_import_max_archive_bytes + 65536:
        raise HTTPException(status_code=413, detail="The dataset request exceeds the configured upload limit")
    enforce_user_rate_limit(
        db, "dataset_import", str(user.id), limit=settings.dataset_import_rate_limit,
        window=settings.dataset_import_rate_window_seconds,
    )
    content = archive.file.read(settings.dataset_import_max_archive_bytes + 1)
    if not content:
        raise HTTPException(status_code=422, detail="The dataset archive is empty")
    if len(content) > settings.dataset_import_max_archive_bytes:
        raise HTTPException(status_code=413, detail="The dataset archive exceeds the configured compressed upload limit")
    record = DatasetImport(
        collection_id=collection.id,
        department_id=collection.department_id,
        jurisdiction_id=collection.jurisdiction_id,
        uploaded_by_id=user.id,
        status="PROCESSING",
        summary={"stage": "processing"},
    )
    db.add(record)
    try:
        db.flush()
        record_audit(db, request, user, "dataset_import.created", "dataset_import", str(record.id), {
            "collection_id": str(collection.id),
            "department_id": str(collection.department_id),
            "jurisdiction_id": str(collection.jurisdiction_id),
        })
        record_audit(db, request, user, "dataset_import.processing_started", "dataset_import", str(record.id), {
            "collection_id": str(collection.id),
        })
        db.commit()
        db.refresh(record)
    except Exception:
        db.rollback()
        raise HTTPException(status_code=503, detail="Dataset import could not be started") from None

    final_directory: Path | None = None
    storage_root: Path | None = None
    try:
        storage_root = _private_storage_root()
        with tempfile.TemporaryDirectory(prefix=".processing-", dir=storage_root) as temporary:
            temp_root = Path(temporary).resolve()
            records_file = temp_root / "intake-records.jsonl"
            existing_records = [
                {"image_id": str(image_id), "content_sha256": content_sha256,
                 "perceptual_hash": perceptual_hash}
                for image_id, content_sha256, perceptual_hash in db.execute(
                    select(DatasetImage.id, DatasetImage.content_sha256, DatasetImage.perceptual_hash).where(
                        DatasetImage.collection_id == collection.id,
                        DatasetImage.department_id == collection.department_id,
                        DatasetImage.jurisdiction_id == collection.jurisdiction_id,
                    )
                )
            ]
            report = import_zip(
                content,
                storage_root=temp_root / "validated",
                records_file=records_file,
                uploader_id=str(user.id),
                limits=_dataset_import_limits(),
                existing_records=existing_records,
            )
            record.dataset_version = report.get("dataset_version")
            record.submitted_count = int(report.get("total_submitted_files", 0))
            record.accepted_count = int(report.get("successfully_imported", 0))
            record.rejected_count = len(report.get("rejected_files", []))
            record.duplicate_count = int(report.get("duplicate_images", 0))
            record.summary = _safe_import_summary(report)
            if report.get("dataset_version") is None:
                record.status = "FAILED"
                record.completed_at = datetime.now(timezone.utc)
                record.summary["failure"] = "archive_validation_failed"
                record_audit(db, request, user, "dataset_import.processing_failed", "dataset_import", str(record.id), {
                    "collection_id": str(collection.id), "rejected_count": record.rejected_count,
                })
                db.commit()
                db.refresh(record)
                return _read_import(record)

            images, final_directory = _persist_import_images(
                db, report=report, record_file=records_file,
                temp_root=(temp_root / "validated").resolve(),
                collection=collection, import_record=record, uploader=user,
                storage_root=storage_root,
            )
            for image in images:
                record_audit(db, request, user, "dataset_image.accepted", "dataset_image", str(image.id), {
                    "collection_id": str(collection.id),
                    "import_id": str(record.id),
                    "sha256": image.content_sha256,
                    "file_size_bytes": image.file_size_bytes,
                })
            for rejected in record.summary.get("rejected_files", []):
                record_audit(db, request, user, "dataset_image.rejected", "dataset_import", str(record.id), {
                    "file_ref": rejected["file_ref"], "reason": rejected["reason"],
                })
            if record.duplicate_count:
                record_audit(db, request, user, "dataset_import.duplicates_detected", "dataset_import", str(record.id), {
                    "duplicate_count": record.duplicate_count,
                })
            record.status = "COMPLETED"
            record.completed_at = datetime.now(timezone.utc)
            record.summary["stage"] = "completed"
            record_audit(db, request, user, "dataset_import.processing_completed", "dataset_import", str(record.id), {
                "collection_id": str(collection.id), "accepted_count": record.accepted_count,
                "rejected_count": record.rejected_count, "duplicate_count": record.duplicate_count,
            })
            db.commit()
            db.refresh(record)
            return _read_import(record)
    except HTTPException:
        raise
    except Exception:
        db.rollback()
        if final_directory and final_directory.exists():
            shutil.rmtree(final_directory, ignore_errors=True)
        failed = db.get(DatasetImport, record.id)
        if failed:
            failed.status = "FAILED"
            failed.completed_at = datetime.now(timezone.utc)
            failed.summary = {"stage": "failed", "failure": "import_processing_failed", "training_eligible_images": 0}
            record_audit(db, request, user, "dataset_import.processing_failed", "dataset_import", str(failed.id), {
                "collection_id": str(collection.id), "failure_code": "import_processing_failed",
            })
            try:
                db.commit()
            except Exception:
                db.rollback()
        raise HTTPException(status_code=503, detail="Dataset import could not be completed") from None


@router.get("/{collection_id}/imports", response_model=list[DatasetImportRead])
def list_dataset_imports(
    collection_id: UUID,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*_DATASET_MANAGERS)),
):
    collection = _visible_collection(db, user, collection_id)
    rows = db.scalars(select(DatasetImport).where(
        DatasetImport.collection_id == collection.id,
        DatasetImport.department_id == collection.department_id,
        DatasetImport.jurisdiction_id == collection.jurisdiction_id,
    ).order_by(DatasetImport.created_at.desc(), DatasetImport.id).offset(offset).limit(limit)).all()
    return [_read_import(row) for row in rows]


@router.get("/{collection_id}/imports/{import_id}", response_model=DatasetImportRead)
def get_dataset_import(
    collection_id: UUID,
    import_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*_DATASET_MANAGERS)),
):
    collection = _visible_collection(db, user, collection_id)
    record = db.scalar(select(DatasetImport).where(
        DatasetImport.id == import_id,
        DatasetImport.collection_id == collection.id,
        DatasetImport.department_id == collection.department_id,
        DatasetImport.jurisdiction_id == collection.jurisdiction_id,
    ))
    if not record:
        raise HTTPException(status_code=404, detail="Dataset import not found")
    return _read_import(record)


@router.get("/{collection_id}/images", response_model=list[DatasetImageRead])
def list_dataset_images(
    collection_id: UUID,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    import_id: UUID | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*_DATASET_MANAGERS)),
):
    collection = _visible_collection(db, user, collection_id)
    query = select(DatasetImage).where(
        DatasetImage.collection_id == collection.id,
        DatasetImage.department_id == collection.department_id,
        DatasetImage.jurisdiction_id == collection.jurisdiction_id,
    )
    if import_id:
        query = query.where(DatasetImage.import_id == import_id)
    rows = db.scalars(query.order_by(DatasetImage.created_at.desc(), DatasetImage.id).offset(offset).limit(limit)).all()
    return rows


@router.get("/{collection_id}/images/{image_id}", response_model=DatasetImageRead)
def get_dataset_image(
    collection_id: UUID,
    image_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*_DATASET_MANAGERS)),
):
    collection = _visible_collection(db, user, collection_id)
    image = db.scalar(select(DatasetImage).where(
        DatasetImage.id == image_id,
        DatasetImage.collection_id == collection.id,
        DatasetImage.department_id == collection.department_id,
        DatasetImage.jurisdiction_id == collection.jurisdiction_id,
    ))
    if not image:
        raise HTTPException(status_code=404, detail="Dataset image not found")
    return image


@router.get("/{collection_id}/images/{image_id}/download")
def download_dataset_image(
    collection_id: UUID,
    image_id: UUID,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*_DATASET_MANAGERS)),
):
    collection = _visible_collection(db, user, collection_id)
    image = db.scalar(select(DatasetImage).where(
        DatasetImage.id == image_id,
        DatasetImage.collection_id == collection.id,
        DatasetImage.department_id == collection.department_id,
        DatasetImage.jurisdiction_id == collection.jurisdiction_id,
    ))
    if not image:
        raise HTTPException(status_code=404, detail="Dataset image not found")
    if image.content_type not in {"image/jpeg", "image/png", "image/webp"}:
        raise HTTPException(status_code=404, detail="Dataset image not found")
    path = _safe_private_path(image.storage_key)
    record_audit(db, request, user, "dataset_image.downloaded", "dataset_image", str(image.id), {
        "collection_id": str(collection.id), "import_id": str(image.import_id),
    })
    db.commit()
    suffix = Path(image.storage_key).suffix.casefold()
    filename = f"dataset-image-{image.id}{suffix}"
    return FileResponse(
        path, media_type=image.content_type, filename=filename,
        content_disposition_type="attachment",
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"},
    )
