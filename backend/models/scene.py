"""3D scene manager models: at most 2 saved scene slots per restaurant.

Each restaurant keeps at most two generated/edited 3D scenes (`slot_1`,
`slot_2`) with exactly one marked `active_for_guests` - the scene guests see in
the walkthrough and the booking flow.
"""

from typing import Any, Dict, Optional

from pydantic import BaseModel, Field

SCENE_SLOTS = ["slot_1", "slot_2"]

# Accept the many ways a client may spell a slot ("slot_1", "1", 1, "slot-1",
# "slot1", "Slot 1", …) and collapse them onto the two canonical ids so an owner
# can never trip the "Invalid slot" guard with a cosmetic typo.
_SLOT_ALIASES = {
    "1": "slot_1",
    "01": "slot_1",
    "slot1": "slot_1",
    "slot_1": "slot_1",
    "slot-1": "slot_1",
    "slot 1": "slot_1",
    "2": "slot_2",
    "02": "slot_2",
    "slot2": "slot_2",
    "slot_2": "slot_2",
    "slot-2": "slot_2",
    "slot 2": "slot_2",
}


def normalize_slot(value: Any) -> Optional[str]:
    """Return the canonical slot id for ``value`` or ``None`` when unrecognised.

    Handles canonical ids, numeric ``1`` / ``2`` (int or str), and the common
    ``slot-1`` / ``slot1`` / ``Slot 1`` spellings. ``None``/empty input is
    treated as "not provided" (also ``None``), which the service layer maps to
    "pick the first free slot".
    """
    if value is None:
        return None
    if isinstance(value, int):
        return SCENE_SLOTS[value - 1] if 1 <= value <= len(SCENE_SLOTS) else None
    text = str(value).strip().lower()
    if not text:
        return None
    return _SLOT_ALIASES.get(text)


class SceneSave(BaseModel):
    """Create/regenerate a scene in a slot from a parametric template."""

    template_id: str
    params: Dict[str, Any] = Field(default_factory=dict)
    name: Optional[str] = None
    slot: Optional[str] = None  # auto-picks first free slot when omitted
    mark_active: bool = False


class SceneActivate(BaseModel):
    slot: str


class SceneRename(BaseModel):
    name: str
