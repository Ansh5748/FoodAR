"""Additional hospitality APIs: table cleaning, waitlist pager, no-show late
flagging, arrival confirmation, guest CRM/loyalty, shift handover notes and
low-stock alerts.
"""

import logging
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Query

from core.audit import log_action
from core.deps import assert_restaurant_access, get_db, require_any_permission, require_permission
from core.permissions import (
    ACCEPT_WAITER_CALLS,
    MANAGE_BOOKINGS,
    VIEW_ANALYTICS,
    VIEW_ORDERS,
)
from core.utils import serialize_doc
from models.booking import BookingTokenRequest
from models.order import ServiceCallCreate  # noqa: F401  (kept for parity of imports)
from services.booking_service import get_booking_by_token
from services.hospitality_service import (
    add_shift_note,
    confirm_arrival,
    delete_shift_note,
    flag_late_bookings,
    get_guest,
    list_guests,
    list_shift_notes,
    low_stock_alerts,
    mark_table_clean,
    notify_waitlist,
    send_thank_you,
    tables_awaiting_clean,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["hospitality"])

FLOOR_PERMS = (VIEW_ORDERS, ACCEPT_WAITER_CALLS, MANAGE_BOOKINGS)


async def _load_restaurant(db: Any, restaurant_id: str) -> Dict[str, Any]:
    restaurant = await db.restaurants.find_one({"id": restaurant_id})
    if not restaurant:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    return restaurant


# ---- table cleaning timer -------------------------------------------------------
@router.get("/api/v2/restaurants/{restaurant_id}/tables/awaiting-clean")
async def awaiting_clean(
    restaurant_id: str,
    principal: Dict[str, Any] = Depends(require_any_permission(*FLOOR_PERMS)),
    db: Any = Depends(get_db),
):
    await assert_restaurant_access(db, principal, restaurant_id)
    return {"tables": await tables_awaiting_clean(db, restaurant_id)}


@router.post("/api/v2/tables/{table_id}/clean")
async def clean_table(
    table_id: str,
    principal: Dict[str, Any] = Depends(require_any_permission(*FLOOR_PERMS)),
    db: Any = Depends(get_db),
):
    table = await db.tables.find_one({"id": table_id})
    if not table:
        raise HTTPException(status_code=404, detail="Table not found")
    await assert_restaurant_access(db, principal, table["restaurant_id"])
    result = await mark_table_clean(db, table_id)
    await log_action(db, table["restaurant_id"], "table.clean", actor=principal, target_type="table", target_id=table_id)
    return result


# ---- waitlist pager -------------------------------------------------------------
@router.post("/api/v2/waitlist/{waitlist_id}/notify")
async def notify_waitlist_entry(
    waitlist_id: str,
    principal: Dict[str, Any] = Depends(require_permission(MANAGE_BOOKINGS)),
    db: Any = Depends(get_db),
):
    entry = await db.waitlist.find_one({"id": waitlist_id})
    if not entry:
        raise HTTPException(status_code=404, detail="Waitlist entry not found")
    await assert_restaurant_access(db, principal, entry["restaurant_id"])
    result = await notify_waitlist(db, entry)
    await log_action(db, entry["restaurant_id"], "waitlist.notify", actor=principal, target_type="waitlist", target_id=waitlist_id)
    return result


# ---- no-show protection & arrival ----------------------------------------------
@router.post("/api/v2/restaurants/{restaurant_id}/bookings/flag-late")
async def flag_late(
    restaurant_id: str,
    grace_minutes: int = Query(default=0, ge=0, le=120),
    principal: Dict[str, Any] = Depends(require_any_permission(MANAGE_BOOKINGS, VIEW_ORDERS)),
    db: Any = Depends(get_db),
):
    restaurant = await assert_restaurant_access(db, principal, restaurant_id)
    return await flag_late_bookings(db, restaurant, grace_minutes=grace_minutes or None)


@router.post("/api/v2/bookings/{booking_id}/arrive")
async def arrive_booking(
    booking_id: str,
    principal: Dict[str, Any] = Depends(require_any_permission(*FLOOR_PERMS)),
    db: Any = Depends(get_db),
):
    booking = await db.bookings.find_one({"id": booking_id})
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")
    restaurant = await assert_restaurant_access(db, principal, booking["restaurant_id"])
    result = await confirm_arrival(db, restaurant, booking)
    await log_action(db, booking["restaurant_id"], "booking.arrive", actor=principal, target_type="booking", target_id=booking_id)
    return result


