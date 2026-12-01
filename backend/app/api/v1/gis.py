from collections import Counter
from math import cos, radians, sin, asin, sqrt
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import cast, func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import accessible_jurisdiction_ids, get_current_user
from app.db import get_db
from app.models.entities import Assignment, Complaint, ComplaintStatus, FieldWorker, InfrastructureAsset, MaintenanceRecord, User, UserRole
from app.schemas.gis import GISCount, GISFeature, GISFeatureCollection, GISNearbyFeature, GISStatistics

router = APIRouter(prefix="/gis", tags=["GIS monitoring"])
_MAX_FEATURES_PER_LAYER = 500


def _postgis_nearby_expressions(model, latitude: float, longitude: float, radius_m: float):
    from geoalchemy2 import Geography

    latitude_delta = radius_m / 111_320
    longitude_delta = min(180.0, radius_m / max(1.0, 111_320 * cos(radians(latitude))))
    geography = Geography(geometry_type="POINT", srid=4326, spatial_index=False)
    origin_geometry = func.ST_SetSRID(func.ST_MakePoint(longitude, latitude), 4326)
    origin_geography = cast(origin_geometry, geography)
    feature_geography = cast(model.location_geom, geography)
    envelope = func.ST_MakeEnvelope(longitude - longitude_delta, latitude - latitude_delta, longitude + longitude_delta, latitude + latitude_delta, 4326)
    distance = func.ST_Distance(feature_geography, origin_geography)
    return origin_geography, feature_geography, envelope, distance


def _bounded(stmt, model, db: Session, west: float | None, south: float | None, east: float | None, north: float | None):
    if west is None:
        return stmt
    if db.bind.dialect.name == "postgresql":
        envelope = func.ST_MakeEnvelope(west, south, east, north, 4326)
        return stmt.where(func.ST_Intersects(model.location_geom, envelope))
    return stmt.where(model.longitude.between(west, east), model.latitude.between(south, north))


