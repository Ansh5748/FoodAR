"""Table APIs: CRUD, status lifecycle, merging, maintenance blocks, QR sheet, heatmap."""

import logging
from datetime import timedelta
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
from core.utils import as_float, as_int, new_id, serialize_doc, serialize_docs, utcnow
from core.ws_manager import emit
from models.common import dump
from models.table import (
    TABLE_STATUSES,
    TableCreate,
    TableMergeRequest,
    TableStatusUpdate,
    TableUpdate,
)
from services.qr_service import build_table_qr_sheet

logger = logging.getLogger(__name__)

router = APIRouter(tags=["tables"])

READ_PERMS = (VIEW_ORDERS, VIEW_ANALYTICS, MANAGE_BOOKINGS, EDIT_3D_FLOOR, ACCEPT_WAITER_CALLS)


async def _load_table(db: Any, table_id: str) -> Dict[str, Any]:
    table = await db.tables.find_one({"id": table_id})
    if not table:
        raise HTTPException(status_code=404, detail="Table not found")
    return table


# ---- CRUD -----------------------------------------------------------------------
@router.get("/api/v2/restaurants/{restaurant_id}/tables")
async def list_tables(
    restaurant_id: str,
    floor_id: Optional[str] = Query(default=None),
    zone: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    principal: Dict[str, Any] = Depends(require_any_permission(*READ_PERMS)),
    db: Any = Depends(get_db),
):
    await assert_restaurant_access(db, principal, restaurant_id)
    query: Dict[str, Any] = {"restaurant_id": restaurant_id}
    if floor_id:
        query["floor_id"] = floor_id
    if zone:
        query["zone"] = zone
    if status:
        query["status"] = status
    tables = await db.tables.find(query).sort("label", 1).to_list(2000)
    return serialize_docs(tables)


@router.post("/api/v2/restaurants/{restaurant_id}/tables")
async def create_table(
    restaurant_id: str,
    payload: TableCreate,
    principal: Dict[str, Any] = Depends(require_permission(EDIT_3D_FLOOR)),
    db: Any = Depends(get_db),
):
    await assert_restaurant_access(db, principal, restaurant_id)
    if payload.status not in TABLE_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid table status")

    now = utcnow()
    table = dump(payload)
    table.update(
        {
            "id": new_id(),
            "restaurant_id": restaurant_id,
            "maintenance": False,
            "qr_code_id": None,
            "current_booking_id": None,
            "current_session_id": None,
            "merged_into": None,
            "merged_table_ids": [],
            "dwell_minutes_total": 0.0,
            "revenue_total": 0.0,
            "created_at": now,
            "updated_at": now,
        }
    )
    await db.tables.insert_one(dict(table))
    await log_action(db, restaurant_id, "table.create", actor=principal, target_type="table", target_id=table["id"], details={"label": table.get("label")})
    await emit(restaurant_id, "table.status", {"table_id": table["id"], "status": table["status"], "action": "create"}, channel="floor")
    return serialize_doc(table)


@router.get("/api/v2/tables/{table_id}")
async def get_table(
    table_id: str,
    principal: Dict[str, Any] = Depends(require_any_permission(*READ_PERMS)),
    db: Any = Depends(get_db),
):
    table = await _load_table(db, table_id)
    await assert_restaurant_access(db, principal, table["restaurant_id"])
    return serialize_doc(table)


@router.put("/api/v2/tables/{table_id}")
async def update_table(
    table_id: str,
    payload: TableUpdate,
    principal: Dict[str, Any] = Depends(require_permission(EDIT_3D_FLOOR)),
    db: Any = Depends(get_db),
):
    table = await _load_table(db, table_id)
    await assert_restaurant_access(db, principal, table["restaurant_id"])

    updates = dump(payload, exclude_none=True)
    if "maintenance" in updates:
        maintenance = bool(updates.pop("maintenance"))
        updates["maintenance"] = maintenance
        if maintenance:
            updates["status"] = "blocked"
        elif table.get("status") == "blocked":
            updates["status"] = "free"

    if not updates:
        return serialize_doc(table)
    updates["updated_at"] = utcnow()
    await db.tables.update_one({"id": table_id}, {"$set": updates})
    table.update(updates)

    if "status" in updates:
        await emit(table["restaurant_id"], "table.status", {"table_id": table_id, "status": updates["status"]}, channel="floor")
    return serialize_doc(table)


