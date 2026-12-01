"""Safely acquire a reproducible, bounded LeakDB scenario subset.

This is a research utility, not application runtime code. It fetches only
individual original-scenario archives documented by EPyT-Flow; it never reads
or downloads the 13.9 GB monolithic Zenodo archive.
"""
from __future__ import annotations

import argparse
import ast
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen
import zipfile


METADATA_URL = (
    "https://raw.githubusercontent.com/WaterFutures/EPyT-Flow/dev/"
    "epyt_flow/data/benchmarks/leakdb_data.py"
)
SCENARIO_BASE = (
    "https://filedn.com/lumBFq2P9S74PNoLPWtzxG4/EPyT-Flow/"
    "LeakDB-Original"
)
ZENODO_RECORD = "https://zenodo.org/records/13985057"
EPYT_DOCS = "https://epyt-flow.readthedocs.io/en/stable/_modules/epyt_flow/data/benchmarks/leakdb.html"
NETWORKS = {"Net1": "Net1_CMH", "Hanoi": "Hanoi_CMH"}
EXPECTED_NETWORK_IDS = range(1, 1001)
KNOWN_EXISTING = {("Net1", 1), ("Net1", 4), ("Net1", 5), ("Hanoi", 1), ("Hanoi", 4), ("Hanoi", 5)}
MAX_TOTAL_DOWNLOAD_BYTES = 2_000_000_000
MAX_ARCHIVE_BYTES = 100_000_000


def _read_url(url: str, *, method: str = "GET", timeout: int = 45):
    request = Request(url, method=method, headers={"User-Agent": "JalRakshak-LeakDB-research/1.0"})
    return urlopen(request, timeout=timeout)


def load_official_metadata(metadata_path: Path | None = None) -> tuple[dict[str, dict[str, Any]], str]:
    if metadata_path is None:
        with _read_url(METADATA_URL) as response:
            raw = response.read()
    else:
        raw = metadata_path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    module = ast.parse(raw.decode("utf-8"), filename="leakdb_data.py")
    result: dict[str, dict[str, Any]] = {}
    for node in module.body:
        if not isinstance(node, ast.Assign):
            continue
        for target in node.targets:
            if not isinstance(target, ast.Name) or target.id not in {"NET1_LEAKAGES", "HANOI_LEAKAGES"}:
                continue
            value = ast.literal_eval(node.value)
            if not isinstance(value, str):
                raise ValueError(f"Expected JSON string for {target.id}")
            result[target.id.removesuffix("_LEAKAGES").title()] = json.loads(value)
    if set(result) != set(NETWORKS):
        raise ValueError("Official metadata did not contain both Net1 and Hanoi leak maps")
    return result, digest


def _size_bin(diameter: float) -> str:
    if diameter < 0.06:
        return "small"
    if diameter < 0.12:
        return "medium"
    return "large"


def _selection_key(network: str, scenario_id: int, seed: str) -> str:
    return hashlib.sha256(f"{seed}|{network}|{scenario_id}".encode()).hexdigest()


