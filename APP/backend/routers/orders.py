"""Ordering APIs: guest table-QR sessions/orders + staff order & KDS management."""

import logging
from typing import Any, Dict, Optional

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
    EDIT_ORDERS,
    PROCESS_BILLS,
    VIEW_ANALYTICS,
    VIEW_ORDERS,
    VOID_ITEMS,
)
from core.utils import serialize_doc
from models.order import OrderCreate, OrderStatusUpdate, SessionOpen, VoidItemRequest
from services.billing_service import bill_summary
from services.menu_service import public_menu
from services.order_service import (
    create_order,
    get_order,
    kds_feed,
    list_orders,
    session_orders,
    update_order_status,
    void_line,
)
from services.table_session_service import (
    open_or_resume_session,
    resolve_session,
    session_meta,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["orders"])

ORDER_VIEW_PERMS = (VIEW_ORDERS, EDIT_ORDERS, ACCEPT_WAITER_CALLS, PROCESS_BILLS, VIEW_ANALYTICS)
ORDER_EDIT_PERMS = (EDIT_ORDERS, ACCEPT_WAITER_CALLS, PROCESS_BILLS)


async def _table_and_restaurant(db: Any, table_id: str):
    table = await db.tables.find_one({"id": table_id})
    if not table:
        raise HTTPException(status_code=404, detail="Table not found")
    restaurant = await db.restaurants.find_one({"id": table["restaurant_id"]})
    if not restaurant:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    return table, restaurant


async def _session_context(db: Any, token: str):
    session = await resolve_session(db, token)
    table = await db.tables.find_one({"id": session["table_id"]})
    restaurant = await db.restaurants.find_one({"id": session["restaurant_id"]})
    if not table or not restaurant:
        raise HTTPException(status_code=404, detail="Table session context not found")
    return session, table, restaurant


# ---- guest: table session + ordering -------------------------------------------
@router.post("/api/v2/public/tables/{table_id}/session")
async def open_table_session(table_id: str, payload: SessionOpen, db: Any = Depends(get_db)):
    table, restaurant = await _table_and_restaurant(db, table_id)
    session, token = await open_or_resume_session(db, table, payload.party_size)
    return {
        "session": session_meta(session),
        "token": token,
        "table": {
            "id": table["id"],
            "label": table.get("label"),
            "zone": table.get("zone"),
            "max_seats": table.get("max_seats"),
            "perks": table.get("perks") or [],
        },
        "restaurant": {
            "id": restaurant["id"],
            "name": restaurant.get("name"),
            "image_url": restaurant.get("image_url"),
        },
    }


@router.get("/api/v2/public/tables/session/{token}")
async def get_table_session(token: str, db: Any = Depends(get_db)):
    session, table, restaurant = await _session_context(db, token)
    return {
        "session": session_meta(session),
        "table": {"id": table["id"], "label": table.get("label"), "zone": table.get("zone")},
        "restaurant": {"id": restaurant["id"], "name": restaurant.get("name"), "image_url": restaurant.get("image_url")},
    }


@router.get("/api/v2/public/tables/session/{token}/menu")
async def get_table_menu(token: str, db: Any = Depends(get_db)):
    session, _table, restaurant = await _session_context(db, token)
    return {"restaurant_id": restaurant["id"], "items": await public_menu(db, restaurant["id"])}


@router.get("/api/v2/public/tables/session/{token}/orders")
async def get_guest_orders(token: str, db: Any = Depends(get_db)):
    session, _table, restaurant = await _session_context(db, token)
    return await session_orders(db, restaurant["id"], session["id"])


@router.post("/api/v2/public/tables/session/{token}/orders")
async def place_guest_order(token: str, payload: OrderCreate, db: Any = Depends(get_db)):
    session, _table, restaurant = await _session_context(db, token)
    payload.channel = "table_qr"
    order = await create_order(db, restaurant, session, payload)
    return serialize_doc(order)


@router.get("/api/v2/public/tables/session/{token}/bill")
async def get_guest_bill(token: str, db: Any = Depends(get_db)):
    session, _table, restaurant = await _session_context(db, token)
    return await bill_summary(db, restaurant, session)


# ---- staff: orders + KDS --------------------------------------------------------
@router.get("/api/v2/restaurants/{restaurant_id}/orders")
async def staff_list_orders(
    restaurant_id: str,
    status: Optional[str] = Query(default=None),
    active: bool = Query(default=False),
    table_id: Optional[str] = Query(default=None),
    session_id: Optional[str] = Query(default=None),
    limit: int = Query(default=200, ge=1, le=500),
    principal: Dict[str, Any] = Depends(require_any_permission(*ORDER_VIEW_PERMS)),
    db: Any = Depends(get_db),
):
    await assert_restaurant_access(db, principal, restaurant_id)
    statuses = ["pending", "accepted", "preparing", "ready", "served"] if active else None
    return await list_orders(
        db, restaurant_id, status=status, statuses=statuses, table_id=table_id, session_id=session_id, limit=limit
    )


@router.get("/api/v2/restaurants/{restaurant_id}/kds")
async def get_kds(
    restaurant_id: str,
    principal: Dict[str, Any] = Depends(require_any_permission(VIEW_ORDERS, EDIT_ORDERS, ACCEPT_WAITER_CALLS)),
    db: Any = Depends(get_db),
):
    await assert_restaurant_access(db, principal, restaurant_id)
    return await kds_feed(db, restaurant_id)


@router.patch("/api/v2/orders/{order_id}/status")
async def set_order_status(
    order_id: str,
    payload: OrderStatusUpdate,
    principal: Dict[str, Any] = Depends(require_any_permission(*ORDER_EDIT_PERMS)),
    db: Any = Depends(get_db),
):
    order = await get_order(db, order_id)
    await assert_restaurant_access(db, principal, order["restaurant_id"])
    updated = await update_order_status(db, order, payload.status, actor=principal, reason=payload.reason)
    await log_action(
        db, order["restaurant_id"], "order.status", actor=principal,
        target_type="order", target_id=order_id, details={"status": payload.status, "reason": payload.reason},
    )
    return serialize_doc(updated)


@router.post("/api/v2/orders/{order_id}/lines/{line_id}/void")
async def void_order_line(
    order_id: str,
    line_id: str,
    payload: VoidItemRequest,
    principal: Dict[str, Any] = Depends(require_permission(VOID_ITEMS)),
    db: Any = Depends(get_db),
):
    order = await get_order(db, order_id)
    await assert_restaurant_access(db, principal, order["restaurant_id"])
    updated = await void_line(db, order, line_id, actor=principal, reason=payload.reason)
    await log_action(
        db, order["restaurant_id"], "order.void_item", actor=principal, severity="warning",
        target_type="order", target_id=order_id, details={"line_id": line_id, "reason": payload.reason},
    )
    return serialize_doc(updated)


@router.get("/api/v2/restaurants/{restaurant_id}/table-sessions")
async def list_table_sessions(
    restaurant_id: str,
    principal: Dict[str, Any] = Depends(require_any_permission(VIEW_ORDERS, PROCESS_BILLS, ACCEPT_WAITER_CALLS)),
    db: Any = Depends(get_db),
):
    await assert_restaurant_access(db, principal, restaurant_id)
    sessions = await db.table_sessions.find(
        {"restaurant_id": restaurant_id, "status": {"$in": ["open", "billing"]}}
    ).sort("opened_at", 1).to_list(200)
    return [serialize_doc(s) for s in sessions]
