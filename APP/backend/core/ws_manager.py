"""Realtime connection manager for `/ws/{restaurant_id}`.

Rooms are keyed by `restaurant_id`. Each socket carries lightweight metadata
(role, is_staff, name, subscribed channels) so the server can target broadcasts
at staff only, a specific channel, or a set of roles.
"""

import asyncio
import logging
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, Optional, Set

from fastapi import WebSocket

logger = logging.getLogger(__name__)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class ConnectionManager:
    def __init__(self) -> None:
        self._rooms: Dict[str, Set[WebSocket]] = defaultdict(set)
        self._meta: Dict[WebSocket, Dict[str, Any]] = {}
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket, restaurant_id: str, meta: Optional[Dict[str, Any]] = None) -> int:
        await websocket.accept()
        async with self._lock:
            self._rooms[restaurant_id].add(websocket)
            self._meta[websocket] = dict(meta or {})
        return len(self._rooms[restaurant_id])

    async def disconnect(self, websocket: WebSocket, restaurant_id: str) -> int:
        async with self._lock:
            room = self._rooms.get(restaurant_id)
            if room:
                room.discard(websocket)
                if not room:
                    self._rooms.pop(restaurant_id, None)
            self._meta.pop(websocket, None)
        return self.online_count(restaurant_id)

    async def update_meta(self, websocket: WebSocket, updates: Dict[str, Any]) -> None:
        async with self._lock:
            if websocket in self._meta:
                self._meta[websocket].update(updates)

    def get_meta(self, websocket: WebSocket) -> Dict[str, Any]:
        return self._meta.get(websocket, {})

    def online_count(self, restaurant_id: str, staff_only: bool = False) -> int:
        if not staff_only:
            return len(self._rooms.get(restaurant_id, ()))
        return sum(1 for ws in self._rooms.get(restaurant_id, ()) if self._meta.get(ws, {}).get("is_staff"))

    async def send_personal(self, websocket: WebSocket, message: Dict[str, Any]) -> bool:
        try:
            await websocket.send_json(message)
            return True
        except Exception:
            return False

    async def broadcast(
        self,
        restaurant_id: str,
        message: Dict[str, Any],
        *,
        channel: Optional[str] = None,
        roles: Optional[Iterable[str]] = None,
        require_staff: bool = False,
    ) -> int:
        """Fan out `message` to matching sockets; returns delivery count."""
        target_roles = set(roles) if roles else None
        envelope = dict(message)
        envelope.setdefault("ts", _now_iso())

        delivered = 0
        stale: Set[WebSocket] = set()
        for websocket in list(self._rooms.get(restaurant_id, ())):
            meta = self._meta.get(websocket, {})
            if require_staff and not meta.get("is_staff"):
                continue
            if target_roles is not None and meta.get("role") not in target_roles:
                continue
            if channel:
                meta_channels = meta.get("channels")
                if meta_channels and channel not in meta_channels:
                    continue
            try:
                await websocket.send_json(envelope)
                delivered += 1
            except Exception:
                stale.add(websocket)

        for websocket in stale:
            await self.disconnect(websocket, restaurant_id)

        return delivered


manager = ConnectionManager()


async def emit(
    restaurant_id: str,
    event_type: str,
    data: Optional[Dict[str, Any]] = None,
    *,
    channel: Optional[str] = None,
    roles: Optional[Iterable[str]] = None,
    require_staff: bool = False,
) -> int:
    """Convenience helper used by routers/services to push a realtime event."""
    return await manager.broadcast(
        restaurant_id,
        {"type": event_type, "channel": channel, "data": data or {}},
        channel=channel,
        roles=roles,
        require_staff=require_staff,
    )
