"""Counter POS billing: build a bill from a table session's orders and settle it.

Totals are GST-ready (per-restaurant `tax_rate` / `tax_label`). Settling a bill
records the payment, closes the table session, frees the table and updates its
lifetime revenue / dwell-time counters used by the Phase 2 heatmap.
"""

import logging
from datetime import timedelta
from typing import Any, Dict, List, Optional

from fastapi import HTTPException

from core.utils import as_float, as_int, ensure_utc, new_id, round_money, serialize_doc, utcnow
from core.ws_manager import emit
from models.order import PAYMENT_METHODS

from .booking_service import merged_settings
from .order_service import ACTIVE_FOR_BILLING
from .table_session_service import active_session_for_table, close_session

logger = logging.getLogger(__name__)

BILLABLE_ORDER_STATUSES = ACTIVE_FOR_BILLING + ("completed",)


async def next_receipt_number(db: Any, restaurant_id: str) -> int:
    doc = await db.counters.find_one_and_update(
        {"restaurant_id": restaurant_id, "kind": "receipt"},
        {"$inc": {"seq": 1}, "$setOnInsert": {"restaurant_id": restaurant_id, "kind": "receipt", "created_at": utcnow()}},
        upsert=True,
        return_document=True,
    )
    return as_int((doc or {}).get("seq"), 1)


async def _billable_orders(db: Any, session_id: str) -> List[Dict[str, Any]]:
    return await db.orders.find(
        {"session_id": session_id, "status": {"$in": list(BILLABLE_ORDER_STATUSES)}}
    ).sort("created_at", 1).to_list(500)


