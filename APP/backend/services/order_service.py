"""Order engine: cart validation, totals (GST-ready), KDS lifecycle and voids."""

import logging
from typing import Any, Dict, List, Optional

from fastapi import HTTPException

from core.utils import as_float, as_int, new_id, round_money, serialize_doc, serialize_docs, utcnow
from core.ws_manager import emit

from .booking_service import merged_settings
from .menu_service import menu_index, public_menu

logger = logging.getLogger(__name__)

# Allowed KDS / fulfilment transitions.
ALLOWED_TRANSITIONS: Dict[str, set] = {
    "pending": {"accepted", "preparing", "ready", "cancelled"},
    "accepted": {"preparing", "ready", "served", "cancelled"},
    "preparing": {"ready", "served", "cancelled"},
    "ready": {"served", "completed", "cancelled"},
    "served": {"completed"},
    "completed": set(),
    "cancelled": set(),
}

ACTIVE_FOR_BILLING = ("pending", "accepted", "preparing", "ready", "served")


def _line_total(line: Dict[str, Any]) -> float:
    return round_money(as_float(line.get("price"), 0.0) * as_int(line.get("quantity"), 0))


def compute_totals(lines: List[Dict[str, Any]], tax_rate: float) -> Dict[str, float]:
    live = [ln for ln in lines if not ln.get("voided")]
    subtotal = round_money(sum(_line_total(ln) for ln in live))
    tax_amount = round_money(subtotal * as_float(tax_rate, 0.0) / 100.0)
    return {"subtotal": subtotal, "tax_amount": tax_amount, "total": round_money(subtotal + tax_amount)}


def _new_line(index: int, item: Dict[str, Any], quantity: int, notes: Optional[str]) -> Dict[str, Any]:
    return {
        "line_id": new_id(),
        "food_item_id": item["id"],
        "name": item.get("name"),
        "price": as_float(item.get("price"), 0.0),
        "quantity": max(1, as_int(quantity, 1)),
        "notes": notes,
        "status": "pending",
        "voided": False,
    }


async def _build_lines(db: Any, restaurant_id: str, cart_lines: List[Any]) -> List[Dict[str, Any]]:
    if not cart_lines:
        raise HTTPException(status_code=400, detail="Order has no items")
    menu = menu_index(await public_menu(db, restaurant_id))
    lines: List[Dict[str, Any]] = []
    for index, raw in enumerate(cart_lines):
        data = raw.model_dump() if hasattr(raw, "model_dump") else dict(raw)
        item = menu.get(data.get("food_item_id"))
        if not item:
            raise HTTPException(status_code=400, detail=f"Unknown menu item: {data.get('food_item_id')}")
        if not item.get("in_stock", True):
            raise HTTPException(status_code=409, detail=f"'{item.get('name')}' is currently out of stock")
        lines.append(_new_line(index, item, as_int(data.get("quantity"), 1), data.get("notes")))
    return lines


