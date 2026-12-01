"""Strict manifest checks to catch invalid entries and cross-split leakage."""
from __future__ import annotations

import re
from datetime import datetime
from pathlib import PurePosixPath, PureWindowsPath
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from ai.inspection.taxonomy import BY_ID


class DatasetRecord(BaseModel):
    image_id: str = Field(min_length=1, max_length=128)
    split: Literal["training", "validation", "testing"]
    image_path: str = Field(min_length=1, max_length=500)
    category_id: str
    annotation_status: Literal["pending", "approved", "rejected"]
    annotator_id: str | None = Field(default=None, max_length=128)
    annotation_timestamp: datetime | None = None
    image_source: Literal["approved_public", "department_owned", "citizen_complaint", "synthetic"]
    source_license: str = Field(min_length=1, max_length=200)
    source_permission_reference: str = Field(min_length=1, max_length=500)
    consent_status: Literal["documented", "not_required", "missing", "revoked"]
    consent_reference: str | None = Field(default=None, max_length=500)
    usage_rights_status: Literal["approved", "pending", "prohibited"]
    dataset_version: str = Field(min_length=1, max_length=64)
    notes: str | None = Field(default=None, max_length=2000)
    group_id: str | None = Field(default=None, max_length=160)
    exclusion_reason: str | None = Field(default=None, max_length=1000)
    content_sha256: str
    perceptual_hash: str

    @field_validator("category_id")
    @classmethod
    def known_category(cls, value: str) -> str:
        if value not in BY_ID:
            raise ValueError("category_id is not in the registered taxonomy")
        return value

    @field_validator("image_path")
    @classmethod
    def safe_relative_path(cls, value: str) -> str:
        posix, windows = PurePosixPath(value), PureWindowsPath(value)
        if posix.is_absolute() or windows.is_absolute() or windows.drive or ".." in posix.parts or ".." in windows.parts:
            raise ValueError("image_path must be a safe relative dataset path")
        if any(part.casefold() in {"complaint", "complaints", "uploads"} for part in (*posix.parts, *windows.parts)):
            raise ValueError("private complaint upload references are not permitted in dataset manifests")
        return value

    @field_validator("content_sha256")
    @classmethod
    def valid_sha256(cls, value: str | None) -> str | None:
        if value is not None and not re.fullmatch(r"[a-fA-F0-9]{64}", value):
            raise ValueError("content_sha256 must be a 64-character hexadecimal digest")
        return value.lower() if value else value

    @field_validator("perceptual_hash")
    @classmethod
    def valid_phash(cls, value: str | None) -> str | None:
        if value is not None and (len(value) != 16 or not re.fullmatch(r"[a-fA-F0-9]{16}", value)):
            raise ValueError("perceptual_hash must be a 64-bit hexadecimal hash")
        return value.lower() if value else value

    @model_validator(mode="after")
    def approved_data_has_rights(self):
        if self.annotation_status != "approved":
            raise ValueError("dataset releases may include only approved annotations")
        if self.annotation_status == "approved" and (not self.annotator_id or not self.annotation_timestamp):
            raise ValueError("approved annotations require annotator_id and annotation_timestamp")
        if self.source_license.casefold() in {"unknown", "unverified", "none"} or self.source_permission_reference.casefold() in {"unknown", "unverified", "none"}:
            raise ValueError("dataset records require documented source license and permission reference")
        if self.image_source == "citizen_complaint" and (self.consent_status != "documented" or self.usage_rights_status != "approved"):
            raise ValueError("citizen complaint images require documented consent and approved usage rights")
        if self.image_source == "citizen_complaint" and not self.consent_reference:
            raise ValueError("citizen complaint images require a documented consent reference")
        if self.usage_rights_status != "approved":
            raise ValueError("only images with approved usage rights may enter a training dataset")
        return self


class DatasetManifest(BaseModel):
    dataset_version: str = Field(min_length=1, max_length=64)
    records: list[DatasetRecord]


def validate_manifest(payload: dict, *, near_duplicate_distance: int = 4) -> DatasetManifest:
    manifest = DatasetManifest.model_validate(payload)
    if not 0 <= near_duplicate_distance <= 64:
        raise ValueError("near_duplicate_distance must be between 0 and 64")
    image_ids: set[str] = set()
    hashes: dict[str, str] = {}
    paths: dict[str, str] = {}
    phashes: list[tuple[int, str]] = []
    bands: dict[tuple[int, str], list[int]] = {}
    for record in manifest.records:
        if record.image_id in image_ids:
            raise ValueError(f"duplicate image_id: {record.image_id}")
        image_ids.add(record.image_id)
        if record.dataset_version != manifest.dataset_version:
            raise ValueError(f"record {record.image_id} has a different dataset_version")
        previous_split = hashes.setdefault(record.content_sha256, record.split)
        if previous_split != record.split:
            raise ValueError("identical image content appears in multiple dataset splits")
        normalized_path = record.image_path.replace("\\", "/").casefold()
        previous_path_split = paths.setdefault(normalized_path, record.split)
        if previous_path_split != record.split:
            raise ValueError("same image path appears in multiple dataset splits")
        current = int(record.perceptual_hash, 16)
        bit_string = f"{current:064b}"
        segment_count = near_duplicate_distance + 1
        segment_width = (64 + segment_count - 1) // segment_count
        candidate_ids: set[int] = set()
        segment_start = 0
        for segment_index in range(segment_count):
            segment = bit_string[segment_start:segment_start + segment_width]
            segment_start += segment_width
            candidate_ids.update(bands.get((segment_index, segment), ()))
        for previous_id in candidate_ids:
            previous_hash, previous_split = phashes[previous_id]
            if previous_split != record.split and (current ^ previous_hash).bit_count() <= near_duplicate_distance:
                raise ValueError("near-duplicate images appear in multiple dataset splits")
        phash_index = len(phashes)
        phashes.append((current, record.split))
        segment_start = 0
        for segment_index in range(segment_count):
            segment = bit_string[segment_start:segment_start + segment_width]
            segment_start += segment_width
            bands.setdefault((segment_index, segment), []).append(phash_index)
    return manifest