@router.get("/features", response_model=GISFeatureCollection)
def gis_features(
    west: float | None = Query(default=None, ge=-180, le=180),
    south: float | None = Query(default=None, ge=-90, le=90),
    east: float | None = Query(default=None, ge=-180, le=180),
    north: float | None = Query(default=None, ge=-90, le=90),
    status: list[ComplaintStatus] = Query(default=[]),
    category: list[str] = Query(default=[]),
    search: str | None = Query(default=None, max_length=120),
    layers: list[str] = Query(default=["incidents", "assets", "maintenance"]),
    limit: int = Query(default=500, ge=1, le=_MAX_FEATURES_PER_LAYER),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    bounds = (west, south, east, north)
    if any(value is None for value in bounds) and not all(value is None for value in bounds):
        raise HTTPException(status_code=422, detail="Supply all four map bounds or omit all of them")
    if west is not None and (west >= east or south >= north):
        raise HTTPException(status_code=422, detail="Map bounds must have west < east and south < north")
    if west is not None and (east - west > 20 or north - south > 15):
        raise HTTPException(status_code=422, detail="Map viewport is too large; zoom in before loading features")
    allowed_layers = {"incidents", "assets", "maintenance"}
    if not set(layers).issubset(allowed_layers):
        raise HTTPException(status_code=422, detail="Unknown GIS layer")

    features: list[GISFeature] = []
    incident_features: list[GISFeature] = []
    truncated = False
    scope_ids = accessible_jurisdiction_ids(db, user)
    if "incidents" in layers:
        stmt = select(Complaint).where(Complaint.latitude.is_not(None), Complaint.longitude.is_not(None)).order_by(Complaint.created_at.desc()).limit(limit + 1)
        stmt = _bounded(stmt, Complaint, db, west, south, east, north)
        if user.role == UserRole.CITIZEN:
            stmt = stmt.where(Complaint.reporter_id == user.id)
        elif user.role == UserRole.FIELD_WORKER:
            stmt = stmt.join(Assignment).join(FieldWorker).where(FieldWorker.user_id == user.id)
        elif scope_ids is not None:
            stmt = stmt.where(Complaint.jurisdiction_id.in_(scope_ids)) if scope_ids else stmt.where(False)
        if status:
            stmt = stmt.where(Complaint.status.in_(status))
        if category:
            stmt = stmt.where(Complaint.category.in_(category))
        if search:
            pattern = f"%{search}%"
            stmt = stmt.where(or_(Complaint.title.ilike(pattern), Complaint.address.ilike(pattern), Complaint.area.ilike(pattern), Complaint.public_id.ilike(pattern)))
        complaints = db.scalars(stmt).all()
        truncated |= len(complaints) > limit
        for complaint in complaints[:limit]:
            feature = GISFeature(
                id=str(complaint.id), kind="incident", category=complaint.category,
                title=complaint.title, status=complaint.status.value, latitude=complaint.latitude,
                longitude=complaint.longitude, address=complaint.address,
                area=complaint.area or complaint.jurisdiction or "Unspecified area",
                jurisdiction=complaint.jurisdiction or "Unspecified jurisdiction",
                priority=complaint.priority.value, public_id=complaint.public_id,
                reported_at=complaint.created_at, is_synthetic=complaint.is_synthetic,
                # Complaint narratives can contain personal details. Public map
                # popups expose only operational fields and the public reference.
                detail=None,
            )
            features.append(feature)
            incident_features.append(feature)

    asset_count = 0
    if "assets" in layers:
        stmt = select(InfrastructureAsset).where(InfrastructureAsset.latitude.is_not(None), InfrastructureAsset.longitude.is_not(None)).order_by(InfrastructureAsset.asset_code).limit(limit + 1)
        stmt = _bounded(stmt, InfrastructureAsset, db, west, south, east, north)
        if scope_ids is not None:
            stmt = stmt.where(InfrastructureAsset.jurisdiction_id.in_(scope_ids)) if scope_ids else stmt.where(False)
        if search:
            pattern = f"%{search}%"
            stmt = stmt.where(or_(InfrastructureAsset.name.ilike(pattern), InfrastructureAsset.address.ilike(pattern), InfrastructureAsset.asset_code.ilike(pattern)))
        assets = db.scalars(stmt).all()
        truncated |= len(assets) > limit
        for asset in assets[:limit]:
            features.append(GISFeature(id=str(asset.id), kind="asset", category=asset.asset_type, title=asset.name, status=asset.status, latitude=asset.latitude, longitude=asset.longitude, address=asset.address, area=asset.jurisdiction, jurisdiction=asset.jurisdiction, is_synthetic=asset.is_synthetic, detail=asset.asset_code))
            asset_count += 1

    maintenance_count = 0
    if "maintenance" in layers:
        stmt = select(MaintenanceRecord, InfrastructureAsset).join(InfrastructureAsset, MaintenanceRecord.asset_id == InfrastructureAsset.id).where(InfrastructureAsset.latitude.is_not(None), InfrastructureAsset.longitude.is_not(None)).order_by(MaintenanceRecord.performed_at.desc()).limit(limit + 1)
        if west is not None:
            if db.bind.dialect.name == "postgresql":
                stmt = stmt.where(func.ST_Intersects(InfrastructureAsset.location_geom, func.ST_MakeEnvelope(west, south, east, north, 4326)))
            else:
                stmt = stmt.where(InfrastructureAsset.longitude.between(west, east), InfrastructureAsset.latitude.between(south, north))
        if scope_ids is not None:
            stmt = stmt.where(InfrastructureAsset.jurisdiction_id.in_(scope_ids)) if scope_ids else stmt.where(False)
        if user.role == UserRole.FIELD_WORKER:
            stmt = stmt.where(MaintenanceRecord.performed_by_id == user.id)
        elif user.role == UserRole.CITIZEN:
            stmt = stmt.where(False)
        if search:
            pattern = f"%{search}%"
            stmt = stmt.where(or_(MaintenanceRecord.summary.ilike(pattern), InfrastructureAsset.name.ilike(pattern), InfrastructureAsset.address.ilike(pattern)))
        maintenance_rows = db.execute(stmt).all()
        truncated |= len(maintenance_rows) > limit
        for record, asset in maintenance_rows[:limit]:
            features.append(GISFeature(id=str(record.id), kind="maintenance", category="maintenance", title=record.summary, status="recorded", latitude=asset.latitude, longitude=asset.longitude, address=asset.address, area=asset.jurisdiction, jurisdiction=asset.jurisdiction, reported_at=record.performed_at, is_synthetic=record.is_synthetic, detail=asset.asset_code))
            maintenance_count += 1

    category_counts = Counter(feature.category for feature in incident_features)
    area_counts = Counter(feature.area for feature in incident_features)
    open_count = sum(feature.status not in (ComplaintStatus.RESOLVED.value, ComplaintStatus.REJECTED.value) for feature in incident_features)
    synthetic_count = sum(feature.is_synthetic for feature in features)
    return GISFeatureCollection(
        data_source="mixed_synthetic_and_operational" if synthetic_count else "operational_database",
        features=features,
        truncated=truncated,
        statistics=GISStatistics(
            total_incidents=len(incident_features), open_incidents=open_count,
            assets=asset_count, maintenance_locations=maintenance_count,
            by_category=[GISCount(name=name, count=count) for name, count in category_counts.most_common()],
            by_area=[GISCount(name=name, count=count) for name, count in area_counts.most_common()],
            synthetic_features=synthetic_count,
        ),
    )


@router.get("/nearby", response_model=list[GISNearbyFeature])
def gis_nearby(
    latitude: float = Query(ge=-90, le=90),
    longitude: float = Query(ge=-180, le=180),
    radius_m: float = Query(default=1000, gt=0, le=100_000),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Find visible incidents and assets by geodesic radius (metres)."""
    scope_ids = accessible_jurisdiction_ids(db, user)
    origin_lat = radians(latitude)
    origin_lon = radians(longitude)
    lat_delta = radius_m / 111_320
    lon_delta = min(180.0, radius_m / max(1.0, 111_320 * cos(origin_lat)))
    results: list[GISNearbyFeature] = []

    for model, kind in ((Complaint, "incident"), (InfrastructureAsset, "asset")):
        stmt = select(model).where(model.latitude.is_not(None), model.longitude.is_not(None))
        if model is Complaint:
            if user.role == UserRole.CITIZEN:
                stmt = stmt.where(Complaint.reporter_id == user.id)
            elif user.role == UserRole.FIELD_WORKER:
                stmt = stmt.join(Assignment, (Assignment.complaint_id == Complaint.id) & (Assignment.jurisdiction_id == Complaint.jurisdiction_id)).join(FieldWorker).where(FieldWorker.user_id == user.id).distinct()
            elif scope_ids is not None:
                stmt = stmt.where(Complaint.jurisdiction_id.in_(scope_ids)) if scope_ids else stmt.where(False)
        elif scope_ids is not None:
            stmt = stmt.where(InfrastructureAsset.jurisdiction_id.in_(scope_ids)) if scope_ids else stmt.where(False)

        if db.bind.dialect.name == "postgresql":
            origin_geography, feature_geography, envelope, distance = _postgis_nearby_expressions(model, latitude, longitude, radius_m)
            stmt = stmt.add_columns(distance.label("distance_m")).where(
                model.location_geom.is_not(None),
                func.ST_Intersects(model.location_geom, envelope),
                func.ST_DWithin(feature_geography, origin_geography, radius_m),
            ).order_by(distance).limit(limit)
            rows = [(item, float(meters)) for item, meters in db.execute(stmt)]
        else:
            stmt = stmt.where(model.latitude.between(latitude - lat_delta, latitude + lat_delta), model.longitude.between(longitude - lon_delta, longitude + lon_delta)).limit(1000)
            rows = []
            for item in db.scalars(stmt):
                lat1, lat2 = origin_lat, radians(item.latitude)
                delta_lat, delta_lon = lat2 - origin_lat, radians(item.longitude) - origin_lon
                haversine = sin(delta_lat / 2) ** 2 + cos(origin_lat) * cos(lat2) * sin(delta_lon / 2) ** 2
                meters = 6_371_000 * 2 * asin(sqrt(min(1.0, max(0.0, haversine))))
                if meters <= radius_m:
                    rows.append((item, meters))
            rows.sort(key=lambda row: row[1])
            rows = rows[:limit]

        for item, meters in rows:
            results.append(GISNearbyFeature(
                id=str(item.id), kind=kind,
                category=item.category if kind == "incident" else item.asset_type,
                title=item.title if kind == "incident" else item.name,
                status=item.status.value if kind == "incident" else item.status,
                latitude=item.latitude, longitude=item.longitude,
                jurisdiction=item.jurisdiction or "Unspecified jurisdiction",
                is_synthetic=item.is_synthetic, distance_m=round(meters, 2),
            ))

    results.sort(key=lambda feature: feature.distance_m)
    return results[:limit]