async def create_order(
    db: Any,
    restaurant: Dict[str, Any],
    session: Dict[str, Any],
    payload: Any,
    *,
    actor: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    lines = await _build_lines(db, restaurant["id"], payload.lines)
    settings = merged_settings(restaurant)
    totals = compute_totals(lines, settings["tax_rate"])

    now = utcnow()
    order = {
        "id": new_id(),
        "restaurant_id": restaurant["id"],
        "table_id": session.get("table_id"),
        "table_label": session.get("table_label"),
        "session_id": session.get("id"),
        "channel": payload.channel or "table_qr",
        "status": "pending",
        "lines": lines,
        "subtotal": totals["subtotal"],
        "tax_rate": settings["tax_rate"],
        "tax_amount": totals["tax_amount"],
        "total": totals["total"],
        "currency": session.get("currency") or settings["currency"],
        "currency_symbol": settings["currency_symbol"],
        "tax_label": settings["tax_label"],
        "notes": payload.notes,
        "placed_by": (actor or {}).get("name") or "Guest",
        "created_at": now,
        "updated_at": now,
        "status_history": [{"status": "pending", "at": now, "by": (actor or {}).get("name") or "Guest"}],
    }
    await db.orders.insert_one(dict(order))

    await db.table_sessions.update_one(
        {"id": session["id"]},
        {"$addToSet": {"order_ids": order["id"]}, "$set": {"updated_at": now}},
    )
    await recompute_session_totals(db, session["id"])
    await db.tables.update_one(
        {"id": session.get("table_id")},
        {"$set": {"status": "occupied", "updated_at": now}},
    )

    await emit(
        restaurant["id"],
        "order.created",
        {"order_id": order["id"], "table_id": session.get("table_id"), "table_label": session.get("table_label"), "total": order["total"], "items": len(lines)},
        channel="kds",
    )
    return order


def _order_ref(order: Dict[str, Any]) -> str:
    return str(order.get("id", ""))[:6].upper()


async def serialize_order(order: Dict[str, Any]) -> Dict[str, Any]:
    out = serialize_doc(order)
    if out:
        out["ref"] = _order_ref(order)
    return out


async def get_order(db: Any, order_id: str) -> Dict[str, Any]:
    order = await db.orders.find_one({"id": order_id})
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    return order


async def list_orders(
    db: Any,
    restaurant_id: str,
    *,
    status: Optional[str] = None,
    statuses: Optional[List[str]] = None,
    table_id: Optional[str] = None,
    session_id: Optional[str] = None,
    limit: int = 200,
) -> List[Dict[str, Any]]:
    query: Dict[str, Any] = {"restaurant_id": restaurant_id}
    if status:
        query["status"] = status
    elif statuses:
        query["status"] = {"$in": statuses}
    if table_id:
        query["table_id"] = table_id
    if session_id:
        query["session_id"] = session_id
    cursor = db.orders.find(query).sort("created_at", -1).limit(max(1, min(limit, 500)))
    return [await serialize_order(o) for o in await cursor.to_list(length=limit)]


async def session_orders(db: Any, restaurant_id: str, session_id: str) -> List[Dict[str, Any]]:
    orders = await db.orders.find(
        {"restaurant_id": restaurant_id, "session_id": session_id, "status": {"$ne": "cancelled"}}
    ).sort("created_at", 1).to_list(500)
    return [await serialize_order(o) for o in orders]


async def update_order_status(
    db: Any,
    order: Dict[str, Any],
    new_status: str,
    *,
    actor: Optional[Dict[str, Any]] = None,
    reason: Optional[str] = None,
) -> Dict[str, Any]:
    current = order.get("status")
    if new_status == current:
        return order
    allowed = ALLOWED_TRANSITIONS.get(current, set())
    if new_status not in allowed:
        raise HTTPException(status_code=409, detail=f"Cannot move order from '{current}' to '{new_status}'")

    now = utcnow()
    by = (actor or {}).get("name") or (actor or {}).get("role") or "staff"
    await db.orders.update_one(
        {"id": order["id"]},
        {
            "$set": {"status": new_status, "updated_at": now},
            "$push": {"status_history": {"status": new_status, "at": now, "by": by, "reason": reason}},
        },
    )
    order["status"] = new_status
    order["updated_at"] = now

    await emit(
        order["restaurant_id"],
        "order.status",
        {"order_id": order["id"], "status": new_status, "table_id": order.get("table_id"), "ref": _order_ref(order)},
        channel="kds",
    )
    return order


async def void_line(
    db: Any,
    order: Dict[str, Any],
    line_id: str,
    *,
    actor: Optional[Dict[str, Any]] = None,
    reason: Optional[str] = None,
) -> Dict[str, Any]:
    lines = order.get("lines") or []
    target = next((ln for ln in lines if ln.get("line_id") == line_id), None)
    if not target:
        raise HTTPException(status_code=404, detail="Order line not found")
    if target.get("voided"):
        return order

    for line in lines:
        if line.get("line_id") == line_id:
            line["voided"] = True
            line["void_reason"] = reason
            line["voided_by"] = (actor or {}).get("name")

    totals = compute_totals(lines, as_float(order.get("tax_rate"), 0.0))
    now = utcnow()
    await db.orders.update_one(
        {"id": order["id"]},
        {"$set": {"lines": lines, "updated_at": now, **totals}},
    )
    order.update({"lines": lines, **totals, "updated_at": now})
    if order.get("session_id"):
        await recompute_session_totals(db, order["session_id"])

    await emit(
        order["restaurant_id"],
        "order.status",
        {"order_id": order["id"], "status": order.get("status"), "voided_line": line_id, "total": order["total"]},
        channel="kds",
    )
    return order


async def recompute_session_totals(db: Any, session_id: str) -> Dict[str, float]:
    orders = await db.orders.find(
        {"session_id": session_id, "status": {"$ne": "cancelled"}}
    ).to_list(500)
    subtotal = round_money(sum(as_float(o.get("subtotal"), 0.0) for o in orders))
    tax = round_money(sum(as_float(o.get("tax_amount"), 0.0) for o in orders))
    total = round_money(subtotal + tax)
    await db.table_sessions.update_one(
        {"id": session_id},
        {"$set": {"subtotal": subtotal, "tax_amount": tax, "total": total, "updated_at": utcnow()}},
    )
    return {"subtotal": subtotal, "tax_amount": tax, "total": total}


async def kds_feed(db: Any, restaurant_id: str, *, limit: int = 200) -> List[Dict[str, Any]]:
    """Active kitchen tickets (not yet served/completed/cancelled)."""
    orders = await db.orders.find(
        {"restaurant_id": restaurant_id, "status": {"$in": ["pending", "accepted", "preparing", "ready"]}}
    ).sort("created_at", 1).limit(max(1, min(limit, 500))).to_list(length=limit)
    return [await serialize_order(o) for o in orders]
