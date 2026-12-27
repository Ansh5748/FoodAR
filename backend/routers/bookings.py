"""Booking APIs.

Guest (anonymous, rate-limited): availability, 4-minute hold, confirm, view /
modify / cancel via signed manage links, live waitlist join.

Staff (auth + `manage_bookings`): booking list, counter/host creation, status
transitions, waitlist seating and per-restaurant booking policy.
"""

import logging
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from core.audit import log_action
from core.deps import (
    assert_restaurant_access,
    get_db,
    require_any_permission,
    require_permission,
)
from core.permissions import MANAGE_BOOKINGS, PROCESS_BILLS, VIEW_ORDERS
from core.rate_limit import rate_limit
from core.security import generate_token
from core.utils import as_int, new_id, serialize_doc, serialize_docs, utcnow
from core.ws_manager import emit
from models.booking import (
    BookingConfirm,
    BookingModify,
    BookingSettings,
    BookingStatusUpdate,
    BookingTokenRequest,
    HoldRequest,
    OCCASIONS,
    StaffBookingCreate,
    WaitlistJoin,
)
from models.common import dump
from services.availability_service import get_availability
from services.booking_service import (
    cancel_booking,
    confirm_booking,
    create_hold,
    create_staff_booking,
    get_booking_by_token,
    merged_settings,
    modify_booking,
    public_booking,
    public_settings,
    set_booking_status,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["bookings"])


async def _load_restaurant(db: Any, restaurant_id: str) -> Dict[str, Any]:
    restaurant = await db.restaurants.find_one({"id": restaurant_id})
    if not restaurant:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    return restaurant


async def _guest_guard(request: Request, scope: str, limit: int = 12, window: int = 60) -> None:
    host = request.client.host if request.client else "unknown"
    allowed, retry_after = await rate_limit(f"{scope}:{host}", limit, window)
    if not allowed:
        raise HTTPException(status_code=429, detail=f"Too many requests. Try again in {int(retry_after)}s")


# ---- public: settings & availability -------------------------------------------
@router.get("/api/v2/public/restaurants/{restaurant_id}/booking-settings")
async def public_booking_settings(restaurant_id: str, db: Any = Depends(get_db)):
    restaurant = await _load_restaurant(db, restaurant_id)
    settings = merged_settings(restaurant)
    return {
        "restaurant_id": restaurant_id,
        "restaurant_name": restaurant.get("name"),
        "occasions": [o for o in OCCASIONS if o],
        **public_settings(settings),
    }


@router.get("/api/v2/public/restaurants/{restaurant_id}/availability")
async def public_availability(
    restaurant_id: str,
    date: Optional[str] = Query(default=None),
    party_size: int = Query(default=2, ge=1, le=50),
    zone: Optional[str] = Query(default=None),
    floor_id: Optional[str] = Query(default=None),
    db: Any = Depends(get_db),
):
    restaurant = await _load_restaurant(db, restaurant_id)
    return await get_availability(db, restaurant, date=date, party_size=party_size, zone=zone, floor_id=floor_id)


# ---- public: hold -> confirm ----------------------------------------------------
@router.post("/api/v2/public/restaurants/{restaurant_id}/bookings/hold")
async def public_hold(
    restaurant_id: str,
    payload: HoldRequest,
    request: Request,
    db: Any = Depends(get_db),
):
    await _guest_guard(request, "booking-hold", limit=15, window=60)
    restaurant = await _load_restaurant(db, restaurant_id)
    hold = await create_hold(
        db,
        restaurant,
        table_id=payload.table_id,
        slot_start=payload.slot_start,
        party_size=payload.party_size,
        zone=payload.zone,
        guest_name=payload.guest_name,
    )
    return {
        "booking_id": hold["id"],
        "token": hold["status_token"],
        "hold_expires_at": hold["hold_expires_at"],
        "slot_start": hold["slot_start"],
        "slot_end": hold["slot_end"],
        "table": {"table_id": hold["table_id"], "label": hold.get("table_label"), "zone": hold.get("zone")},
        "party_size": hold["party_size"],
    }