def select_scenarios(metadata: dict[str, dict[str, Any]], seed: str = "leakdb-expansion-v1") -> list[dict[str, Any]]:
    """Select 25 normal and 25 single-event leak cases per network, deterministically."""
    existing = {
        "Net1": {1: "incipient_large", 4: "normal", 5: "abrupt_small"},
        "Hanoi": {1: "normal", 4: "abrupt_large", 5: "normal"},
    }
    chosen: list[dict[str, Any]] = []
    for network in NETWORKS:
        leak_map = metadata[network]
        categories: dict[str, list[tuple[int, dict[str, Any]]]] = {}
        for scenario_text, events in leak_map.items():
            if len(events) != 1:
                continue
            event = events[0]
            kind = str(event.get("leak_type", "")).lower()
            if kind not in {"abrupt", "incipient"}:
                continue
            diameter = float(event["leak_diameter"])
            category = f"{kind}_{_size_bin(diameter)}"
            categories.setdefault(category, []).append((int(scenario_text), event))

        selected_ids: set[int] = set()
        for category in sorted([f"{kind}_{size}" for kind in ("abrupt", "incipient") for size in ("small", "medium", "large")]):
            requested = 5 if category == "incipient_medium" else 4
            preselected = [sid for sid, label in existing[network].items() if label == category]
            candidates = categories.get(category, [])
            available = {sid for sid, _ in candidates}
            if any(sid not in available for sid in preselected):
                raise ValueError(f"Known sample metadata no longer matches official map for {network}:{category}")
            count_needed = requested - len(preselected)
            if count_needed < 0:
                raise ValueError(f"Existing sample exceeds requested stratum quota: {network}:{category}")
            remaining = sorted(
                ((sid, event) for sid, event in candidates if sid not in preselected),
                key=lambda item: _selection_key(network, item[0], seed),
            )
            if len(remaining) < count_needed:
                raise ValueError(f"Insufficient single-event cases for {network}:{category}")
            ids = preselected + [sid for sid, _ in remaining[:count_needed]]
            selected_ids.update(ids)
            event_map = dict(candidates)
            for sid in ids:
                event = event_map[sid]
                chosen.append({
                    "network": network,
                    "scenario_id": sid,
                    "group_id": f"{network}:{sid}",
                    "kind": "leak",
                    "stratum": category,
                    "leak_type": str(event["leak_type"]).lower(),
                    "leak_diameter_m": float(event["leak_diameter"]),
                    "leak_node_id": str(event["node_id"]),
                    "event_start_step": int(event["leak_start_time"]),
                    "event_end_step": int(event["leak_end_time"]),
                    "event_count": 1,
                })

        target_normal_count = 25
        existing_normals = [sid for sid, label in existing[network].items() if label == "normal"]
        normal_candidates = [sid for sid in EXPECTED_NETWORK_IDS if str(sid) not in leak_map]
        if any(sid not in normal_candidates for sid in existing_normals):
            raise ValueError(f"Known normal sample no longer matches official map for {network}")
        normal_needed = target_normal_count - len(existing_normals)
        remaining_normals = sorted(
            (sid for sid in normal_candidates if sid not in existing_normals),
            key=lambda sid: _selection_key(network, sid, seed),
        )
        if len(remaining_normals) < normal_needed:
            raise ValueError(f"Insufficient documented normal scenarios for {network}")
        normal_ids = existing_normals + remaining_normals[:normal_needed]
        for sid in normal_ids:
            chosen.append({
                "network": network,
                "scenario_id": sid,
                "group_id": f"{network}:{sid}",
                "kind": "normal",
                "stratum": "normal",
                "leak_type": None,
                "leak_diameter_m": None,
                "leak_node_id": None,
                "event_start_step": None,
                "event_end_step": None,
                "event_count": 0,
            })
        if len(selected_ids) != 25 or len(normal_ids) != 25:
            raise AssertionError(f"Expected exactly 25 leak and 25 normal groups for {network}")

    ids = [(row["network"], row["scenario_id"]) for row in chosen]
    if len(ids) != len(set(ids)) or len(chosen) != 100:
        raise AssertionError("Selection contains duplicate IDs or does not total 100 groups")
    return sorted(chosen, key=lambda row: (row["network"], row["scenario_id"]))


def scenario_url(network: str, scenario_id: int) -> str:
    return f"{SCENARIO_BASE}/{NETWORKS[network]}/Scenario-{scenario_id}.zip"


def _head(url: str) -> dict[str, Any]:
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname != "filedn.com":
        raise ValueError(f"Refusing non-approved LeakDB archive host: {parsed.hostname}")
    with _read_url(url, method="HEAD") as response:
        length = response.headers.get("Content-Length")
        if not length or not length.isdigit():
            raise ValueError(f"Missing valid Content-Length for {url}")
        size = int(length)
        if size <= 0 or size > MAX_ARCHIVE_BYTES:
            raise ValueError(f"Archive size outside allowed range ({size} bytes): {url}")
        return {"url": url, "bytes": size, "status": response.status, "content_type": response.headers.get("Content-Type")}


def make_plan(
    staging: Path,
    seed: str = "leakdb-expansion-v1",
    metadata_path: Path | None = None,
    preflight_urls: bool = True,
) -> dict[str, Any]:
    metadata, metadata_sha = load_official_metadata(metadata_path)
    selection = select_scenarios(metadata, seed)
    existing_archives = staging / "original_archives"
    existing_extracted = staging / "extracted"
    for row in selection:
        archive = existing_archives / row["network"] / f"Scenario-{row['scenario_id']}.zip"
        folder = existing_extracted / row["network"] / f"Scenario-{row['scenario_id']}"
        if archive.exists() and (row["network"], row["scenario_id"]) not in KNOWN_EXISTING:
            raise FileExistsError(f"Unexpected pre-existing archive; refusing overwrite: {archive}")
        if folder.exists() and (row["network"], row["scenario_id"]) not in KNOWN_EXISTING:
            raise FileExistsError(f"Unexpected pre-existing extracted folder; refusing overwrite: {folder}")

    to_fetch = [row for row in selection if (row["network"], row["scenario_id"]) not in KNOWN_EXISTING]
    if preflight_urls:
        with ThreadPoolExecutor(max_workers=12) as pool:
            futures = {pool.submit(_head, scenario_url(row["network"], row["scenario_id"])): row for row in to_fetch}
            for future in as_completed(futures):
                row = futures[future]
                row["archive_preflight"] = future.result()
        total = sum(row["archive_preflight"]["bytes"] for row in to_fetch)
        if total > MAX_TOTAL_DOWNLOAD_BYTES:
            raise ValueError(f"Selective set exceeds bounded 2 GB preflight limit ({total} bytes)")
    else:
        total = None
    return {
        "dataset": "LeakDB original individual scenario archives",
        "official_record": ZENODO_RECORD,
        "download_documentation": EPYT_DOCS,
        "metadata_source_url": METADATA_URL,
        "metadata_sha256": metadata_sha,
        "selection_seed": seed,
        "prepared_utc": datetime.now(timezone.utc).isoformat(),
        "selected_group_count": len(selection),
        "new_archive_count": len(to_fetch),
        "new_archive_head_size_bytes": total,
        "maximum_allowed_bytes": MAX_TOTAL_DOWNLOAD_BYTES,
        "scenario_selection": selection,
        "download_scope": "Individual scenario ZIPs only; monolithic 13.9 GB archive not requested",
    }


