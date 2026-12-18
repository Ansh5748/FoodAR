"""Additional hospitality features for DishLook v2 (Phase 4).

Covers the operational + guest-experience extras: table cleaning timer, waitlist
pager, no-show late flagging, guest CRM / loyalty, thank-you emails (Gmail SMTP),
shift handover notes, low-stock alerts and arrival confirmation.
"""

import logging
from datetime import timedelta
from typing import Any, Dict, List, Optional

from fastapi import HTTPException

from core.utils import as_float, as_int, ensure_utc, new_id, round_money, serialize_doc, serialize_docs, utcnow
from core.ws_manager import emit

from .booking_service import merged_settings
from .email_service import _shell, send_email

logger = logging.getLogger(__name__)


# ---- table cleaning timer -------------------------------------------------------
async def mark_table_clean(db: Any, table_id: str) -> Dict[str, Any]:
    """Staff taps 'Mark Clean' after a table is wiped -> it becomes seatable."""
    table = await db.tables.find_one({"id": table_id})
    if not table:
        raise HTTPException(status_code=404, detail="Table not found")
    now = utcnow()
    await db.tables.update_one(
        {"id": table_id},
        {"$set": {"status": "free", "cleaned_at": now, "updated_at": now}},
    )
    await emit(table["restaurant_id"], "table.status", {"table_id": table_id, "status": "free"}, channel="floor")
    return {"table_id": table_id, "label": table.get("label"), "status": "free", "cleaned_at": now.isoformat()}


async def tables_awaiting_clean(db: Any, restaurant_id: str) -> List[Dict[str, Any]]:
    docs = await db.tables.find({"restaurant_id": restaurant_id, "status": "cleaning"}).sort("updated_at", 1).to_list(500)
    return serialize_docs(docs)


# ---- waitlist pager -------------------------------------------------------------
async def notify_waitlist(db: Any, entry: Dict[str, Any]) -> Dict[str, Any]:
    if entry.get("status") not in ("waiting", "notified"):
        raise HTTPException(status_code=409, detail=f"Waitlist entry is {entry.get('status')}")
    now = utcnow()
    await db.waitlist.update_one(
        {"id": entry["id"]},
        {"$set": {"status": "notified", "notified_at": now, "updated_at": now}},
    )
    await emit(
        entry["restaurant_id"],
        "waitlist.ready",
        {"waitlist_id": entry["id"], "guest_name": entry.get("guest_name"), "party_size": entry.get("party_size")},
        channel="waitlist",
    )
    return {"waitlist_id": entry["id"], "status": "notified", "token": entry.get("token")}


# ---- no-show late flagging ------------------------------------------------------
async def flag_late_bookings(db: Any, restaurant: Dict[str, Any], *, grace_minutes: Optional[int] = None) -> Dict[str, Any]:
    """Amber-flag confirmed bookings past their slot + grace that haven't arrived."""
    settings = merged_settings(restaurant)
    grace = as_int(grace_minutes if grace_minutes is not None else settings["no_show_grace_minutes"], 15)
    now = utcnow()
    lookback = now - timedelta(hours=6)
    cursor = db.bookings.find(
        {
            "restaurant_id": restaurant["id"],
            "status": "confirmed",
            "slot_start": {"$lte": now, "$gte": lookback},
            "late": {"$ne": True},
        }
    )
    flagged: List[str] = []
    for booking in await cursor.to_list(500):
        slot_start = ensure_utc(booking.get("slot_start"))
        if slot_start and slot_start + timedelta(minutes=grace) <= now:
            await db.bookings.update_one(
                {"id": booking["id"]},
                {"$set": {"late": True, "late_flagged_at": now, "updated_at": now}},
            )
            flagged.append(booking["id"])
    if flagged:
        await emit(restaurant["id"], "booking.late", {"booking_ids": flagged}, channel="bookings", require_staff=True)
    return {"restaurant_id": restaurant["id"], "grace_minutes": grace, "flagged": flagged}


async def confirm_arrival(db: Any, restaurant: Dict[str, Any], booking: Dict[str, Any]) -> Dict[str, Any]:
    """Guest taps Confirm Arrived (or host seats them) -> seated + table occupied."""
    if booking.get("status") not in ("confirmed", "held"):
        raise HTTPException(status_code=409, detail=f"Booking is {booking.get('status')} and cannot be seated")
    now = utcnow()
    await db.bookings.update_one(
        {"id": booking["id"]},
        {"$set": {"status": "seated", "arrived_at": now, "seated_at": now, "late": False, "updated_at": now}},
    )
    if booking.get("table_id"):
        await db.tables.update_one(
            {"id": booking["table_id"]},
            {"$set": {"status": "occupied", "current_booking_id": booking["id"], "updated_at": now}},
        )
    await emit(
        restaurant["id"],
        "booking.seated",
        {"booking_id": booking["id"], "table_id": booking.get("table_id"), "table_label": booking.get("table_label")},
        channel="bookings",
    )
    return {"booking_id": booking["id"], "status": "seated", "table_id": booking.get("table_id")}


# ---- guest CRM / loyalty --------------------------------------------------------
def _guest_key(restaurant_id: str, email: Optional[str], phone: Optional[str]) -> Optional[Dict[str, str]]:
    if email:
        return {"restaurant_id": restaurant_id, "email": email.lower()}
    if phone:
        return {"restaurant_id": restaurant_id, "phone": phone}
    return None


