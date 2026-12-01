from pydantic import BaseModel


class MonthlyComplaintCount(BaseModel):
    month: str
    received: int
    resolved: int


class NamedCount(BaseModel):
    name: str
    count: int


class AnalyticsSummary(BaseModel):
    total_complaints: int
    open_complaints: int
    in_progress_complaints: int
    resolved_complaints: int
    resolution_rate_percent: float
    total_assets: int
    quality_records: int
    critical_complaints: int = 0
    high_priority_complaints: int = 0
    average_resolution_hours: float | None = None
    active_assignments: int = 0
    active_field_workers: int = 0
    monthly_trends: list[MonthlyComplaintCount] = []
    category_distribution: list[NamedCount] = []
    status_distribution: list[NamedCount] = []