def _safe_extract(archive: Path, destination: Path) -> int:
    if destination.exists():
        raise FileExistsError(f"Refusing to overwrite extracted scenario: {destination}")
    with zipfile.ZipFile(archive) as zf:
        bad = zf.testzip()
        if bad:
            raise zipfile.BadZipFile(f"CRC failure in {archive.name}: {bad}")
        for info in zf.infolist():
            member = PurePosixPath(info.filename)
            if member.is_absolute() or ".." in member.parts or not member.parts:
                raise ValueError(f"Unsafe ZIP member path {info.filename!r} in {archive}")
            if (info.external_attr >> 16) & 0o170000 == 0o120000:
                raise ValueError(f"Symlink entry is not allowed in {archive}: {info.filename}")
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.mkdir()
        try:
            for info in zf.infolist():
                target = destination.joinpath(*PurePosixPath(info.filename).parts)
                if info.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with zf.open(info) as source, target.open("xb") as output:
                        shutil.copyfileobj(source, output)
        except Exception:
            # Preserve partial evidence for manual review; no automatic cleanup.
            raise
        return sum(info.file_size for info in zf.infolist())


def acquire(plan: dict[str, Any], staging: Path) -> dict[str, Any]:
    acquisitions: list[dict[str, Any]] = []
    for row in plan["scenario_selection"]:
        network, sid = row["network"], row["scenario_id"]
        if (network, sid) in KNOWN_EXISTING:
            archive = staging / "original_archives" / network / f"Scenario-{sid}.zip"
            if not archive.is_file():
                raise FileNotFoundError(f"Previously documented sample archive missing: {archive}")
            continue
        expected = row["archive_preflight"]["bytes"]
        url = row["archive_preflight"]["url"]
        archive_dir = staging / "original_archives" / network
        archive_dir.mkdir(parents=True, exist_ok=True)
        archive = archive_dir / f"Scenario-{sid}.zip"
        if archive.exists():
            raise FileExistsError(f"Refusing to overwrite archive: {archive}")
        partial = archive.with_suffix(".zip.part")
        if partial.exists():
            raise FileExistsError(f"Partial download exists; manual review required: {partial}")
        digest = hashlib.sha256()
        received = 0
        request = Request(url, headers={"User-Agent": "JalRakshak-LeakDB-research/1.0"})
        with urlopen(request, timeout=90) as response, partial.open("xb") as output:
            if response.status != 200:
                raise RuntimeError(f"Unexpected HTTP status {response.status} for {url}")
            while block := response.read(1024 * 1024):
                received += len(block)
                if received > expected:
                    raise ValueError(f"Downloaded bytes exceed preflight size for {network}:{sid}")
                digest.update(block)
                output.write(block)
        if received != expected:
            raise ValueError(f"Downloaded {received} bytes; expected {expected} for {network}:{sid}")
        with zipfile.ZipFile(partial) as zf:
            bad = zf.testzip()
            if bad:
                raise zipfile.BadZipFile(f"CRC failure at {bad} in {partial}")
        # Atomic publication only after byte-count and archive CRC checks.
        os.replace(partial, archive)
        destination = staging / "extracted" / network / f"Scenario-{sid}"
        expanded_bytes = _safe_extract(archive, destination)
        acquisitions.append({
            "network": network,
            "scenario_id": sid,
            "group_id": row["group_id"],
            "source_url": url,
            "archive_bytes": received,
            "archive_sha256": digest.hexdigest(),
            "zip_crc_ok": True,
            "expanded_bytes": expanded_bytes,
            "extracted_path": destination.as_posix(),
        })
    return {
        "dataset": plan["dataset"],
        "official_record": plan["official_record"],
        "metadata_source_url": plan["metadata_source_url"],
        "metadata_sha256": plan["metadata_sha256"],
        "selection_seed": plan["selection_seed"],
        "acquired_utc": datetime.now(timezone.utc).isoformat(),
        "selected_group_count": plan["selected_group_count"],
        "new_archive_count": len(acquisitions),
        "new_archive_bytes": sum(row["archive_bytes"] for row in acquisitions),
        "archives": acquisitions,
        "note": "Existing six documented sample archives were preserved and not downloaded again.",
    }