@router.post("/api/v2/public/bookings/confirm")
async def public_confirm(payload: BookingConfirm, request: Request, db: Any = Depends(get_db)):
    await _guest_guard(request, "booking-confirm", limit=20, window=60)
    booking = await get_booking_by_token(db, payload.token)
    if not booking:
        raise HTTPException(status_code=404, detail="Invalid or expired booking link")
    restaurant = await _load_restaurant(db, booking["restaurant_id"])
    return await confirm_booking(db, restaurant, payload)


@router.get("/api/v2/public/bookings/{token}")
async def public_view_booking(token: str, db: Any = Depends(get_db)):
    booking = await get_booking_by_token(db, token)
    if not booking:
        raise HTTPException(status_code=404, detail="Invalid or expired booking link")
    restaurant = await _load_restaurant(db, booking["restaurant_id"])
    view = public_booking(booking, include_token=True)
    view["restaurant_name"] = restaurant.get("name")
    view["restaurant_address"] = restaurant.get("address")
    view["restaurant_phone"] = restaurant.get("phone")
    view["settings"] = public_settings(merged_settings(restaurant))
    return view


@router.post("/api/v2/public/bookings/modify")
async def public_modify(payload: BookingModify, request: Request, db: Any = Depends(get_db)):
    await _guest_guard(request, "booking-modify", limit=20, window=60)
    booking = await get_booking_by_token(db, payload.token)
    if not booking:
        raise HTTPException(status_code=404, detail="Invalid or expired booking link")
    restaurant = await _load_restaurant(db, booking["restaurant_id"])
    return await modify_booking(db, restaurant, payload)


@router.post("/api/v2/public/bookings/cancel")
async def public_cancel(payload: BookingTokenRequest, request: Request, db: Any = Depends(get_db)):
    await _guest_guard(request, "booking-cancel", limit=20, window=60)
    booking = await get_booking_by_token(db, payload.token)
    if not booking:
        raise HTTPException(status_code=404, detail="Invalid or expired booking link")
    restaurant = await _load_restaurant(db, booking["restaurant_id"])
    return await cancel_booking(db, restaurant, payload.token)


# ---- public: waitlist -----------------------------------------------------------
@router.post("/api/v2/public/restaurants/{restaurant_id}/waitlist")
async def join_waitlist(restaurant_id: str, payload: WaitlistJoin, request: Request, db: Any = Depends(get_db)):
    await _guest_guard(request, "waitlist-join", limit=10, window=300)
    restaurant = await _load_restaurant(db, restaurant_id)
    settings = merged_settings(restaurant)
    now = utcnow()

    doc = {
        "id": new_id(),
        "restaurant_id": restaurant_id,
        "guest_name": payload.guest_name,
        "guest_email": payload.guest_email,
        "guest_phone": payload.guest_phone,
        "party_size": as_int(payload.party_size, 2),
        "desired_time": payload.desired_time,
        "notes": payload.notes,
        "status": "waiting",
        "token": generate_token(18),
        "escalated": False,
        "tz_offset_minutes": settings["tz_offset_minutes"],
        "created_at": now,
        "updated_at": now,
    }
    await db.waitlist.insert_one(dict(doc))

    position = await db.waitlist.count_documents({"restaurant_id": restaurant_id, "status": "waiting"})
    await emit(restaurant_id, "waitlist.joined", {"waitlist_id": doc["id"], "party_size": doc["party_size"], "position": position}, channel="waitlist", require_staff=True)

    return {
        "waitlist_id": doc["id"],
        "token": doc["token"],
        "position": position,
        "party_size": doc["party_size"],
        "status": doc["status"],
        "estimated_wait_minutes": max(5, position * 12),
    }


