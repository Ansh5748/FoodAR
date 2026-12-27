"""Realtime WebSocket endpoint: `/ws/{restaurant_id}`.

Customers (anonymous) may connect read-only to stream live floor/status updates.
Staff/owners may pass `?token=<jwt>` to be recognised, receive staff-only alerts,
subscribe to channels and broadcast presence/ops messages to their restaurant room.
"""

import json
import logging
from typing import Any, Dict, Optional

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect

from core import db as db_module
from core.security import decode_token
from core.ws_manager import manager

logger = logging.getLogger(__name__)

router = APIRouter(tags=["realtime"])

OWNER_ROLES = ("restaurant_owner", "admin", "super_admin")


async def _resolve_meta(token: Optional[str], restaurant_id: str) -> Dict[str, Any]:
    """Best-effort staff identification from an optional JWT."""
    meta: Dict[str, Any] = {
        "is_staff": False,
        "is_owner": False,
        "role": None,
        "user_id": None,
        "name": None,
        "kind": "guest",
        "channels": None,
    }
    if not token or not db_module.db_available():
        return meta

    try:
        payload = decode_token(token)
        email = payload.get("sub")
        if not email:
            return meta
        db = db_module.get_db()

        user = await db.users.find_one({"email": email})
        if user:
            is_owner = user.get("role") in OWNER_ROLES
            meta.update(
                {
                    "is_staff": True,
                    "is_owner": is_owner,
                    "role": user.get("role"),
                    "user_id": user.get("id"),
                    "name": user.get("name"),
                    "kind": "user",
                }
            )
            return meta

        employee = await db.employees.find_one({"email": email})
        if employee and employee.get("is_active"):
            if not employee.get("restaurant_id") or employee.get("restaurant_id") == restaurant_id:
                meta.update(
                    {
                        "is_staff": True,
                        "is_owner": False,
                        "role": employee.get("role"),
                        "user_id": employee.get("id"),
                        "name": employee.get("name"),
                        "kind": "employee",
                        "channels": employee.get("channels"),
                    }
                )
    except Exception as exc:  # invalid/expired token -> stay anonymous
        logger.debug("WS token rejected: %s", exc)

    return meta


@router.websocket("/ws/{restaurant_id}")
async def restaurant_socket(
    websocket: WebSocket,
    restaurant_id: str,
    token: Optional[str] = Query(default=None),
) -> None:
    meta = await _resolve_meta(token, restaurant_id)
    online = await manager.connect(websocket, restaurant_id, meta)

    await manager.send_personal(
        websocket,
        {
            "type": "connected",
            "restaurant_id": restaurant_id,
            "is_staff": meta.get("is_staff"),
            "role": meta.get("role"),
            "online": online,
        },
    )
    await manager.broadcast(
        restaurant_id,
        {"type": "presence", "data": {"online": online, "staff_online": manager.online_count(restaurant_id, staff_only=True)}},
        require_staff=True,
    )

    try:
        while True:
            raw = await websocket.receive_text()
            try:
                message = json.loads(raw)
            except (ValueError, TypeError):
                message = {"type": "message", "data": raw}

            msg_type = message.get("type")

            if msg_type == "ping":
                await manager.send_personal(websocket, {"type": "pong"})
            elif msg_type == "subscribe":
                channels = message.get("channels")
                if isinstance(channels, list):
                    await manager.update_meta(websocket, {"channels": channels})
                    await manager.send_personal(websocket, {"type": "subscribed", "channels": channels})
            elif msg_type == "broadcast":
                current = manager.get_meta(websocket)
                if current.get("is_staff"):
                    await manager.broadcast(
                        restaurant_id,
                        {
                            "type": message.get("event", "ops"),
                            "channel": message.get("channel"),
                            "data": message.get("data") or {},
                            "from": current.get("name"),
                        },
                        require_staff=False,
                    )
            else:
                await manager.send_personal(websocket, {"type": "ack", "echo": msg_type})
    except WebSocketDisconnect:
        pass
    except Exception as exc:  # pragma: no cover - defensive
        logger.debug("WS error for restaurant %s: %s", restaurant_id, exc)
    finally:
        remaining = await manager.disconnect(websocket, restaurant_id)
        await manager.broadcast(
            restaurant_id,
            {
                "type": "presence",
                "data": {"online": remaining, "staff_online": manager.online_count(restaurant_id, staff_only=True)},
            },
            require_staff=True,
        )
