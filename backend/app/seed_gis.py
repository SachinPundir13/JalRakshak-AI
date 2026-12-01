"""Opt-in synthetic GIS data seeder for prototype and development environments."""
import os
from datetime import datetime, timedelta, timezone
import re
from uuid import uuid4

from sqlalchemy import func, select

from app.core.config import settings
from app.core.security import hash_password
from app.db import SessionLocal
from app.models.entities import (Complaint, ComplaintStatus, FieldWorker, InfrastructureAsset, Jurisdiction, MaintenanceRecord, Priority, User, UserJurisdiction, UserRole)

ASSETS = [
    ("DJB-PIPE-001", "Dwarka Sector 21 distribution main", "pipeline", "Sector 21, Dwarka, New Delhi", "Dwarka", "Delhi", 28.5521, 77.0588, "operational"),
    ("DJB-TAP-002", "Rohini public water point", "public_tap", "Sector 8, Rohini, New Delhi", "Rohini", "Delhi", 28.7041, 77.1025, "attention"),
    ("DJB-VALVE-003", "Karol Bagh isolation valve", "valve", "Ajmal Khan Road, Karol Bagh, New Delhi", "Central Delhi", "Delhi", 28.6517, 77.1909, "operational"),
    ("DJB-PIPE-004", "Mayur Vihar trunk pipeline", "pipeline", "Mayur Vihar Phase I, New Delhi", "East Delhi", "Delhi", 28.6082, 77.2951, "operational"),
    ("MJP-PIPE-101", "Andheri East supply main", "pipeline", "Andheri East, Mumbai, Maharashtra", "Mumbai Suburban", "Maharashtra", 19.1197, 72.8468, "operational"),
    ("BWSSB-TAP-201", "Indiranagar public tap", "public_tap", "Indiranagar, Bengaluru, Karnataka", "Bengaluru Urban", "Karnataka", 12.9784, 77.6408, "attention"),
    ("PHED-PIPE-301", "Malviya Nagar distribution line", "pipeline", "Malviya Nagar, Jaipur, Rajasthan", "Jaipur", "Rajasthan", 26.8547, 75.8243, "operational"),
    ("CMWSSB-VALVE-401", "Adyar control valve", "valve", "Adyar, Chennai, Tamil Nadu", "Chennai", "Tamil Nadu", 13.0067, 80.2206, "operational"),
    ("JAL-TANK-501", "Gomti Nagar storage reservoir", "reservoir", "Gomti Nagar, Lucknow, Uttar Pradesh", "Lucknow", "Uttar Pradesh", 26.8467, 80.9462, "operational"),
]

INCIDENTS = [
    ("DEL-001", "Water leakage near community park", "Visible water leakage", "leakage", "high", "Sector 21 community park, Dwarka, New Delhi", "Dwarka", "Delhi", 28.5538, 77.0612, "in_progress"),
    ("DEL-002", "Damaged pipeline joint", "Pipeline joint appears damaged", "damaged_pipeline", "high", "Sector 12, Dwarka, New Delhi", "Dwarka", "Delhi", 28.5925, 77.0438, "submitted"),
    ("DEL-003", "Broken public water tap", "Public tap handle is broken", "broken_public_tap", "medium", "Sector 8 market, Rohini, New Delhi", "Rohini", "Delhi", 28.7072, 77.1086, "assigned"),
    ("DEL-004", "Street waterlogging reported", "Water pooled after a reported supply leak", "waterlogging", "medium", "Ajmal Khan Road, Karol Bagh, New Delhi", "Central Delhi", "Delhi", 28.6534, 77.1890, "under_review"),
    ("DEL-005", "Suspected water quality concern", "Citizen requested a quality check; photograph cannot verify contamination", "suspected_contamination", "high", "Mayur Vihar Phase I, New Delhi", "East Delhi", "Delhi", 28.6098, 77.2972, "submitted"),
    ("DEL-006", "Valve chamber cover damage", "Infrastructure cover is visibly damaged", "infrastructure_damage", "low", "Palam Extension, New Delhi", "South West Delhi", "Delhi", 28.5895, 77.0821, "resolved"),
    ("MUM-101", "Roadside pipeline leak", "Water is escaping near a road-side supply line", "leakage", "high", "Andheri East, Mumbai, Maharashtra", "Mumbai Suburban", "Maharashtra", 19.1178, 72.8509, "under_review"),
    ("BLR-201", "Damaged tap stand", "Public tap stand is loose", "broken_public_tap", "medium", "Indiranagar, Bengaluru, Karnataka", "Bengaluru Urban", "Karnataka", 12.9801, 77.6430, "submitted"),
    ("JAI-301", "Water accumulation near main", "Water accumulation reported beside a water main", "waterlogging", "low", "Malviya Nagar, Jaipur, Rajasthan", "Jaipur", "Rajasthan", 26.8524, 75.8275, "resolved"),
    ("CHE-401", "Suspected leak at valve chamber", "Inspection requested for damp surface around a valve", "leakage", "medium", "Adyar, Chennai, Tamil Nadu", "Chennai", "Tamil Nadu", 13.0041, 80.2230, "in_progress"),
]