@router.delete("/api/v2/tables/{table_id}")
async def delete_table(
    table_id: str,
    principal: Dict[str, Any] = Depends(require_permission(EDIT_3D_FLOOR)),
    db: Any = Depends(get_db),
):
    table = await _load_table(db, table_id)
    await assert_restaurant_access(db, principal, table["restaurant_id"])
    if table.get("current_booking_id"):
        raise HTTPException(status_code=409, detail="Table has an active booking; release it first")

    await db.tables.delete_one({"id": table_id})
    await log_action(db, table["restaurant_id"], "table.delete", actor=principal, target_type="table", target_id=table_id, severity="warning")
    await emit(table["restaurant_id"], "table.status", {"table_id": table_id, "status": "deleted"}, channel="floor")
    return {"message": "Table deleted", "id": table_id}


# ---- status lifecycle -----------------------------------------------------------
@router.patch("/api/v2/tables/{table_id}/status")
async def set_table_status(
    table_id: str,
    payload: TableStatusUpdate,
    principal: Dict[str, Any] = Depends(require_any_permission(EDIT_3D_FLOOR, ACCEPT_WAITER_CALLS, MANAGE_BOOKINGS)),
    db: Any = Depends(get_db),
):
    table = await _load_table(db, table_id)
    await assert_restaurant_access(db, principal, table["restaurant_id"])
    if payload.status not in TABLE_STATUSES:
        raise HTTPException(status_code=400, detail=f"status must be one of {', '.join(TABLE_STATUSES)}")
    if table.get("maintenance") and payload.status not in ("blocked",):
        raise HTTPException(status_code=409, detail="Table is under maintenance")

    now = utcnow()
    updates: Dict[str, Any] = {"status": payload.status, "updated_at": now}
    unset: Dict[str, Any] = {}
    if payload.status == "free":
        unset = {"current_booking_id": "", "current_session_id": ""}

    await db.tables.update_one({"id": table_id}, {"$set": updates, **({"$unset": unset} if unset else {})})
    table.update(updates)

    await log_action(
        db,
        table["restaurant_id"],
        "table.status",
        actor=principal,
        target_type="table",
        target_id=table_id,
        details={"status": payload.status, "reason": payload.reason},
    )
    await emit(table["restaurant_id"], "table.status", {"table_id": table_id, "status": payload.status, "reason": payload.reason}, channel="floor")
    return serialize_doc(table)


@router.post("/api/v2/tables/{table_id}/maintenance")
async def toggle_maintenance(
    table_id: str,
    enabled: bool = Query(default=True),
    principal: Dict[str, Any] = Depends(require_permission(EDIT_3D_FLOOR)),
    db: Any = Depends(get_db),
):
    table = await _load_table(db, table_id)
    await assert_restaurant_access(db, principal, table["restaurant_id"])

    now = utcnow()
    updates: Dict[str, Any] = {"maintenance": bool(enabled), "updated_at": now}
    updates["status"] = "blocked" if enabled else "free"

    await db.tables.update_one({"id": table_id}, {"$set": updates})
    table.update(updates)
    await log_action(
        db,
        table["restaurant_id"],
        "table.maintenance",
        actor=principal,
        target_type="table",
        target_id=table_id,
        details={"enabled": bool(enabled)},
    )
    await emit(table["restaurant_id"], "table.status", {"table_id": table_id, "status": updates["status"]}, channel="floor")
    return serialize_doc(table)


# ---- merging --------------------------------------------------------------------
@router.post("/api/v2/restaurants/{restaurant_id}/tables/merge")
async def merge_tables(
    restaurant_id: str,
    payload: TableMergeRequest,
    principal: Dict[str, Any] = Depends(require_permission(EDIT_3D_FLOOR)),
    db: Any = Depends(get_db),
):
    await assert_restaurant_access(db, principal, restaurant_id)

    primary = await db.tables.find_one({"id": payload.primary_table_id, "restaurant_id": restaurant_id})
    if not primary:
        raise HTTPException(status_code=404, detail="Primary table not found")
    if primary.get("merged_into"):
        raise HTTPException(status_code=409, detail="Primary table is already part of another merge")

    others = await db.tables.find(
        {"id": {"$in": [t for t in payload.table_ids if t != primary["id"]]}, "restaurant_id": restaurant_id}
    ).to_list(50)
    if not others:
        raise HTTPException(status_code=400, detail="No tables to merge")

    now = utcnow()
    merged_ids: List[str] = list(primary.get("merged_table_ids") or [])
    added_seats = 0
    for table in others:
        if table.get("current_booking_id"):
            raise HTTPException(status_code=409, detail=f"Table {table.get('label')} has an active booking")
        merged_ids.append(table["id"])
        added_seats += as_int(table.get("max_seats"), 0)
        await db.tables.update_one(
            {"id": table["id"]},
            {"$set": {"merged_into": primary["id"], "status": "blocked", "updated_at": now}},
        )

    snapshot = primary.get("merge_snapshot") or {"max_seats": primary.get("max_seats"), "label": primary.get("label")}
    await db.tables.update_one(
        {"id": primary["id"]},
        {
            "$set": {
                "merged_table_ids": merged_ids,
                "merge_snapshot": snapshot,
                "max_seats": as_int(snapshot.get("max_seats"), primary.get("max_seats")) + added_seats,
                "label": payload.label or primary.get("label"),
                "updated_at": now,
            }
        },
    )
    await log_action(db, restaurant_id, "table.merge", actor=principal, target_type="table", target_id=primary["id"], details={"merged": merged_ids})
    await emit(restaurant_id, "floor.updated", {"action": "merge", "table_id": primary["id"]}, channel="floor")

    updated = await db.tables.find_one({"id": primary["id"]})
    return serialize_doc(updated)


