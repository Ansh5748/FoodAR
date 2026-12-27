"""Shared model primitives."""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class Vec3(BaseModel):
    x: float = 0.0
    y: float = 0.0
    z: float = 0.0


class Zone(BaseModel):
    id: str
    name: str
    tags: List[str] = Field(default_factory=list)  # Window, Patio, VIP, AC ...
    color: Optional[str] = None


def dump(model: BaseModel, exclude_none: bool = False) -> Dict[str, Any]:
    """pydantic v1/v2 friendly dict dump."""
    if hasattr(model, "model_dump"):
        return model.model_dump(exclude_none=exclude_none)
    return model.dict(exclude_none=exclude_none)