@router.post("/api/v2/public/bookings/arrive")
async def public_arrive_booking(payload: BookingTokenRequest, db: Any = Depends(get_db)):
    """Guest taps 'Confirm Arrived' from the walkthrough / manage link."""
    booking = await get_booking_by_token(db, payload.token)
    if not booking:
        raise HTTPException(status_code=404, detail="Invalid or expired booking link")
    restaurant = await _load_restaurant(db, booking["restaurant_id"])
    return await confirm_arrival(db, restaurant, booking)


# ---- guest CRM / loyalty --------------------------------------------------------
@router.get("/api/v2/restaurants/{restaurant_id}/guests")
async def get_guests(
    restaurant_id: str,
    limit: int = Query(default=200, ge=1, le=500),
    principal: Dict[str, Any] = Depends(require_any_permission(MANAGE_BOOKINGS, VIEW_ANALYTICS)),
    db: Any = Depends(get_db),
):
    await assert_restaurant_access(db, principal, restaurant_id)
    return {"guests": await list_guests(db, restaurant_id, limit=limit)}


@router.get("/api/v2/guests/{guest_id}")
async def get_guest_profile(
    guest_id: str,
    principal: Dict[str, Any] = Depends(require_any_permission(MANAGE_BOOKINGS, VIEW_ANALYTICS)),
    db: Any = Depends(get_db),
):
    guest = await db.guests.find_one({"id": guest_id})
    if not guest:
        raise HTTPException(status_code=404, detail="Guest not found")
    await assert_restaurant_access(db, principal, guest["restaurant_id"])
    return serialize_doc(guest)


@router.post("/api/v2/guests/{guest_id}/thank-you")
async def guest_thank_you(
    guest_id: str,
    principal: Dict[str, Any] = Depends(require_permission(MANAGE_BOOKINGS)),
    db: Any = Depends(get_db),
):
    guest = await db.guests.find_one({"id": guest_id})
    if not guest:
        raise HTTPException(status_code=404, detail="Guest not found")
    restaurant = await assert_restaurant_access(db, principal, guest["restaurant_id"])
    result = await send_thank_you(db, restaurant, serialize_doc(guest))
    await log_action(db, guest["restaurant_id"], "guest.thank_you", actor=principal, target_type="guest", target_id=guest_id, details={"sent": result.get("sent")})
    return result


# ---- shift handover notes -------------------------------------------------------
@router.get("/api/v2/restaurants/{restaurant_id}/shift-notes")
async def get_shift_notes(
    restaurant_id: str,
    principal: Dict[str, Any] = Depends(require_any_permission(*FLOOR_PERMS)),
    db: Any = Depends(get_db),
):
    await assert_restaurant_access(db, principal, restaurant_id)
    return {"notes": await list_shift_notes(db, restaurant_id)}


@router.post("/api/v2/restaurants/{restaurant_id}/shift-notes")
async def create_shift_note(
    restaurant_id: str,
    payload: Dict[str, Any],
    principal: Dict[str, Any] = Depends(require_any_permission(*FLOOR_PERMS)),
    db: Any = Depends(get_db),
):
    await assert_restaurant_access(db, principal, restaurant_id)
    text = (payload or {}).get("text")
    if not text:
        raise HTTPException(status_code=400, detail="text is required")
    note = await add_shift_note(
        db,
        restaurant_id,
        author=principal.get("name") or principal.get("email") or "staff",
        text=text,
        kind=(payload or {}).get("kind") or "handover",
    )
    return note


@router.delete("/api/v2/restaurants/{restaurant_id}/shift-notes/{note_id}")
async def remove_shift_note(
    restaurant_id: str,
    note_id: str,
    principal: Dict[str, Any] = Depends(require_any_permission(*FLOOR_PERMS)),
    db: Any = Depends(get_db),
):
    await assert_restaurant_access(db, principal, restaurant_id)
    return await delete_shift_note(db, restaurant_id, note_id)


# ---- low-stock alerts -----------------------------------------------------------
@router.get("/api/v2/restaurants/{restaurant_id}/low-stock")
async def get_low_stock(
    restaurant_id: str,
    principal: Dict[str, Any] = Depends(require_any_permission(*FLOOR_PERMS, VIEW_ANALYTICS)),
    db: Any = Depends(get_db),
):
    await assert_restaurant_access(db, principal, restaurant_id)
    return await low_stock_alerts(db, restaurant_id)