@router.get("/api/v2/public/restaurants/{restaurant_id}/waitlist/status")
async def public_waitlist_status(restaurant_id: str, token: str = Query(...), db: Any = Depends(get_db)):
    entry = await db.waitlist.find_one({"restaurant_id": restaurant_id, "token": token})
    if not entry:
        raise HTTPException(status_code=404, detail="Waitlist entry not found")

    position = 0
    if entry.get("status") == "waiting":
        position = await db.waitlist.count_documents(
            {"restaurant_id": restaurant_id, "status": "waiting", "created_at": {"$lte": entry["created_at"]}}
        )
    out = serialize_doc(entry)
    out.pop("token", None)
    out["position"] = position
    out["estimated_wait_minutes"] = max(0, position * 12)
    return out


# ---- staff: bookings ------------------------------------------------------------
@router.get("/api/v2/restaurants/{restaurant_id}/bookings")
async def list_bookings(
    restaurant_id: str,
    status: Optional[str] = Query(default=None),
    date: Optional[str] = Query(default=None),
    table_id: Optional[str] = Query(default=None),
    limit: int = Query(default=200, ge=1, le=1000),
    principal: Dict[str, Any] = Depends(require_any_permission(MANAGE_BOOKINGS, VIEW_ORDERS)),
    db: Any = Depends(get_db),
):
    await assert_restaurant_access(db, principal, restaurant_id)
    query: Dict[str, Any] = {"restaurant_id": restaurant_id}
    if status:
        query["status"] = {"$in": status.split(",")} if "," in status else status
    if table_id:
        query["table_id"] = table_id
    if date:
        from datetime import datetime, time, timedelta, timezone

        restaurant = await _load_restaurant(db, restaurant_id)
        tz_off = merged_settings(restaurant)["tz_offset_minutes"]
        try:
            day = datetime.strptime(date[:10], "%Y-%m-%d")
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid date (expected YYYY-MM-DD)")
        tz = timezone(timedelta(minutes=tz_off))
        start = datetime.combine(day.date(), time.min, tzinfo=tz).astimezone(timezone.utc)
        end = start + timedelta(days=1)
        query["slot_start"] = {"$gte": start, "$lt": end}

    bookings = await db.bookings.find(query).sort("slot_start", 1).limit(limit).to_list(limit)
    return serialize_docs(bookings)


@router.post("/api/v2/restaurants/{restaurant_id}/bookings")
async def staff_create_booking(
    restaurant_id: str,
    payload: StaffBookingCreate,
    principal: Dict[str, Any] = Depends(require_permission(MANAGE_BOOKINGS)),
    db: Any = Depends(get_db),
):
    restaurant = await assert_restaurant_access(db, principal, restaurant_id)
    booking = await create_staff_booking(db, restaurant, payload, actor=principal)
    await log_action(
        db,
        restaurant_id,
        "booking.create_staff",
        actor=principal,
        target_type="booking",
        target_id=booking["id"],
        details={"table_id": booking.get("table_id"), "party_size": booking.get("party_size")},
    )
    return booking


@router.patch("/api/v2/bookings/{booking_id}/status")
async def update_booking_status(
    booking_id: str,
    payload: BookingStatusUpdate,
    principal: Dict[str, Any] = Depends(require_any_permission(MANAGE_BOOKINGS, VIEW_ORDERS, PROCESS_BILLS)),
    db: Any = Depends(get_db),
):
    booking = await db.bookings.find_one({"id": booking_id})
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")
    await assert_restaurant_access(db, principal, booking["restaurant_id"])

    allowed = {"seated", "completed", "cancelled", "no_show", "confirmed"}
    if payload.status not in allowed:
        raise HTTPException(status_code=400, detail=f"status must be one of {', '.join(sorted(allowed))}")

    restaurant = await _load_restaurant(db, booking["restaurant_id"])
    updated = await set_booking_status(db, restaurant, booking_id, payload.status, reason=payload.reason)
    await log_action(
        db,
        booking["restaurant_id"],
        "booking.status",
        actor=principal,
        target_type="booking",
        target_id=booking_id,
        details={"status": payload.status, "reason": payload.reason},
    )
    return updated


