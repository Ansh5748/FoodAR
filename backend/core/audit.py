"""Audit trail for sensitive actions (voids, discounts, bill closures, role changes)."""

import logging
from typing import Any, Dict, List, Optional

from .utils import new_id, serialize_docs, utcnow

logger = logging.getLogger(__name__)


async def log_action(
    db: Any,
    restaurant_id: Optional[str],
    action: str,
    *,
    actor: Optional[Dict[str, Any]] = None,
    target_type: Optional[str] = None,
    target_id: Optional[str] = None,
    details: Optional[Dict[str, Any]] = None,
    severity: str = "info",
) -> Dict[str, Any]:
    """Insert an entry into `audit_logs`. Never raises."""
    actor = actor or {}
    doc = {
        "id": new_id(),
        "restaurant_id": restaurant_id,
        "action": action,
        "actor_id": actor.get("id"),
        "actor_name": actor.get("name"),
        "actor_role": actor.get("role"),
        "actor_kind": actor.get("kind"),
        "target_type": target_type,
        "target_id": target_id,
        "details": details or {},
        "severity": severity,
        "created_at": utcnow(),
    }
    try:
        await db.audit_logs.insert_one(dict(doc))
    except Exception as exc:  # pragma: no cover - audit must never break a request
        logger.error("Failed to write audit log (%s): %s", action, exc)
    return doc


async def list_audit_logs(
    db: Any,
    restaurant_id: str,
    *,
    action: Optional[str] = None,
    limit: int = 100,
) -> List[Dict[str, Any]]:
    query: Dict[str, Any] = {"restaurant_id": restaurant_id}
    if action:
        query["action"] = action
    cursor = db.audit_logs.find(query).sort("created_at", -1).limit(max(1, min(limit, 500)))
    return serialize_docs(await cursor.to_list(length=limit))
