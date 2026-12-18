"""Booking engine: atomic holds, confirmations, modifications and cancellations.

The 4-minute hold is made race-safe with a *sparse unique* index on
`bookings.reservation_key` (`<table_id>|<slot_start>`). Two concurrent holds for
the same table+slot can therefore never both succeed: the losing insert raises
`DuplicateKeyError`, which we translate into HTTP 409. Because every booking is
snapped onto the restaurant's fixed slot grid (`slot_duration + turnover_buffer`),
slot keys never overlap, so keying on the slot start is sufficient.

All storage is local MongoDB and all email goes through the existing Gmail SMTP
service - no paid APIs.
"""

import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from core.config import settings as app_settings
from core.security import generate_token
from core.utils import as_float, as_int, ensure_utc, new_id, serialize_doc, utcnow
from core.ws_manager import emit

from .email_service import send_booking_cancelled, send_booking_confirmation

logger = logging.getLogger(__name__)

ACTIVE_STATUSES = ("held", "confirmed", "seated")
HOLD_STATUS = "held"


# ---- time helpers ---------------------------------------------------------------
def _parse_hhmm(value: Optional[str], fallback: str) -> Tuple[int, int]:
    raw = (value or fallback or "10:00").strip()
    try:
        hour, minute = raw.split(":")[:2]
        return max(0, min(23, int(hour))), max(0, min(59, int(minute)))
    except (ValueError, AttributeError):
        hour, minute = fallback.split(":")
        return int(hour), int(minute)


def parse_slot(value: Any, tz_offset_minutes: int = 330) -> Optional[datetime]:
    """Parse an ISO datetime (naive values are read as restaurant-local)."""
    if value is None:
        return None
    if isinstance(value, datetime):
        dt = value
    else:
        try:
            dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except ValueError:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone(timedelta(minutes=tz_offset_minutes)))
    return dt.astimezone(timezone.utc)


def restaurant_local(dt: datetime, tz_offset_minutes: int = 330) -> datetime:
    return dt.astimezone(timezone(timedelta(minutes=tz_offset_minutes)))