def _aggregate_lines(orders: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    lines: List[Dict[str, Any]] = []
    for order in orders:
        for line in order.get("lines") or []:
            if line.get("voided"):
                continue
            amount = round_money(as_float(line.get("price"), 0.0) * as_int(line.get("quantity"), 0))
            lines.append(
                {
                    "name": line.get("name"),
                    "quantity": as_int(line.get("quantity"), 0),
                    "price": as_float(line.get("price"), 0.0),
                    "amount": amount,
                    "order_ref": str(order.get("id", ""))[:6].upper(),
                }
            )
    return lines


def _compute(session: Dict[str, Any], restaurant: Dict[str, Any], orders: List[Dict[str, Any]], *, discount_percent: float = 0.0, discount_amount: float = 0.0) -> Dict[str, Any]:
    settings = merged_settings(restaurant)
    lines = _aggregate_lines(orders)
    subtotal = round_money(sum(ln["amount"] for ln in lines))

    if discount_percent:
        discount = round_money(subtotal * as_float(discount_percent, 0.0) / 100.0)
    else:
        discount = round_money(as_float(discount_amount, 0.0))
    discount = min(discount, subtotal)
    taxable = round_money(subtotal - discount)
    tax_amount = round_money(taxable * as_float(settings["tax_rate"], 0.0) / 100.0)
    total = round_money(taxable + tax_amount)

    return {
        "lines": lines,
        "subtotal": subtotal,
        "discount_percent": as_float(discount_percent, 0.0),
        "discount_amount": discount,
        "taxable_amount": taxable,
        "tax_label": settings["tax_label"],
        "tax_rate": settings["tax_rate"],
        "tax_amount": tax_amount,
        "total": total,
        "currency": session.get("currency") or settings["currency"],
        "currency_symbol": settings["currency_symbol"],
    }


async def bill_summary(db: Any, restaurant: Dict[str, Any], session: Dict[str, Any]) -> Dict[str, Any]:
    orders = await _billable_orders(db, session["id"])
    summary = _compute(session, restaurant, orders)
    opened = ensure_utc(session.get("opened_at"))
    dwell_minutes = round((utcnow() - opened).total_seconds() / 60.0, 1) if opened else 0.0
    summary.update(
        {
            "restaurant_id": restaurant["id"],
            "table_id": session.get("table_id"),
            "table_label": session.get("table_label"),
            "session_id": session.get("id"),
            "order_count": len(orders),
            "dwell_minutes": dwell_minutes,
        }
    )
    return summary


async def close_bill(
    db: Any,
    restaurant: Dict[str, Any],
    payload: Any,
    *,
    actor: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    session: Optional[Dict[str, Any]] = None
    if payload.session_id:
        session = await db.table_sessions.find_one({"id": payload.session_id, "restaurant_id": restaurant["id"]})
    if not session:
        session = await active_session_for_table(db, payload.table_id)
    if not session:
        raise HTTPException(status_code=404, detail="No open table session to bill")

    orders = await _billable_orders(db, session["id"])
    if not orders:
        raise HTTPException(status_code=400, detail="Nothing to bill for this table")

    amounts = _compute(session, restaurant, orders, discount_percent=payload.discount_percent, discount_amount=payload.discount_amount)
    total = amounts["total"]

    payments = []
    for payment in payload.payments or []:
        data = payment.model_dump() if hasattr(payment, "model_dump") else dict(payment)
        method = data.get("method") or "cash"
        if method not in PAYMENT_METHODS:
            raise HTTPException(status_code=400, detail=f"Unsupported payment method: {method}")
        payments.append({"method": method, "amount": round_money(data.get("amount")), "txn_ref": data.get("txn_ref")})

    paid_total = round_money(sum(p["amount"] for p in payments))
    if paid_total + 0.01 < total:
        raise HTTPException(status_code=400, detail=f"Paid amount {paid_total} is less than the bill total {total}")

    now = utcnow()
    number = await next_receipt_number(db, restaurant["id"])
    bill = {
        "id": new_id(),
        "number": number,
        "receipt_no": f"R-{number:05d}",
        "restaurant_id": restaurant["id"],
        "table_id": session.get("table_id"),
        "table_label": session.get("table_label"),
        "session_id": session.get("id"),
        "order_ids": [o["id"] for o in orders],
        **amounts,
        "payments": payments,
        "paid_total": paid_total,
        "change_due": round_money(max(0.0, paid_total - total)),
        "customer_name": payload.customer_name,
        "customer_phone": payload.customer_phone,
        "notes": payload.notes,
        "status": "paid",
        "closed_by": (actor or {}).get("name") or "staff",
        "created_at": now,
        "closed_at": now,
    }
    await db.bills.insert_one(dict(bill))

    # Mark orders completed and close the session/table.
    await db.orders.update_many(
        {"id": {"$in": bill["order_ids"]}},
        {"$set": {"status": "completed", "updated_at": now, "bill_id": bill["id"]}},
    )
    # Table auto-enters `cleaning` once paid; staff clears it via "Mark Clean".
    await close_session(db, session["id"], reason="billed", table_status="cleaning")

    opened = ensure_utc(session.get("opened_at"))
    dwell_minutes = round((now - opened).total_seconds() / 60.0, 1) if opened else 0.0
    await db.tables.update_one(
        {"id": session.get("table_id")},
        {"$inc": {"revenue_total": total, "dwell_minutes_total": dwell_minutes}, "$set": {"updated_at": now}},
    )

    # Loyalty: upsert the repeat-guest CRM record (best-effort, never blocks billing).
    try:
        from .hospitality_service import record_guest_visit

        await record_guest_visit(
            db,
            restaurant["id"],
            name=payload.customer_name,
            phone=payload.customer_phone,
            spend=total,
            covers=as_int(session.get("party_size"), 0),
            zone=session.get("zone"),
            table_label=session.get("table_label"),
        )
    except Exception as exc:  # pragma: no cover
        logger.warning("guest loyalty recording skipped: %s", exc)

    await emit(
        restaurant["id"],
        "bill.closed",
        {"bill_id": bill["id"], "receipt_no": bill["receipt_no"], "table_id": session.get("table_id"), "total": total},
        channel="ops",
    )
    return serialize_doc(bill)


async def list_bills(db: Any, restaurant_id: str, *, limit: int = 100) -> List[Dict[str, Any]]:
    cursor = db.bills.find({"restaurant_id": restaurant_id}).sort("created_at", -1).limit(max(1, min(limit, 500)))
    return [serialize_doc(b) for b in await cursor.to_list(length=limit)]


async def get_bill(db: Any, bill_id: str) -> Dict[str, Any]:
    bill = await db.bills.find_one({"id": bill_id})
    if not bill:
        raise HTTPException(status_code=404, detail="Bill not found")
    return serialize_doc(bill)


async def daily_report(db: Any, restaurant_id: str, *, days: int = 1) -> Dict[str, Any]:
    since = utcnow() - timedelta(days=days)
    bills = await db.bills.find({"restaurant_id": restaurant_id, "closed_at": {"$gte": since}}).to_list(5000)
    gross = round_money(sum(as_float(b.get("total"), 0.0) for b in bills))
    tax = round_money(sum(as_float(b.get("tax_amount"), 0.0) for b in bills))
    discount = round_money(sum(as_float(b.get("discount_amount"), 0.0) for b in bills))
    by_method: Dict[str, float] = {}
    for bill in bills:
        for payment in bill.get("payments") or []:
            by_method[payment.get("method", "other")] = round_money(by_method.get(payment.get("method", "other"), 0.0) + as_float(payment.get("amount"), 0.0))
    return {
        "restaurant_id": restaurant_id,
        "days": days,
        "bill_count": len(bills),
        "gross_sales": gross,
        "tax_collected": tax,
        "discounts": discount,
        "by_method": by_method,
    }