def main() -> None:
    if settings.environment.lower() == "production" or os.getenv("GIS_ALLOW_SYNTHETIC_SEED", "").lower() != "true":
        raise SystemExit("Synthetic GIS seeding is disabled. Set GIS_ALLOW_SYNTHETIC_SEED=true in a non-production environment.")
    with SessionLocal() as db:
        if db.scalar(select(Complaint.id).where(Complaint.is_synthetic.is_(True)).limit(1)):
            raise SystemExit("Synthetic GIS records already exist; no records were changed.")
        names = sorted({row[5] for row in ASSETS} | {row[7] for row in INCIDENTS})
        jurisdiction_by_name: dict[str, Jurisdiction] = {}
        for name in names:
            matches = db.scalars(select(Jurisdiction).where(func.lower(func.trim(Jurisdiction.name)) == name.casefold(), Jurisdiction.is_active.is_(True))).all()
            if len(matches) > 1:
                raise SystemExit(f"Jurisdiction name {name!r} is ambiguous. Resolve it before seeding synthetic GIS data.")
            if matches:
                jurisdiction_by_name[name] = matches[0]
            else:
                slug = re.sub(r"[^a-z0-9]+", "-", name.casefold()).strip("-")
                jurisdiction = Jurisdiction(code=f"synthetic-{slug}", name=name, level="legacy")
                db.add(jurisdiction)
                jurisdiction_by_name[name] = jurisdiction
        db.flush()
        citizen = User(full_name="Synthetic GIS Reporter", email="gis.synthetic.reporter@example.invalid", password_hash=hash_password(uuid4().hex + uuid4().hex), role=UserRole.CITIZEN, jurisdiction="Delhi", is_verified=True)
        worker_user = User(full_name="Synthetic GIS Field Worker", email="gis.synthetic.worker@example.invalid", password_hash=hash_password(uuid4().hex + uuid4().hex), role=UserRole.FIELD_WORKER, jurisdiction="Delhi", is_verified=True)
        db.add_all([citizen, worker_user]); db.flush()
        all_jurisdiction_ids = {item.id for item in jurisdiction_by_name.values()}
        db.add_all([UserJurisdiction(user_id=user.id, jurisdiction_id=jurisdiction_id, is_primary=jurisdiction_by_name["Delhi"].id == jurisdiction_id) for user in (citizen, worker_user) for jurisdiction_id in all_jurisdiction_ids])
        worker = FieldWorker(user_id=worker_user.id, employee_code="DEMO-GIS-WORKER", zone="Delhi")
        assets = []
        for code, name, asset_type, address, area, jurisdiction, lat, lon, asset_status in ASSETS:
            assets.append(InfrastructureAsset(asset_code=code, name=name, asset_type=asset_type, address=address, latitude=lat, longitude=lon, location_geom=f"POINT({lon} {lat})", jurisdiction=jurisdiction, jurisdiction_id=jurisdiction_by_name[jurisdiction].id, status=asset_status, is_synthetic=True))
        db.add_all([worker, *assets]); db.flush()
        for code, title, description, category, priority, address, area, jurisdiction, lat, lon, status in INCIDENTS:
            db.add(Complaint(public_id=f"JR-DEMO-{code}", reporter_id=citizen.id, title=title, description=description, category=category, priority=Priority(priority), status=ComplaintStatus(status), address=address, latitude=lat, longitude=lon, location_geom=f"POINT({lon} {lat})", area=area, jurisdiction=jurisdiction, jurisdiction_id=jurisdiction_by_name[jurisdiction].id, is_synthetic=True))
        for index, asset in enumerate((assets[0], assets[1], assets[4], assets[7])):
            db.add(MaintenanceRecord(asset_id=asset.id, jurisdiction_id=asset.jurisdiction_id, performed_by_id=worker_user.id, summary=f"Synthetic inspection: {asset.name}", details="Example maintenance location for the prototype GIS view.", performed_at=datetime.now(timezone.utc) - timedelta(days=index + 1), is_synthetic=True))
        db.commit()
        print(f"Inserted {len(ASSETS)} synthetic assets, {len(INCIDENTS)} synthetic incidents, and 4 maintenance locations.")


if __name__ == "__main__":
    main()