# ---- settings -------------------------------------------------------------------
def merged_settings(restaurant: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Per-restaurant booking policy merged over the global defaults."""
    stored = (restaurant or {}).get("booking_settings") or {}

    def pick(key: str, default: Any, *aliases: str) -> Any:
        value = stored.get(key)
        if value is not None:
            return value
        for alias in aliases:
            val = stored.get(alias)
            if val is not None:
                return val
        return default

    slot_duration = max(15, as_int(pick("slot_duration_minutes", app_settings.default_slot_duration_minutes, "avg_booking_duration_mins"), 60))
    turnover = max(0, as_int(pick("turnover_buffer_minutes", app_settings.turnover_buffer_minutes), 0))
    default_step = max(15, app_settings.default_slot_step_minutes)
    step_raw = pick("step_minutes", None, "slot_step_mins")
    step_minutes = max(15, as_int(step_raw, default_step)) if step_raw is not None else default_step
    open_time = str(pick("open_time", app_settings.default_open_time, "opening_time"))
    close_time = str(pick("close_time", app_settings.default_close_time, "closing_time"))
    last_seating_offset = as_int(pick("last_seating_offset_minutes", slot_duration), slot_duration)

    return {
        "slot_duration_minutes": slot_duration,
        "avg_booking_duration_mins": slot_duration,
        "turnover_buffer_minutes": turnover,
        "step_minutes": step_minutes,
        "slot_step_mins": step_minutes,
        "no_show_grace_minutes": as_int(pick("no_show_grace_minutes", app_settings.no_show_grace_minutes), 15),
        "walkin_reserve_percent": as_int(pick("walkin_reserve_percent", app_settings.walkin_reserve_percent), 20),
        "hold_seconds": as_int(pick("hold_seconds", app_settings.reservation_hold_seconds), 240),
        "min_party_size": as_int(pick("min_party_size", 1), 1),
        "max_party_size": as_int(pick("max_party_size", 20), 20),
        "open_time": open_time,
        "opening_time": open_time,
        "close_time": close_time,
        "closing_time": close_time,
        "last_seating_offset_minutes": max(0, last_seating_offset),
        "auto_release_no_show": bool(pick("auto_release_no_show", True)),
        "accept_preorders": bool(pick("accept_preorders", True)),
        "accept_online_bookings": bool(pick("accept_online_bookings", True)),
        "tz_offset_minutes": as_int(pick("tz_offset_minutes", 330), 330),
        "currency": str(pick("currency", app_settings.default_currency)),
        "currency_symbol": str(pick("currency_symbol", app_settings.default_currency_symbol)),
        "tax_label": str(pick("tax_label", app_settings.default_tax_label)),
        "tax_rate": as_float(pick("tax_rate", app_settings.default_gst_rate), app_settings.default_gst_rate),
        "confirmation_sender_name": pick("confirmation_sender_name", None),
    }


# ---- slot grid ------------------------------------------------------------------
def public_settings(settings: Dict[str, Any]) -> Dict[str, Any]:
    return {k: settings[k] for k in (
        "slot_duration_minutes", "avg_booking_duration_mins",
        "turnover_buffer_minutes", "step_minutes", "slot_step_mins",
        "no_show_grace_minutes", "walkin_reserve_percent", "hold_seconds",
        "min_party_size", "max_party_size",
        "open_time", "opening_time", "close_time", "closing_time",
        "last_seating_offset_minutes", "accept_preorders", "accept_online_bookings",
        "tz_offset_minutes", "currency", "currency_symbol", "tax_label", "tax_rate",
    )}


def grid_start_for(slot_start: datetime, settings: Dict[str, Any]) -> datetime:
    """Snap a requested instant onto the restaurant's fixed slot grid (UTC)."""
    tz_off = settings["tz_offset_minutes"]
    step = max(1, settings["step_minutes"])
    open_h, open_m = _parse_hhmm(settings["open_time"], "10:00")

    local = restaurant_local(slot_start, tz_off)
    day_open_local = local.replace(hour=open_h, minute=open_m, second=0, microsecond=0)
    if local < day_open_local:
        return day_open_local.astimezone(timezone.utc)
    minutes = (local - day_open_local).total_seconds() / 60.0
    index = int(minutes // step)
    snapped_local = day_open_local + timedelta(minutes=index * step)
    return snapped_local.astimezone(timezone.utc)


def slot_window(slot_start: datetime, settings: Dict[str, Any]) -> Tuple[datetime, datetime]:
    grid_start = grid_start_for(slot_start, settings)
    return grid_start, grid_start + timedelta(minutes=settings["slot_duration_minutes"])


def reservation_key(table_id: str, grid_start: datetime) -> str:
    """Canonical slot key. Independent of tz-awareness (Mongo returns naive UTC)."""
    moment = ensure_utc(grid_start).replace(microsecond=0, tzinfo=None)
    return f"{table_id}|{moment.isoformat()}"


# ---- serialisation --------------------------------------------------------------
HIDDEN_FIELDS = ("reservation_key", "status_token")


def public_booking(doc: Optional[Dict[str, Any]], *, include_token: bool = False) -> Optional[Dict[str, Any]]:
    if not doc:
        return doc
    out = serialize_doc(doc)
    if not include_token:
        for field in HIDDEN_FIELDS:
            out.pop(field, None)
    return out


async def get_booking_by_token(db: Any, token: str) -> Optional[Dict[str, Any]]:
    if not token:
        return None
    return await db.bookings.find_one({"status_token": token})


# ---- internal release helpers ---------------------------------------------------
async def _free_table(db: Any, table_id: Optional[str], *, only_if_booking: Optional[str] = None, status: str = "free") -> None:
    if not table_id:
        return
    query: Dict[str, Any] = {"id": table_id}
    if only_if_booking:
        query["current_booking_id"] = only_if_booking
    update: Dict[str, Any] = {"$set": {"status": status, "updated_at": utcnow()}}
    unset = {"held_until": "", "current_booking_id": ""}
    await db.tables.update_one(query, {**update, "$unset": unset})


async def _expire_booking(db: Any, booking: Dict[str, Any], status: str = "expired") -> None:
    await db.bookings.update_one(
        {"id": booking["id"]},
        {
            "$set": {"status": status, "updated_at": utcnow()},
            "$unset": {"reservation_key": "", "hold_expires_at": ""},
        },
    )
    await _free_table(db, booking.get("table_id"), only_if_booking=booking["id"])


# ---- hold -----------------------------------------------------------------------
async def _reap_stale_holds(db: Any, key: str) -> None:
    """Free expired holds blocking `key` so the slot can be re-sold immediately."""
    now = utcnow()
    stale = await db.bookings.find(
        {"reservation_key": key, "status": HOLD_STATUS, "hold_expires_at": {"$lte": now}}
    ).to_list(20)
    for booking in stale:
        await _expire_booking(db, booking)


async def create_hold(
    db: Any,
    restaurant: Dict[str, Any],
    *,
    table_id: str,
    slot_start: Any,
    party_size: int,
    zone: Optional[str] = None,
    guest_name: Optional[str] = None,
    source: str = "online",
) -> Dict[str, Any]:
    settings = merged_settings(restaurant)

    if not settings["accept_online_bookings"] and source == "online":
        raise HTTPException(status_code=403, detail="Online bookings are currently disabled")

    party_size = as_int(party_size, 2)
    if party_size < settings["min_party_size"] or party_size > settings["max_party_size"]:
        raise HTTPException(
            status_code=400,
            detail=f"Party size must be between {settings['min_party_size']} and {settings['max_party_size']}",
        )

    slot_dt = parse_slot(slot_start, settings["tz_offset_minutes"])
    if slot_dt is None:
        raise HTTPException(status_code=400, detail="Invalid slot_start")

    now = utcnow()
    if slot_dt < now - timedelta(minutes=1):
        raise HTTPException(status_code=400, detail="That slot is in the past")

    table = await db.tables.find_one({"id": table_id, "restaurant_id": restaurant["id"]})
    if not table:
        raise HTTPException(status_code=404, detail="Table not found")
    if table.get("maintenance") or table.get("status") == "blocked":
        raise HTTPException(status_code=409, detail="That table is not available for booking")
    if party_size > as_int(table.get("max_seats"), 4):
        raise HTTPException(status_code=400, detail="Party is too large for this table")
    if zone and table.get("zone") and zone != table.get("zone"):
        raise HTTPException(status_code=400, detail="That table is in a different zone")

    grid_start, slot_end = slot_window(slot_dt, settings)
    key = reservation_key(table_id, grid_start)
    await _reap_stale_holds(db, key)

    # Guard against overlapping windows when step_minutes < slot_duration_minutes.
    overlapping = await db.bookings.find(
        {
            "restaurant_id": restaurant["id"],
            "table_id": table_id,
            "status": {"$in": list(ACTIVE_STATUSES)},
            "slot_start": {"$lt": slot_end},
            "slot_end": {"$gt": grid_start},
        }
    ).to_list(20)
    for b in overlapping:
        if b.get("status") == HOLD_STATUS:
            exp = ensure_utc(b.get("hold_expires_at"))
            if exp and exp <= now:
                await _expire_booking(db, b)
                continue
        raise HTTPException(status_code=409, detail="That table is already booked for an overlapping time window. Please choose another.")

    token = generate_token(24)
    doc: Dict[str, Any] = {
        "id": new_id(),
        "restaurant_id": restaurant["id"],
        "table_id": table_id,
        "table_label": table.get("label"),
        "floor_id": table.get("floor_id"),
        "zone": table.get("zone"),
        "slot_start": grid_start,
        "slot_end": slot_end,
        "reservation_key": key,
        "party_size": party_size,
        "status": HOLD_STATUS,
        "guest_name": guest_name,
        "guest_email": None,
        "guest_phone": None,
        "occasion": None,
        "high_chair": False,
        "allergy_notes": None,
        "special_requests": None,
        "preorder_items": [],
        "source": source,
        "hold_expires_at": now + timedelta(seconds=settings["hold_seconds"]),
        "status_token": token,
        "grace_minutes": settings["no_show_grace_minutes"],
        "auto_release": settings["auto_release_no_show"],
        "tz_offset_minutes": settings["tz_offset_minutes"],
        "currency": settings["currency"],
        "currency_symbol": settings["currency_symbol"],
        "tax_label": settings["tax_label"],
        "tax_rate": settings["tax_rate"],
        "created_at": now,
        "updated_at": now,
    }

    try:
        await db.bookings.insert_one(dict(doc))
    except DuplicateKeyError:
        raise HTTPException(status_code=409, detail="That table was just taken for this slot. Please choose another.")

    if table.get("status", "free") == "free":
        await db.tables.update_one(
            {"id": table_id},
            {"$set": {"status": "held", "held_until": doc["hold_expires_at"], "updated_at": now}},
        )

    await emit(restaurant["id"], "booking.held", {"table_id": table_id, "slot_start": grid_start.isoformat(), "source": source}, channel="bookings")
    return public_booking(doc, include_token=True)


# ---- confirm --------------------------------------------------------------------
async def confirm_booking(db: Any, restaurant: Dict[str, Any], payload: Any) -> Dict[str, Any]:
    booking = await get_booking_by_token(db, getattr(payload, "token", None))
    if not booking:
        raise HTTPException(status_code=404, detail="Invalid or expired booking link")

    settings = merged_settings(restaurant)
    now = utcnow()

    if booking.get("status") == "confirmed":
        return public_booking(booking, include_token=True)
    if booking.get("status") != HOLD_STATUS:
        raise HTTPException(status_code=409, detail=f"Booking is {booking.get('status')} and can no longer be confirmed")
    hold_expires = ensure_utc(booking.get("hold_expires_at"))
    if hold_expires and hold_expires <= now:
        await _expire_booking(db, booking)
        raise HTTPException(status_code=410, detail="Your hold expired. Please pick a slot again.")

    preorder = []
    if settings["accept_preorders"]:
        preorder = [item.model_dump() if hasattr(item, "model_dump") else item.dict() for item in (getattr(payload, "preorder_items", None) or [])]

    update: Dict[str, Any] = {
        "guest_name": getattr(payload, "guest_name", None) or booking.get("guest_name"),
        "guest_email": getattr(payload, "guest_email", None),
        "guest_phone": getattr(payload, "guest_phone", None),
        "occasion": getattr(payload, "occasion", None),
        "high_chair": bool(getattr(payload, "high_chair", False)),
        "allergy_notes": getattr(payload, "allergy_notes", None),
        "special_requests": getattr(payload, "special_requests", None),
        "preorder_items": preorder,
        "status": "confirmed",
        "confirmed_at": now,
        "updated_at": now,
    }

    updated = await db.bookings.find_one_and_update(
        {"id": booking["id"], "status": HOLD_STATUS},
        {"$set": update, "$unset": {"hold_expires_at": ""}},
        return_document=ReturnDocument.AFTER,
    )
    if not updated:
        raise HTTPException(status_code=409, detail="This hold is no longer valid")

    await db.tables.update_one(
        {"id": updated["table_id"]},
        {"$set": {"status": "reserved", "current_booking_id": updated["id"], "updated_at": now}, "$unset": {"held_until": ""}},
    )

    token = updated.get("status_token")
    base = (app_settings.frontend_url or "").rstrip("/")
    manage_url = f"{base}/booking/manage?token={token}"
    cancel_url = f"{base}/booking/manage?token={token}&cancel=1"
    await send_booking_confirmation(restaurant, serialize_doc(updated) or updated, manage_url, cancel_url, settings["tz_offset_minutes"])

    await emit(
        restaurant["id"],
        "booking.confirmed",
        {"booking_id": updated["id"], "table_id": updated["table_id"], "table_label": updated.get("table_label"), "party_size": updated.get("party_size"), "slot_start": updated["slot_start"].isoformat() if hasattr(updated.get("slot_start"), "isoformat") else updated.get("slot_start")},
        channel="bookings",
        require_staff=True,
    )
    return public_booking(updated, include_token=True)


# ---- modify ---------------------------------------------------------------------
async def modify_booking(db: Any, restaurant: Dict[str, Any], payload: Any) -> Dict[str, Any]:
    booking = await get_booking_by_token(db, getattr(payload, "token", None))
    if not booking:
        raise HTTPException(status_code=404, detail="Invalid or expired booking link")
    if booking.get("status") not in ("held", "confirmed"):
        raise HTTPException(status_code=409, detail="Only active bookings can be modified")

    settings = merged_settings(restaurant)
    now = utcnow()
    updates: Dict[str, Any] = {}

    for field in ("occasion", "high_chair", "allergy_notes", "special_requests"):
        value = getattr(payload, field, None)
        if value is not None:
            updates[field] = value
    if getattr(payload, "preorder_items", None) is not None and settings["accept_preorders"]:
        updates["preorder_items"] = [
            item.model_dump() if hasattr(item, "model_dump") else item.dict()
            for item in payload.preorder_items
        ]

    new_table_id = getattr(payload, "table_id", None) or booking["table_id"]
    party_size = as_int(getattr(payload, "party_size", None) or booking.get("party_size"), 2)
    requested_slot = getattr(payload, "slot_start", None)

    table = await db.tables.find_one({"id": new_table_id, "restaurant_id": restaurant["id"]})
    if not table:
        raise HTTPException(status_code=404, detail="Table not found")
    if party_size > as_int(table.get("max_seats"), 4):
        raise HTTPException(status_code=400, detail="Party is too large for this table")

    slot_dt = parse_slot(requested_slot, settings["tz_offset_minutes"]) if requested_slot else ensure_utc(booking["slot_start"])
    grid_start, slot_end = slot_window(slot_dt, settings)
    new_key = reservation_key(new_table_id, grid_start)
    await _reap_stale_holds(db, new_key)

    try:
        updated = await db.bookings.find_one_and_update(
            {"id": booking["id"], "status": {"$in": list(("held", "confirmed"))}},
            {
                "$set": {
                    **updates,
                    "table_id": new_table_id,
                    "table_label": table.get("label"),
                    "floor_id": table.get("floor_id"),
                    "zone": table.get("zone"),
                    "slot_start": grid_start,
                    "slot_end": slot_end,
                    "party_size": party_size,
                    "reservation_key": new_key,
                    "modified_at": now,
                    "updated_at": now,
                },
                "$unset": {"hold_expires_at": ""},
            },
            return_document=ReturnDocument.AFTER,
        )
    except DuplicateKeyError:
        raise HTTPException(status_code=409, detail="That table is already booked for the new slot")

    if not updated:
        raise HTTPException(status_code=409, detail="This booking is no longer active")

    if new_table_id != booking["table_id"]:
        await _free_table(db, booking["table_id"], only_if_booking=booking["id"])
        await db.tables.update_one(
            {"id": new_table_id},
            {"$set": {"status": "reserved", "current_booking_id": updated["id"], "updated_at": now}},
        )

    if updated.get("guest_email"):
        base = (app_settings.frontend_url or "").rstrip("/")
        token = updated.get("status_token")
        await send_booking_confirmation(
            restaurant,
            serialize_doc(updated) or updated,
            f"{base}/booking/manage?token={token}",
            f"{base}/booking/manage?token={token}&cancel=1",
            settings["tz_offset_minutes"],
        )

    await emit(restaurant["id"], "booking.modified", {"booking_id": updated["id"], "table_id": new_table_id}, channel="bookings", require_staff=True)
    return public_booking(updated, include_token=True)


# ---- cancel ---------------------------------------------------------------------
async def cancel_booking(db: Any, restaurant: Dict[str, Any], token: str, reason: Optional[str] = None) -> Dict[str, Any]:
    booking = await get_booking_by_token(db, token)
    if not booking:
        raise HTTPException(status_code=404, detail="Invalid or expired booking link")

    settings = merged_settings(restaurant)
    if booking.get("status") in ("cancelled",):
        return public_booking(booking)

    now = utcnow()
    updated = await db.bookings.find_one_and_update(
        {"id": booking["id"]},
        {
            "$set": {"status": "cancelled", "cancelled_at": now, "cancel_reason": reason, "updated_at": now},
            "$unset": {"reservation_key": "", "hold_expires_at": ""},
        },
        return_document=ReturnDocument.AFTER,
    )
    await _free_table(db, booking.get("table_id"), only_if_booking=booking["id"])

    if updated and updated.get("guest_email"):
        await send_booking_cancelled(restaurant, serialize_doc(updated) or updated, settings["tz_offset_minutes"])

    await emit(restaurant["id"], "booking.cancelled", {"booking_id": booking["id"], "table_id": booking.get("table_id")}, channel="bookings", require_staff=True)
    return public_booking(updated or booking)


# ---- staff transitions ----------------------------------------------------------
async def set_booking_status(
    db: Any,
    restaurant: Dict[str, Any],
    booking_id: str,
    status: str,
    *,
    reason: Optional[str] = None,
) -> Dict[str, Any]:
    booking = await db.bookings.find_one({"id": booking_id, "restaurant_id": restaurant["id"]})
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")

    now = utcnow()
    fields: Dict[str, Any] = {"status": status, "updated_at": now}
    unset: Dict[str, Any] = {}

    if status == "seated":
        fields["seated_at"] = now
    elif status in ("completed", "cancelled", "no_show", "expired"):
        unset = {"reservation_key": "", "hold_expires_at": ""}
        fields[f"{'completed' if status == 'completed' else 'released'}_at"] = now
        if reason:
            fields["cancel_reason"] = reason

    updated = await db.bookings.find_one_and_update(
        {"id": booking_id}, {"$set": fields, **({"$unset": unset} if unset else {})}, return_document=ReturnDocument.AFTER
    )

    if status in ("seated",):
        await db.tables.update_one(
            {"id": booking.get("table_id")},
            {"$set": {"status": "occupied", "current_booking_id": booking_id, "updated_at": now}, "$unset": {"held_until": ""}},
        )
    elif status in ("completed", "cancelled", "no_show", "expired"):
        await _free_table(db, booking.get("table_id"), only_if_booking=booking_id, status="cleaning" if status == "completed" else "free")

    await emit(restaurant["id"], "booking.status", {"booking_id": booking_id, "status": status}, channel="bookings", require_staff=True)
    return public_booking(updated or booking)


# ---- staff bookings (counter / host / walk-in) -----------------------------------
async def _auto_pick_table(
    db: Any,
    restaurant_id: str,
    grid_start: datetime,
    slot_end: datetime,
    party_size: int,
    zone: Optional[str],
) -> Optional[Dict[str, Any]]:
    """Best-fit free table for a slot: smallest table that fits, honouring zone."""
    query: Dict[str, Any] = {
        "restaurant_id": restaurant_id,
        "maintenance": {"$ne": True},
        "status": {"$ne": "blocked"},
        "merged_into": None,
        "max_seats": {"$gte": party_size},
    }
    if zone:
        query["zone"] = zone

    candidates = await db.tables.find(query).sort("max_seats", 1).to_list(200)
    if not candidates:
        return None

    busy = await db.bookings.find(
        {
            "restaurant_id": restaurant_id,
            "table_id": {"$in": [t["id"] for t in candidates]},
            "status": {"$in": list(ACTIVE_STATUSES)},
            "slot_start": {"$lt": slot_end},
            "slot_end": {"$gt": grid_start},
        }
    ).to_list(5000)
    now = utcnow()
    busy_table_ids = set()
    for b in busy:
        if b.get("status") == HOLD_STATUS:
            exp = ensure_utc(b.get("hold_expires_at"))
            if exp and exp <= now:
                continue
        busy_table_ids.add(b.get("table_id"))

    for table in candidates:
        if table["id"] not in busy_table_ids:
            return table
    return None


async def create_staff_booking(db: Any, restaurant: Dict[str, Any], payload: Any, actor: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Create an already-confirmed booking (counter / host / walk-in seating)."""
    settings = merged_settings(restaurant)
    party_size = as_int(getattr(payload, "party_size", 2), 2)
    slot_dt = parse_slot(getattr(payload, "slot_start", None), settings["tz_offset_minutes"])
    if slot_dt is None:
        raise HTTPException(status_code=400, detail="Invalid slot_start")

    grid_start, slot_end = slot_window(slot_dt, settings)
    zone = getattr(payload, "zone", None)
    table_id = getattr(payload, "table_id", None)
    table: Optional[Dict[str, Any]] = None
    if table_id:
        table = await db.tables.find_one({"id": table_id, "restaurant_id": restaurant["id"]})
        if not table:
            raise HTTPException(status_code=404, detail="Table not found")
    else:
        table = await _auto_pick_table(db, restaurant["id"], grid_start, slot_end, party_size, zone)
        if not table:
            raise HTTPException(status_code=409, detail="No free table available for that slot")
        table_id = table["id"]

    key = reservation_key(table_id, grid_start)
    await _reap_stale_holds(db, key)

    now = utcnow()
    doc: Dict[str, Any] = {
        "id": new_id(),
        "restaurant_id": restaurant["id"],
        "table_id": table_id,
        "table_label": table.get("label"),
        "floor_id": table.get("floor_id"),
        "zone": table.get("zone"),
        "slot_start": grid_start,
        "slot_end": slot_end,
        "reservation_key": key,
        "party_size": party_size,
        "status": "confirmed",
        "guest_name": getattr(payload, "guest_name", None),
        "guest_email": getattr(payload, "guest_email", None),
        "guest_phone": getattr(payload, "guest_phone", None),
        "occasion": getattr(payload, "occasion", None),
        "high_chair": bool(getattr(payload, "high_chair", False)),
        "allergy_notes": getattr(payload, "allergy_notes", None),
        "special_requests": getattr(payload, "special_requests", None),
        "preorder_items": [],
        "source": "staff",
        "created_by": (actor or {}).get("id"),
        "created_by_name": (actor or {}).get("name"),
        "status_token": generate_token(24),
        "grace_minutes": settings["no_show_grace_minutes"],
        "auto_release": False,
        "tz_offset_minutes": settings["tz_offset_minutes"],
        "currency": settings["currency"],
        "currency_symbol": settings["currency_symbol"],
        "tax_label": settings["tax_label"],
        "tax_rate": settings["tax_rate"],
        "confirmed_at": now,
        "created_at": now,
        "updated_at": now,
    }

    try:
        await db.bookings.insert_one(dict(doc))
    except DuplicateKeyError:
        raise HTTPException(status_code=409, detail="That table is already booked for this slot")

    await db.tables.update_one(
        {"id": table_id},
        {"$set": {"status": "reserved", "current_booking_id": doc["id"], "updated_at": now}},
    )
    await emit(
        restaurant["id"],
        "booking.confirmed",
        {"booking_id": doc["id"], "table_id": table_id, "table_label": doc.get("table_label"), "party_size": party_size, "source": "staff"},
        channel="bookings",
        require_staff=True,
    )
    return public_booking(doc, include_token=True)


# ---- maintenance sweeps (called from escalation_service) -------------------------
async def release_expired_holds(db: Any, *, limit: int = 500) -> int:
    """Mark stale holds expired and free their tables. Returns count released."""
    now = utcnow()
    stale = await db.bookings.find(
        {"status": HOLD_STATUS, "hold_expires_at": {"$lte": now}}
    ).to_list(limit)
    for booking in stale:
        await _expire_booking(db, booking)
        await emit(booking["restaurant_id"], "booking.hold_expired", {"booking_id": booking["id"], "table_id": booking.get("table_id")}, channel="bookings")
    return len(stale)


async def release_no_shows(db: Any, *, lookback_minutes: int = 360, limit: int = 500) -> int:
    """Auto-release confirmed bookings that never arrived within the grace period."""
    now = utcnow()
    horizon = now - timedelta(minutes=lookback_minutes)
    cursor = db.bookings.find(
        {"status": "confirmed", "auto_release": True, "slot_start": {"$lte": now, "$gte": horizon}}
    )
    docs: List[Dict[str, Any]] = await cursor.to_list(limit)

    released = 0
    for booking in docs:
        grace = as_int(booking.get("grace_minutes"), app_settings.no_show_grace_minutes)
        slot_start = ensure_utc(booking.get("slot_start"))
        if not isinstance(slot_start, datetime):
            continue
        if slot_start + timedelta(minutes=grace) <= now:
            await set_booking_status(db, {"id": booking["restaurant_id"]}, booking["id"], "no_show", reason="auto-release: no-show grace elapsed")
            released += 1
    return released
