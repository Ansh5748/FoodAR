"""Counter POS billing APIs (GST-ready bills, payments, daily report)."""

import logging
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Query

from core.audit import log_action
from core.deps import (
    assert_restaurant_access,
    get_db,
    require_any_permission,
    require_permission,
)
from core.permissions import PROCESS_BILLS, VIEW_ANALYTICS, VIEW_ORDERS
from core.utils import serialize_doc
from models.order import BillCreate
from services.billing_service import (
    bill_summary,
    close_bill,
    daily_report,
    get_bill,
    list_bills,
)
from services.table_session_service import active_session_for_table, set_session_billing

logger = logging.getLogger(__name__)

router = APIRouter(tags=["billing"])

POS_PERMS = (PROCESS_BILLS, VIEW_ORDERS, VIEW_ANALYTICS)


@router.get("/api/v2/restaurants/{restaurant_id}/tables/{table_id}/bill")
async def preview_table_bill(
    restaurant_id: str,
    table_id: str,
    principal: Dict[str, Any] = Depends(require_any_permission(*POS_PERMS)),
    db: Any = Depends(get_db),
):
    restaurant = await assert_restaurant_access(db, principal, restaurant_id)
    session = await active_session_for_table(db, table_id)
    if not session:
        raise HTTPException(status_code=404, detail="No open table session for this table")
    return await bill_summary(db, restaurant, session)


@router.post("/api/v2/restaurants/{restaurant_id}/bills")
async def settle_bill(
    restaurant_id: str,
    payload: BillCreate,
    principal: Dict[str, Any] = Depends(require_permission(PROCESS_BILLS)),
    db: Any = Depends(get_db),
):
    restaurant = await assert_restaurant_access(db, principal, restaurant_id)
    session = await active_session_for_table(db, payload.table_id)
    if session:
        await set_session_billing(db, session["id"])
    bill = await close_bill(db, restaurant, payload, actor=principal)
    await log_action(
        db, restaurant_id, "bill.closed", actor=principal, target_type="bill", target_id=bill["id"],
        details={"receipt_no": bill.get("receipt_no"), "total": bill.get("total")},
    )
    return bill


@router.get("/api/v2/restaurants/{restaurant_id}/bills")
async def get_bills(
    restaurant_id: str,
    limit: int = Query(default=100, ge=1, le=500),
    principal: Dict[str, Any] = Depends(require_any_permission(*POS_PERMS)),
    db: Any = Depends(get_db),
):
    await assert_restaurant_access(db, principal, restaurant_id)
    return await list_bills(db, restaurant_id, limit=limit)


@router.get("/api/v2/bills/{bill_id}")
async def get_bill_detail(
    bill_id: str,
    principal: Dict[str, Any] = Depends(require_any_permission(*POS_PERMS)),
    db: Any = Depends(get_db),
):
    bill = await get_bill(db, bill_id)
    await assert_restaurant_access(db, principal, bill["restaurant_id"])
    return bill


@router.get("/api/v2/restaurants/{restaurant_id}/reports/daily")
async def get_daily_report(
    restaurant_id: str,
    days: int = Query(default=1, ge=1, le=90),
    principal: Dict[str, Any] = Depends(require_permission(VIEW_ANALYTICS)),
    db: Any = Depends(get_db),
):
    await assert_restaurant_access(db, principal, restaurant_id)
    return await daily_report(db, restaurant_id, days=days)