@router.post("/api/v2/tables/{table_id}/split")
async def split_table(
    table_id: str,
    principal: Dict[str, Any] = Depends(require_permission(EDIT_3D_FLOOR)),
    db: Any = Depends(get_db),
):
    primary = await _load_table(db, table_id)
    await assert_restaurant_access(db, principal, primary["restaurant_id"])

    children = list(primary.get("merged_table_ids") or [])
    now = utcnow()
    if children:
        await db.tables.update_many(
            {"id": {"$in": children}},
            {"$set": {"status": "free", "updated_at": now}, "$unset": {"merged_into": ""}},
        )

    snapshot = primary.get("merge_snapshot") or {}
    restore: Dict[str, Any] = {"merged_table_ids": [], "updated_at": now}
    if snapshot:
        restore["max_seats"] = snapshot.get("max_seats", primary.get("max_seats"))
        restore["label"] = snapshot.get("label", primary.get("label"))

    await db.tables.update_one(
        {"id": table_id},
        {"$set": restore, "$unset": {"merge_snapshot": ""}},
    )
    await log_action(db, primary["restaurant_id"], "table.split", actor=principal, target_type="table", target_id=table_id, details={"children": children})
    await emit(primary["restaurant_id"], "floor.updated", {"action": "split", "table_id": table_id}, channel="floor")

    return serialize_doc(await db.tables.find_one({"id": table_id}))


# ---- batch QR sheet -------------------------------------------------------------
@router.get("/api/v2/restaurants/{restaurant_id}/tables/qr-sheet")
async def table_qr_sheet(
    restaurant_id: str,
    floor_id: Optional[str] = Query(default=None),
    principal: Dict[str, Any] = Depends(require_any_permission(EDIT_3D_FLOOR, MANAGE_BOOKINGS, VIEW_ORDERS)),
    db: Any = Depends(get_db),
):
    restaurant = await assert_restaurant_access(db, principal, restaurant_id)
    return await build_table_qr_sheet(db, restaurant, floor_id=floor_id)


# ---- revenue / dwell heatmap ----------------------------------------------------
@router.get("/api/v2/restaurants/{restaurant_id}/tables/heatmap")
async def table_heatmap(
    restaurant_id: str,
    days: int = Query(default=30, ge=1, le=180),
    principal: Dict[str, Any] = Depends(require_permission(VIEW_ANALYTICS)),
    db: Any = Depends(get_db),
):
    await assert_restaurant_access(db, principal, restaurant_id)

    since = utcnow() - timedelta(days=days)
    bookings = await db.bookings.find(
        {
            "restaurant_id": restaurant_id,
            "status": {"$in": ["confirmed", "seated", "completed"]},
            "slot_start": {"$gte": since},
        }
    ).to_list(20000)

    stats: Dict[str, Dict[str, float]] = {}
    for booking in bookings:
        table_id = booking.get("table_id")
        if not table_id:
            continue
        entry = stats.setdefault(table_id, {"bookings": 0, "guests": 0})
        entry["bookings"] += 1
        entry["guests"] += as_int(booking.get("party_size"), 0)

    tables = await db.tables.find({"restaurant_id": restaurant_id}).to_list(2000)
    max_bookings = max((s["bookings"] for s in stats.values()), default=0) or 1

    items = []
    for table in tables:
        entry = stats.get(table["id"], {"bookings": 0, "guests": 0})
        items.append(
            {
                "table_id": table["id"],
                "label": table.get("label"),
                "zone": table.get("zone"),
                "floor_id": table.get("floor_id"),
                "position": table.get("position"),
                "bookings": int(entry["bookings"]),
                "guests": int(entry["guests"]),
                "revenue_total": as_float(table.get("revenue_total"), 0.0),
                "dwell_minutes_total": as_float(table.get("dwell_minutes_total"), 0.0),
                "intensity": round(entry["bookings"] / max_bookings, 3),
            }
        )

    items.sort(key=lambda i: i["bookings"], reverse=True)
    return {
        "restaurant_id": restaurant_id,
        "days": days,
        "metric": "bookings",
        "max_bookings": max_bookings,
        "tables": items,
    }
