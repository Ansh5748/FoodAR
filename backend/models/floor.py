"""3D floor models: a floor stores a JSON scene graph plus lighting presets."""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from .common import Vec3, Zone

# Object kinds the floor builder may place.
LAYOUT_KINDS = [
    "table", "booth", "wall", "counter", "bar",
    "decor", "entrance", "pillar", "plant",
]

# Kinds that become bookable tables.
TABLE_KINDS = ("table", "booth")


class LightingPreset(BaseModel):
    mode: str = "day"  # day | evening
    ambient_intensity: float = 0.75
    sun_intensity: float = 1.0
    color: Optional[str] = None
    fog: bool = False


class LayoutObject(BaseModel):
    """A single node in the floor scene graph.

    Objects whose `kind` is a table/booth carry the seating attributes that get
    synchronised into the `tables` collection.
    """

    id: Optional[str] = None
    kind: str = "table"
    label: Optional[str] = None
    table_id: Optional[str] = None

    position: Vec3 = Field(default_factory=Vec3)
    rotation: Vec3 = Field(default_factory=Vec3)
    scale: Vec3 = Field(default_factory=lambda: Vec3(x=1.0, y=1.0, z=1.0))

    geometry: Dict[str, Any] = Field(default_factory=dict)
    color: Optional[str] = None

    # seating metadata (tables / booths)
    zone: Optional[str] = None
    tags: List[str] = Field(default_factory=list)
    shape: Optional[str] = None
    min_seats: Optional[int] = None
    max_seats: Optional[int] = None
    combinable_with: List[str] = Field(default_factory=list)
    perks: List[str] = Field(default_factory=list)

    meta: Dict[str, Any] = Field(default_factory=dict)


class FloorCreate(BaseModel):
    restaurant_id: str
    name: str
    level: int = 0
    zones: List[Zone] = Field(default_factory=list)
    grid_size: float = 12.0
    lighting: LightingPreset = Field(default_factory=LightingPreset)
    background_color: Optional[str] = None


class FloorUpdate(BaseModel):
    name: Optional[str] = None
    level: Optional[int] = None
    zones: Optional[List[Zone]] = None
    grid_size: Optional[float] = None
    lighting: Optional[LightingPreset] = None
    background_color: Optional[str] = None
    is_active: Optional[bool] = None


class LayoutUpdate(BaseModel):
    """Full layout save from the owner 3D floor builder."""

    objects: List[LayoutObject] = Field(default_factory=list)
    grid_size: Optional[float] = None
    lighting: Optional[LightingPreset] = None
    background_color: Optional[str] = None
    zones: Optional[List[Zone]] = None
