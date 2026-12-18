"""Service-call APIs: guest Call Waiter / Request Bill + staff handling."""

import logging
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Query

from core.audit import log_action
from core.deps import (
    assert_restaurant_access,
    get_db,
    require_any_permission,
)
from core.permissions import ACCEPT_WAITER_CALLS, PROCESS_BILLS, VIEW_ORDERS
from core.utils import serialize_doc
from models.order import ServiceCallCreate
from services.service_call_service import (
    ack_call,
    create_call,
    get_call,
    list_calls,
    pending_count,
    resolve_call,
)
from services.table_session_service import resolve_session

logger = logging.getLogger(__name__)

router = APIRouter(tags=["service-calls"])

CALL_PERMS = (ACCEPT_WAITER_CALLS, VIEW_ORDERS, PROCESS_BILLS)


@router.post("/api/v2/public/tables/session/{token}/call")
async def raise_service_call(token: str, payload: ServiceCallCreate, db: Any = Depends(get_db)):
    session = await resolve_session(db, token)
    table = await db.tables.find_one({"id": session["table_id"]})
    restaurant = await db.restaurants.find_one({"id": session["restaurant_id"]})
    if not table or not restaurant:
        raise HTTPException(status_code=404, detail="Table not found")
    call = await create_call(db, restaurant, table=table, session=session, call_type=payload.type, note=payload.note)
    return serialize_doc(call)


@router.get("/api/v2/restaurants/{restaurant_id}/service-calls")
async def staff_list_calls(
    restaurant_id: str,
    open_only: bool = Query(default=False),
    principal: Dict[str, Any] = Depends(require_any_permission(*CALL_PERMS)),
    db: Any = Depends(get_db),
):
    await assert_restaurant_access(db, principal, restaurant_id)
    statuses = ["pending", "acknowledged"] if open_only else None
    calls = await list_calls(db, restaurant_id, statuses=statuses)
    return {"calls": calls, "open_count": await pending_count(db, restaurant_id)}


@router.post("/api/v2/service-calls/{call_id}/ack")
async def acknowledge_call(
    call_id: str,
    principal: Dict[str, Any] = Depends(require_any_permission(*CALL_PERMS)),
    db: Any = Depends(get_db),
):
    call = await get_call(db, call_id)
    await assert_restaurant_access(db, principal, call["restaurant_id"])
    updated = await ack_call(db, call, principal)
    await log_action(db, call["restaurant_id"], "service_call.ack", actor=principal, target_type="service_call", target_id=call_id)
    return serialize_doc(updated)


@router.post("/api/v2/service-calls/{call_id}/resolve")
async def resolve_service_call(
    call_id: str,
    principal: Dict[str, Any] = Depends(require_any_permission(*CALL_PERMS)),
    db: Any = Depends(get_db),
):
    call = await get_call(db, call_id)
    await assert_restaurant_access(db, principal, call["restaurant_id"])
    updated = await resolve_call(db, call, principal)
    await log_action(db, call["restaurant_id"], "service_call.resolve", actor=principal, target_type="service_call", target_id=call_id)
    return serialize_doc(updated)