def verify_existing_downloads(plan: dict[str, Any], staging: Path) -> dict[str, Any]:
    """Verify previously downloaded ZIPs and extract them without overwriting."""
    manifest_path = staging / "expanded_acquisition_manifest_v1.json"
    if manifest_path.exists():
        raise FileExistsError(f"Refusing to overwrite acquisition manifest: {manifest_path}")
    acquisitions = []
    for row in plan["scenario_selection"]:
        network, sid = row["network"], row["scenario_id"]
        archive = staging / "original_archives" / network / f"Scenario-{sid}.zip"
        destination = staging / "extracted" / network / f"Scenario-{sid}"
        if (network, sid) in KNOWN_EXISTING:
            if not archive.is_file() or not destination.is_dir():
                raise FileNotFoundError(f"Previously audited sample incomplete: {network}:{sid}")
            continue
        expected = row.get("archive_preflight", {}).get("bytes")
        if not archive.is_file() or archive.stat().st_size != expected:
            raise ValueError(f"Archive absent or size mismatch for {network}:{sid}")
        digest = hashlib.sha256(archive.read_bytes()).hexdigest()
        recorded_digest = row.get("downloaded_sha256")
        if recorded_digest and digest.lower() != str(recorded_digest).lower():
            raise ValueError(f"Downloaded archive SHA-256 differs from recorded transfer hash: {network}:{sid}")
        with zipfile.ZipFile(archive) as zf:
            bad = zf.testzip()
            if bad:
                raise zipfile.BadZipFile(f"CRC failure at {bad} in {archive}")
        expanded_bytes = _safe_extract(archive, destination)
        acquisitions.append({
            "network": network,
            "scenario_id": sid,
            "group_id": row["group_id"],
            "source_url": row["archive_preflight"]["url"],
            "archive_bytes": archive.stat().st_size,
            "archive_sha256": digest,
            "zip_crc_ok": True,
            "expanded_bytes": expanded_bytes,
            "extracted_path": destination.as_posix(),
        })
    result = {
        "dataset": plan["dataset"],
        "official_record": plan["official_record"],
        "metadata_source_url": plan["metadata_source_url"],
        "metadata_sha256": plan["metadata_sha256"],
        "selection_seed": plan["selection_seed"],
        "acquired_utc": datetime.now(timezone.utc).isoformat(),
        "selected_group_count": plan["selected_group_count"],
        "new_archive_count": len(acquisitions),
        "new_archive_bytes": sum(row["archive_bytes"] for row in acquisitions),
        "archives": acquisitions,
        "note": "Existing six documented sample archives were preserved and not downloaded again.",
    }
    manifest_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--staging", type=Path, default=Path("../dataset/private_staging/leakdb"))
    parser.add_argument("--plan-only", action="store_true")
    parser.add_argument("--selection-only", action="store_true")
    parser.add_argument("--verify-existing", action="store_true")
    parser.add_argument("--metadata-file", type=Path)
    parser.add_argument("--plan-file", type=Path)
    args = parser.parse_args()
    staging = args.staging.resolve()
    staging.mkdir(parents=True, exist_ok=True)
    if args.verify_existing:
        if not args.plan_file:
            parser.error("--verify-existing requires --plan-file")
        result = verify_existing_downloads(json.loads(args.plan_file.read_text(encoding="utf-8-sig")), staging)
        print(json.dumps({key: result[key] for key in ("selected_group_count", "new_archive_count", "new_archive_bytes", "acquired_utc")}, indent=2))
        return
    plan_path = staging / "expansion_plan_v1.json"
    acquisition_path = staging / "expanded_acquisition_manifest_v1.json"
    if plan_path.exists() or acquisition_path.exists():
        raise FileExistsError("Expansion plan/manifest already exists; refusing to overwrite")
    plan = make_plan(
        staging,
        metadata_path=args.metadata_file,
        preflight_urls=not args.selection_only,
    )
    plan_path.write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: plan[key] for key in ("selected_group_count", "new_archive_count", "new_archive_head_size_bytes", "metadata_sha256", "prepared_utc")}, indent=2))
    if not args.plan_only and not args.selection_only:
        acquisition = acquire(plan, staging)
        acquisition_path.write_text(json.dumps(acquisition, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({key: acquisition[key] for key in ("selected_group_count", "new_archive_count", "new_archive_bytes", "acquired_utc")}, indent=2))


if __name__ == "__main__":
    main()
