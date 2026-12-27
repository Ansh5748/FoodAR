"""Table-scoped QR sessions.

A guest scans the table QR (`/table/{table_id}`), which opens (or resumes) an
*open* session for that table. The session is addressed by a signed, expiring
`table_session` JWT, so guests can order, call a waiter and request the bill
without any account - and without ever touching another table's data.
"""

import logging
from typing import Any, Dict, Optional, Tuple

from fastapi import HTTPException

from core.config import settings
from core.security import (
    SCOPE_TABLE_SESSION,
    create_table_session_token,
    decode_scoped_token,
)
from core.utils import ensure_utc, new_id, utcnow
from core.ws_manager import emit

logger = logging.getLogger(__name__)

ACTIVE_SESSION_STATUSES = ("open", "billing")


async def active_session_for_table(db: Any, table_id: str) -> Optional[Dict[str, Any]]:
    return await db.table_sessions.find_one(
        {"table_id": table_id, "status": {"$in": list(ACTIVE_SESSION_STATUSES)}}
    )


def _session_token(session: Dict[str, Any]) -> str:
    return create_table_session_token(
        table_id=session["table_id"],
        restaurant_id=session["restaurant_id"],
        session_id=session["id"],
        table_label=session.get("table_label"),
    )


async def open_or_resume_session(
    db: Any,
    table: Dict[str, Any],
    party_size: Optional[int] = None,
) -> Tuple[Dict[str, Any], str]:
    """Return the table's active session (creating one if needed) plus its token."""
    if table.get("maintenance") or table.get("status") == "blocked":
        raise HTTPException(status_code=409, detail="This table is currently unavailable")

    existing = await active_session_for_table(db, table["id"])
    if existing:
        updates: Dict[str, Any] = {}
        if party_size is not None:
            updates["party_size"] = party_size
        if updates:
            updates["updated_at"] = utcnow()
            await db.table_sessions.update_one({"id": existing["id"]}, {"$set": updates})
            existing.update(updates)
        return existing, _session_token(existing)

    restaurant = await db.restaurants.find_one({"id": table["restaurant_id"]})
    currency = (restaurant or {}).get("currency") or settings.default_currency
    now = utcnow()

    session = {
        "id": new_id(),
        "restaurant_id": table["restaurant_id"],
        "table_id": table["id"],
        "table_label": table.get("label"),
        "zone": table.get("zone"),
        "status": "open",
        "party_size": party_size or table.get("min_seats") or 2,
        "order_ids": [],
        "subtotal": 0.0,
        "tax_amount": 0.0,
        "discount_amount": 0.0,
        "total": 0.0,
        "currency": currency,
        "opened_at": now,
        "closed_at": None,
        "created_at": now,
        "updated_at": now,
    }
    session["token_hash"] = None
    await db.table_sessions.insert_one(dict(session))

    if table.get("status") != "occupied":
        await db.tables.update_one(
            {"id": table["id"]},
            {"$set": {"status": "occupied", "current_session_id": session["id"], "updated_at": now}},
        )

    await emit(
        table["restaurant_id"],
        "table.session.opened",
        {"table_id": table["id"], "session_id": session["id"], "table_label": table.get("label")},
        channel="floor",
    )
    return session, _session_token(session)


async def resolve_session(db: Any, token: str) -> Dict[str, Any]:
    """Validate a table-session token and return the live session document."""
    try:
        payload = decode_scoped_token(token, SCOPE_TABLE_SESSION)
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid or expired table session")

    session_id = payload.get("session_id") or payload.get("sub")
    session = await db.table_sessions.find_one({"id": session_id})
    if not session:
        raise HTTPException(status_code=404, detail="Table session not found")
    if session.get("status") not in ACTIVE_SESSION_STATUSES:
        raise HTTPException(status_code=410, detail="This table session has been closed")
    return session


async def close_session(
    db: Any,
    session_id: str,
    *,
    reason: str = "closed",
    table_status: str = "free",
) -> Optional[Dict[str, Any]]:
    session = await db.table_sessions.find_one({"id": session_id})
    if not session:
        return None
    now = utcnow()
    await db.table_sessions.update_one(
        {"id": session_id},
        {"$set": {"status": "closed", "closed_at": now, "updated_at": now, "close_reason": reason}},
    )
    session.update({"status": "closed", "closed_at": now})

    await db.tables.update_one(
        {"id": session["table_id"]},
        {"$set": {"status": table_status, "updated_at": now}, "$unset": {"current_session_id": ""}},
    )
    await emit(
        session["restaurant_id"],
        "table.session.closed",
        {"table_id": session["table_id"], "session_id": session_id, "reason": reason, "table_status": table_status},
        channel="floor",
    )
    return session


async def set_session_billing(db: Any, session_id: str) -> None:
    await db.table_sessions.update_one(
        {"id": session_id},
        {"$set": {"status": "billing", "updated_at": utcnow()}},
    )


def session_meta(session: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "id": session.get("id"),
        "table_id": session.get("table_id"),
        "table_label": session.get("table_label"),
        "restaurant_id": session.get("restaurant_id"),
        "status": session.get("status"),
        "party_size": session.get("party_size"),
        "opened_at": ensure_utc(session.get("opened_at")).isoformat() if session.get("opened_at") else None,
    }
