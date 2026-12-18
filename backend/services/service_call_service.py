"""Service calls: Call Waiter / Request Bill with cooldowns and escalation.

Guest taps raise a call against their table session. Calls are pushed over the
WebSocket to staff, then acknowledged and resolved. Any call left unacknowledged
past `settings.escalation_seconds` is escalated by the maintenance sweep.
"""

import logging
from typing import Any, Dict, List, Optional

from fastapi import HTTPException

from core.config import settings
from core.rate_limit import cooldowns
from core.utils import as_int, ensure_utc, new_id, serialize_doc, utcnow
from core.ws_manager import emit
from models.order import SERVICE_CALL_STATUSES, SERVICE_CALL_TYPES

logger = logging.getLogger(__name__)

OPEN_CALL_STATUSES = ("pending", "acknowledged")


async def create_call(
    db: Any,
    restaurant: Dict[str, Any],
    *,
    table: Dict[str, Any],
    session: Optional[Dict[str, Any]] = None,
    call_type: str,
    note: Optional[str] = None,
) -> Dict[str, Any]:
    if call_type not in SERVICE_CALL_TYPES:
        raise HTTPException(status_code=400, detail=f"type must be one of {', '.join(SERVICE_CALL_TYPES)}")

    # Cooldown: one identical call per table per window (prevents spam-tapping).
    allowed, retry_after = cooldowns.check(f"call:{table['id']}:{call_type}", settings.service_call_cooldown_seconds)
    if not allowed:
        raise HTTPException(status_code=429, detail=f"Please wait {int(retry_after) + 1}s before calling again")

    now = utcnow()
    call = {
        "id": new_id(),
        "restaurant_id": restaurant["id"],
        "table_id": table["id"],
        "table_label": table.get("label"),
        "zone": table.get("zone"),
        "session_id": (session or {}).get("id"),
        "type": call_type,
        "note": note,
        "status": "pending",
        "escalated": False,
        "created_at": now,
        "ack_at": None,
        "ack_by": None,
        "resolved_at": None,
        "resolved_by": None,
        "updated_at": now,
    }
    await db.service_calls.insert_one(dict(call))

    await emit(
        restaurant["id"],
        "service_call.created",
        {
            "call_id": call["id"],
            "table_id": table["id"],
            "table_label": table.get("label"),
            "type": call_type,
            "note": note,
        },
        channel="ops",
    )
    return call


async def list_calls(
    db: Any,
    restaurant_id: str,
    *,
    statuses: Optional[List[str]] = None,
    limit: int = 100,
) -> List[Dict[str, Any]]:
    query: Dict[str, Any] = {"restaurant_id": restaurant_id}
    if statuses:
        query["status"] = {"$in": statuses}
    cursor = db.service_calls.find(query).sort("created_at", -1).limit(max(1, min(limit, 300)))
    return [serialize_doc(c) for c in await cursor.to_list(length=limit)]


async def get_call(db: Any, call_id: str) -> Dict[str, Any]:
    call = await db.service_calls.find_one({"id": call_id})
    if not call:
        raise HTTPException(status_code=404, detail="Service call not found")
    return call


async def _transition(db: Any, call: Dict[str, Any], status: str, actor: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    now = utcnow()
    by = (actor or {}).get("name") or (actor or {}).get("role") or "staff"
    field = "ack" if status == "acknowledged" else "resolved"
    await db.service_calls.update_one(
        {"id": call["id"]},
        {"$set": {"status": status, f"{field}_at": now, f"{field}_by": by, "updated_at": now}},
    )
    call.update({"status": status, f"{field}_at": now, f"{field}_by": by})
    await emit(
        call["restaurant_id"],
        "service_call.updated",
        {"call_id": call["id"], "table_id": call.get("table_id"), "status": status, "type": call.get("type")},
        channel="ops",
    )
    return call


async def ack_call(db: Any, call: Dict[str, Any], actor: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    if call.get("status") != "pending":
        raise HTTPException(status_code=409, detail="Only pending calls can be acknowledged")
    return await _transition(db, call, "acknowledged", actor)


async def resolve_call(db: Any, call: Dict[str, Any], actor: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    if call.get("status") not in OPEN_CALL_STATUSES:
        raise HTTPException(status_code=409, detail="Call is already resolved")
    return await _transition(db, call, "resolved", actor)


async def pending_count(db: Any, restaurant_id: str) -> int:
    return await db.service_calls.count_documents(
        {"restaurant_id": restaurant_id, "status": {"$in": list(OPEN_CALL_STATUSES)}}
    )


async def escalate_pending_calls(db: Any) -> int:
    """Flag un-acknowledged calls older than the escalation window. Never raises."""
    from datetime import timedelta

    cutoff = utcnow() - timedelta(seconds=settings.escalation_seconds)
    pending = await db.service_calls.find(
        {"status": "pending", "escalated": False, "created_at": {"$lte": cutoff}}
    ).to_list(200)
    count = 0
    for call in pending:
        await db.service_calls.update_one(
            {"id": call["id"]},
            {"$set": {"escalated": True, "escalated_at": utcnow()}},
        )
        await emit(
            call["restaurant_id"],
            "service_call.escalated",
            {"call_id": call["id"], "table_id": call.get("table_id"), "table_label": call.get("table_label"), "type": call.get("type")},
            channel="ops",
        )
        count += 1
    return count
