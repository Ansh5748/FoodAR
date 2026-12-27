"""3D Floor APIs: floor CRUD, layout persistence (with table sync) and public view.

Owner/manager only for writes (`edit_3d_floor`); read endpoints are open to any
staff role that works the floor.
"""

import logging
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from core.audit import log_action
from core.deps import (
    assert_restaurant_access,
    get_db,
    require_any_permission,
    require_permission,
)
from core.permissions import (
    ACCEPT_WAITER_CALLS,
    EDIT_3D_FLOOR,
    MANAGE_BOOKINGS,
    VIEW_ANALYTICS,
    VIEW_ORDERS,
)
from core.utils import new_id, serialize_doc, serialize_docs, utcnow
from core.ws_manager import emit
from models.common import dump
from models.floor import TABLE_KINDS, FloorCreate, FloorUpdate, LayoutUpdate
from services.availability_service import get_floor_view

logger = logging.getLogger(__name__)

router = APIRouter(tags=["floors"])

READ_PERMS = (VIEW_ORDERS, VIEW_ANALYTICS, MANAGE_BOOKINGS, EDIT_3D_FLOOR, ACCEPT_WAITER_CALLS)


async def _load_floor(db: Any, floor_id: str) -> Dict[str, Any]:
    floor = await db.floors.find_one({"id": floor_id})
    if not floor:
        raise HTTPException(status_code=404, detail="Floor not found")
    return floor


def _object_dicts(objects: List[Any]) -> List[Dict[str, Any]]:
    return [obj if isinstance(obj, dict) else dump(obj) for obj in objects]