async def record_guest_visit(
    db: Any,
    restaurant_id: str,
    *,
    name: Optional[str] = None,
    email: Optional[str] = None,
    phone: Optional[str] = None,
    spend: float = 0.0,
    covers: int = 0,
    zone: Optional[str] = None,
    table_label: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Upsert a repeat-guest loyalty record. Never raises (best-effort)."""
    try:
        key = _guest_key(restaurant_id, email, phone)
        if not key:
            return None
        now = utcnow()
        existing = await db.guests.find_one(key)
        if existing:
            visits = as_int(existing.get("visit_count"), 0) + 1
            lifetime = round_money(as_float(existing.get("lifetime_spend"), 0.0) + as_float(spend, 0.0))
            zones = dict(existing.get("zone_counts") or {})
            if zone:
                zones[zone] = as_int(zones.get(zone), 0) + 1
            favourite = max(zones.items(), key=lambda kv: kv[1])[0] if zones else zone
            updates = {
                "visit_count": visits,
                "lifetime_spend": lifetime,
                "covers_total": as_int(existing.get("covers_total"), 0) + as_int(covers, 0),
                "zone_counts": zones,
                "favourite_zone": favourite,
                "last_visit_at": now,
                "last_table_label": table_label,
                "updated_at": now,
            }
            if visits >= 5 and not existing.get("is_vip"):
                updates["is_vip"] = True
                updates["vip_since"] = now
            if name and not existing.get("name"):
                updates["name"] = name
            await db.guests.update_one(key, {"$set": updates})
            updated = await db.guests.find_one(key)
            return serialize_doc(updated)
        doc = {
            "id": new_id(),
            "restaurant_id": restaurant_id,
            "name": name,
            "email": email.lower() if email else None,
            "phone": phone,
            "visit_count": 1,
            "lifetime_spend": round_money(spend),
            "covers_total": as_int(covers, 0),
            "zone_counts": {zone: 1} if zone else {},
            "favourite_zone": zone,
            "last_visit_at": now,
            "last_table_label": table_label,
            "is_vip": False,
            "created_at": now,
            "updated_at": now,
        }
        await db.guests.insert_one(dict(doc))
        return serialize_doc(doc)
    except Exception as exc:  # pragma: no cover - loyalty must never break billing
        logger.warning("record_guest_visit failed: %s", exc)
        return None


async def list_guests(db: Any, restaurant_id: str, *, limit: int = 200) -> List[Dict[str, Any]]:
    docs = await db.guests.find({"restaurant_id": restaurant_id}).sort("lifetime_spend", -1).limit(max(1, min(limit, 500))).to_list(limit)
    return serialize_docs(docs)


async def get_guest(db: Any, guest_id: str) -> Dict[str, Any]:
    guest = await db.guests.find_one({"id": guest_id})
    if not guest:
        raise HTTPException(status_code=404, detail="Guest not found")
    return serialize_doc(guest)


async def send_thank_you(db: Any, restaurant: Dict[str, Any], guest: Dict[str, Any]) -> Dict[str, Any]:
    if not guest.get("email"):
        raise HTTPException(status_code=400, detail="Guest has no email on file")
    name = guest.get("name") or "there"
    body = f"""
      <p>Hi {name},</p>
      <p>Thank you for visiting <strong>{restaurant.get('name', 'us')}</strong> — we hope you enjoyed your visit.</p>
      <p>You've dined with us <strong>{guest.get('visit_count', 1)}</strong> time(s). We look forward to welcoming you again soon.</p>
    """
    sent = await send_email(
        guest["email"],
        f"Thank you for dining at {restaurant.get('name', 'DishLook')}",
        _shell("Thank you for visiting", body),
    )
    if sent:
        await db.guests.update_one({"id": guest["id"]}, {"$set": {"thanked_at": utcnow()}})
    return {"guest_id": guest["id"], "sent": sent}


# ---- shift handover notes & low-stock alerts ------------------------------------
async def add_shift_note(db: Any, restaurant_id: str, *, author: str, text: str, kind: str = "handover") -> Dict[str, Any]:
    now = utcnow()
    note = {
        "id": new_id(),
        "restaurant_id": restaurant_id,
        "author": author,
        "text": text,
        "kind": kind,
        "created_at": now,
        "updated_at": now,
    }
    await db.shift_notes.insert_one(dict(note))
    await emit(restaurant_id, "shift.note", {"note_id": note["id"], "kind": kind, "author": author}, channel="ops", require_staff=True)
    return serialize_doc(note)


async def list_shift_notes(db: Any, restaurant_id: str, *, limit: int = 50) -> List[Dict[str, Any]]:
    docs = await db.shift_notes.find({"restaurant_id": restaurant_id}).sort("created_at", -1).limit(max(1, min(limit, 200))).to_list(limit)
    return serialize_doc(docs)


async def delete_shift_note(db: Any, restaurant_id: str, note_id: str) -> Dict[str, Any]:
    result = await db.shift_notes.delete_one({"id": note_id, "restaurant_id": restaurant_id})
    if not result.deleted_count:
        raise HTTPException(status_code=404, detail="Note not found")
    return {"deleted": note_id}


async def low_stock_alerts(db: Any, restaurant_id: str) -> Dict[str, Any]:
    """Menu items marked out-of-stock ('86 board') as low-stock alerts."""
    out = await db.menu_stock.find({"restaurant_id": restaurant_id, "in_stock": False}).to_list(500)
    ids = [doc.get("food_item_id") for doc in out if doc.get("food_item_id")]
    names: Dict[str, str] = {}
    if ids:
        items = await db.food_items.find({"id": {"$in": ids}}).to_list(1000)
        names = {i["id"]: i.get("name") for i in items}
    alerts = [
        {
            "food_item_id": doc.get("food_item_id"),
            "name": names.get(doc.get("food_item_id")),
            "note": doc.get("note"),
            "updated_at": serialize_doc(doc).get("updated_at"),
        }
        for doc in out
    ]
    return {"restaurant_id": restaurant_id, "count": len(alerts), "alerts": alerts}
