"""Table models: status lifecycle, seating capacity, zones and merging."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field

from .common import Vec3

TABLE_STATUSES = ["free", "held", "reserved", "occupied", "cleaning", "blocked"]
TABLE_SHAPES = ["round", "square", "rect", "booth"]


class TableCreate(BaseModel):
    restaurant_id: str
    floor_id: str
    label: str
    zone: Optional[str] = None
    tags: List[str] = Field(default_factory=list)
    shape: str = "round"
    min_seats: int = 2
    max_seats: int = 4
    combinable_with: List[str] = Field(default_factory=list)
    perks: List[str] = Field(default_factory=list)
    position: Vec3 = Field(default_factory=Vec3)
    rotation: Vec3 = Field(default_factory=Vec3)
    scale: Vec3 = Field(default_factory=lambda: Vec3(x=1.0, y=1.0, z=1.0))
    status: str = "free"


class TableUpdate(BaseModel):
    label: Optional[str] = None
    zone: Optional[str] = None
    tags: Optional[List[str]] = None
    shape: Optional[str] = None
    min_seats: Optional[int] = None
    max_seats: Optional[int] = None
    combinable_with: Optional[List[str]] = None
    perks: Optional[List[str]] = None
    position: Optional[Vec3] = None
    rotation: Optional[Vec3] = None
    scale: Optional[Vec3] = None
    maintenance: Optional[bool] = None
    floor_id: Optional[str] = None


class TableStatusUpdate(BaseModel):
    status: str
    reason: Optional[str] = None


class TableMergeRequest(BaseModel):
    restaurant_id: str
    primary_table_id: str
    table_ids: List[str] = Field(default_factory=list)
    label: Optional[str] = None


class TableSplitRequest(BaseModel):
    restaurant_id: str


class TableRecord(BaseModel):
    id: str
    restaurant_id: str
    floor_id: str
    label: str
    zone: Optional[str] = None
    tags: List[str] = Field(default_factory=list)
    shape: str = "round"
    min_seats: int = 2
    max_seats: int = 4
    combinable_with: List[str] = Field(default_factory=list)
    perks: List[str] = Field(default_factory=list)
    status: str = "free"
    maintenance: bool = False
    position: Vec3 = Field(default_factory=Vec3)
    rotation: Vec3 = Field(default_factory=Vec3)
    scale: Vec3 = Field(default_factory=lambda: Vec3(x=1.0, y=1.0, z=1.0))
    qr_code_id: Optional[str] = None
    current_booking_id: Optional[str] = None
    current_session_id: Optional[str] = None
    merged_into: Optional[str] = None
    merged_table_ids: List[str] = Field(default_factory=list)
    dwell_minutes_total: float = 0.0
    revenue_total: float = 0.0
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