# ---- staff: booking policy ------------------------------------------------------
@router.get("/api/v2/restaurants/{restaurant_id}/booking-settings")
async def get_booking_settings(
    restaurant_id: str,
    principal: Dict[str, Any] = Depends(require_permission(MANAGE_BOOKINGS)),
    db: Any = Depends(get_db),
):
    restaurant = await assert_restaurant_access(db, principal, restaurant_id)
    return merged_settings(restaurant)


@router.put("/api/v2/restaurants/{restaurant_id}/booking-settings")
async def update_booking_settings(
    restaurant_id: str,
    payload: BookingSettings,
    principal: Dict[str, Any] = Depends(require_permission(MANAGE_BOOKINGS)),
    db: Any = Depends(get_db),
):
    restaurant = await assert_restaurant_access(db, principal, restaurant_id)
    updates = dump(payload, exclude_none=True)
    # Normalize convenience aliases onto canonical keys.
    alias_map = {
        "opening_time": "open_time",
        "closing_time": "close_time",
        "avg_booking_duration_mins": "slot_duration_minutes",
        "slot_step_mins": "step_minutes",
    }
    normalized: Dict[str, Any] = dict(restaurant.get("booking_settings") or {})
    for k, v in updates.items():
        canon = alias_map.get(k, k)
        normalized[canon] = v
    await db.restaurants.update_one({"id": restaurant_id}, {"$set": {"booking_settings": normalized}})
    restaurant["booking_settings"] = normalized
    await log_action(db, restaurant_id, "booking.settings_update", actor=principal, target_type="restaurant", target_id=restaurant_id, details=normalized)
    return merged_settings(restaurant)


# ---- staff: waitlist ------------------------------------------------------------
@router.get("/api/v2/restaurants/{restaurant_id}/waitlist")
async def list_waitlist(
    restaurant_id: str,
    status: str = Query(default="waiting"),
    principal: Dict[str, Any] = Depends(require_any_permission(MANAGE_BOOKINGS, VIEW_ORDERS)),
    db: Any = Depends(get_db),
):
    await assert_restaurant_access(db, principal, restaurant_id)
    query: Dict[str, Any] = {"restaurant_id": restaurant_id}
    if status and status != "all":
        query["status"] = {"$in": status.split(",")} if "," in status else status
    entries = await db.waitlist.find(query).sort("created_at", 1).to_list(500)
    docs = serialize_docs(entries)
    for index, doc in enumerate(docs):
        doc.pop("token", None)
        doc["position"] = index + 1
    return docs


@router.post("/api/v2/waitlist/{waitlist_id}/seat")
async def seat_waitlist(
    waitlist_id: str,
    table_id: Optional[str] = Query(default=None),
    staff: Dict[str, Any] = Depends(require_permission(MANAGE_BOOKINGS)),
    db: Any = Depends(get_db),
):
    entry = await db.waitlist.find_one({"id": waitlist_id})
    if not entry:
        raise HTTPException(status_code=404, detail="Waitlist entry not found")
    if entry.get("status") not in ("waiting", "notified"):
        raise HTTPException(status_code=409, detail=f"Waitlist entry is {entry.get('status')}")

    restaurant = await assert_restaurant_access(db, staff, entry["restaurant_id"])
    now = utcnow()

    payload = StaffBookingCreate(
        restaurant_id=entry["restaurant_id"],
        slot_start=(entry.get("desired_time") or now.isoformat()),
        party_size=as_int(entry.get("party_size"), 2),
        guest_name=entry.get("guest_name") or "Walk-in",
        guest_email=entry.get("guest_email"),
        guest_phone=entry.get("guest_phone"),
        table_id=table_id,
        special_requests=entry.get("notes"),
    )
    booking = await create_staff_booking(db, restaurant, payload, actor=staff)

    await db.waitlist.update_one(
        {"id": waitlist_id},
        {"$set": {"status": "seated", "seated_at": now, "booking_id": booking["id"], "updated_at": now}},
    )
    await emit(entry["restaurant_id"], "waitlist.seated", {"waitlist_id": waitlist_id, "booking_id": booking["id"]}, channel="waitlist", require_staff=True)
    return {"waitlist_id": waitlist_id, "booking": booking}
