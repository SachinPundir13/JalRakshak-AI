from datetime import datetime

from pydantic import BaseModel


class GISFeature(BaseModel):
    id: str
    kind: str
    category: str
    title: str
    status: str
    latitude: float
    longitude: float
    address: str
    area: str
    jurisdiction: str
    priority: str | None = None
    public_id: str | None = None
    reported_at: datetime | None = None
    is_synthetic: bool
    detail: str | None = None


class GISCount(BaseModel):
    name: str
    count: int


class GISStatistics(BaseModel):
    total_incidents: int
    open_incidents: int
    assets: int
    maintenance_locations: int
    by_category: list[GISCount]
    by_area: list[GISCount]
    synthetic_features: int


class GISFeatureCollection(BaseModel):
    data_source: str
    features: list[GISFeature]
    truncated: bool = False
    statistics: GISStatistics


class GISNearbyFeature(BaseModel):
    id: str
    kind: str
    category: str
    title: str
    status: str
    latitude: float
    longitude: float
    jurisdiction: str
    is_synthetic: bool
    distance_m: float