async def sync_tables_from_layout(
    db: Any,
    restaurant_id: str,
    floor: Dict[str, Any],
    objects: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Upsert `tables` from table/booth layout objects; drop removed, unbooked tables."""
    now = utcnow()
    existing = {
        t["id"]: t
        for t in await db.tables.find({"restaurant_id": restaurant_id, "floor_id": floor["id"]}).to_list(2000)
    }

    seen: List[str] = []
    created = 0
    updated = 0

    for obj in objects:
        if obj.get("kind") not in TABLE_KINDS:
            continue
        table_id = obj.get("table_id") or new_id()
        obj["table_id"] = table_id
        seen.append(table_id)

        doc: Dict[str, Any] = {
            "id": table_id,
            "restaurant_id": restaurant_id,
            "floor_id": floor["id"],
            "label": obj.get("label") or f"T{len(seen)}",
            "zone": obj.get("zone"),
            "tags": obj.get("tags") or [],
            "shape": obj.get("shape") or ("booth" if obj.get("kind") == "booth" else "round"),
            "min_seats": int(obj.get("min_seats") or 2),
            "max_seats": int(obj.get("max_seats") or 4),
            "combinable_with": obj.get("combinable_with") or [],
            "perks": obj.get("perks") or [],
            "position": obj.get("position") or {},
            "rotation": obj.get("rotation") or {},
            "scale": obj.get("scale") or {"x": 1.0, "y": 1.0, "z": 1.0},
            "updated_at": now,
        }

        if table_id in existing:
            await db.tables.update_one({"id": table_id}, {"$set": doc})
            updated += 1
        else:
            doc.update(
                {
                    "status": "free",
                    "maintenance": False,
                    "qr_code_id": None,
                    "current_booking_id": None,
                    "created_at": now,
                }
            )
            await db.tables.insert_one(dict(doc))
            created += 1

    removed = 0
    for table_id, table in existing.items():
        if table_id in seen:
            continue
        if table.get("current_booking_id"):
            continue
        await db.tables.delete_one({"id": table_id})
        removed += 1

    return {"created": created, "updated": updated, "removed": removed, "table_ids": seen}


# ---- floors ---------------------------------------------------------------------
@router.get("/api/v2/restaurants/{restaurant_id}/floors")
async def list_floors(
    restaurant_id: str,
    principal: Dict[str, Any] = Depends(require_any_permission(*READ_PERMS)),
    db: Any = Depends(get_db),
):
    await assert_restaurant_access(db, principal, restaurant_id)
    floors = await db.floors.find({"restaurant_id": restaurant_id}).sort("level", 1).to_list(50)
    return serialize_docs(floors)


@router.post("/api/v2/restaurants/{restaurant_id}/floors")
async def create_floor(
    restaurant_id: str,
    payload: FloorCreate,
    principal: Dict[str, Any] = Depends(require_permission(EDIT_3D_FLOOR)),
    db: Any = Depends(get_db),
):
    restaurant = await assert_restaurant_access(db, principal, restaurant_id)
    now = utcnow()
    floor = dump(payload)
    floor.update(
        {
            "id": new_id(),
            "restaurant_id": restaurant_id,
            "objects": [],
            "is_active": True,
            "created_at": now,
            "updated_at": now,
        }
    )
    await db.floors.insert_one(dict(floor))
    await log_action(db, restaurant_id, "floor.create", actor=principal, target_type="floor", target_id=floor["id"], details={"name": floor.get("name")})
    await emit(restaurant_id, "floor.updated", {"floor_id": floor["id"], "action": "create"}, channel="floor")
    return serialize_doc(floor)


@router.get("/api/v2/floors/{floor_id}")
async def get_floor(
    floor_id: str,
    principal: Dict[str, Any] = Depends(require_any_permission(*READ_PERMS)),
    db: Any = Depends(get_db),
):
    floor = await _load_floor(db, floor_id)
    await assert_restaurant_access(db, principal, floor["restaurant_id"])
    return serialize_doc(floor)


@router.put("/api/v2/floors/{floor_id}")
async def update_floor(
    floor_id: str,
    payload: FloorUpdate,
    principal: Dict[str, Any] = Depends(require_permission(EDIT_3D_FLOOR)),
    db: Any = Depends(get_db),
):
    floor = await _load_floor(db, floor_id)
    await assert_restaurant_access(db, principal, floor["restaurant_id"])

    updates = dump(payload, exclude_none=True)
    if not updates:
        return serialize_doc(floor)
    updates["updated_at"] = utcnow()
    await db.floors.update_one({"id": floor_id}, {"$set": updates})
    floor.update(updates)
    await emit(floor["restaurant_id"], "floor.updated", {"floor_id": floor_id, "action": "update"}, channel="floor")
    return serialize_doc(floor)


@router.delete("/api/v2/floors/{floor_id}")
async def delete_floor(
    floor_id: str,
    principal: Dict[str, Any] = Depends(require_permission(EDIT_3D_FLOOR)),
    db: Any = Depends(get_db),
):
    floor = await _load_floor(db, floor_id)
    await assert_restaurant_access(db, principal, floor["restaurant_id"])

    await db.floors.delete_one({"id": floor_id})
    await db.tables.delete_many({"restaurant_id": floor["restaurant_id"], "floor_id": floor_id, "current_booking_id": None})
    await log_action(db, floor["restaurant_id"], "floor.delete", actor=principal, target_type="floor", target_id=floor_id, severity="warning")
    await emit(floor["restaurant_id"], "floor.updated", {"floor_id": floor_id, "action": "delete"}, channel="floor")
    return {"message": "Floor deleted", "id": floor_id}


@router.put("/api/v2/floors/{floor_id}/layout")
async def save_layout(
    floor_id: str,
    payload: LayoutUpdate,
    principal: Dict[str, Any] = Depends(require_permission(EDIT_3D_FLOOR)),
    db: Any = Depends(get_db),
):
    """Persist the full 3D scene graph from the owner floor builder."""
    floor = await _load_floor(db, floor_id)
    await assert_restaurant_access(db, principal, floor["restaurant_id"])

    objects = _object_dicts(payload.objects)
    sync = await sync_tables_from_layout(db, floor["restaurant_id"], floor, objects)

    updates: Dict[str, Any] = {"objects": objects, "updated_at": utcnow()}
    if payload.grid_size is not None:
        updates["grid_size"] = payload.grid_size
    if payload.lighting is not None:
        updates["lighting"] = dump(payload.lighting, exclude_none=True)
    if payload.background_color is not None:
        updates["background_color"] = payload.background_color
    if payload.zones is not None:
        updates["zones"] = [dump(z) for z in payload.zones]

    await db.floors.update_one({"id": floor_id}, {"$set": updates})
    floor.update(updates)

    await log_action(
        db,
        floor["restaurant_id"],
        "floor.layout_save",
        actor=principal,
        target_type="floor",
        target_id=floor_id,
        details=sync,
    )
    await emit(floor["restaurant_id"], "floor.updated", {"floor_id": floor_id, "action": "layout"}, channel="floor")
    return {"floor": serialize_doc(floor), "sync": sync}


# ---- public ---------------------------------------------------------------------
@router.get("/api/v2/public/restaurants/{restaurant_id}/floor-view")
async def public_floor_view(
    restaurant_id: str,
    floor_id: Optional[str] = Query(default=None),
    db: Any = Depends(get_db),
):
    """Anonymous read-only 3D floor snapshot used by the customer booking flow/AR."""
    restaurant = await db.restaurants.find_one({"id": restaurant_id})
    if not restaurant:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    return await get_floor_view(db, restaurant, floor_id=floor_id)
