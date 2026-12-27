"""Lightweight in-process scheduler (no paid SaaS / broker needed).

Runs the v2 maintenance sweeps every 60 seconds:
  * release expired 4-minute holds and free their tables
  * auto-release confirmed bookings that never showed within the grace period

The loop is started from `server.py`'s lifespan and cancelled on shutdown. Any
future sweep (e.g. service-call escalation) can be registered in `SWEEPS`.
"""

import asyncio
import logging
from typing import Any, Awaitable, Callable, Dict, List

from core import db as db_module

from .booking_service import release_expired_holds, release_no_shows
from .service_call_service import escalate_pending_calls

logger = logging.getLogger(__name__)

INTERVAL_SECONDS = 60


async def _sweep_holds(db: Any) -> Dict[str, int]:
    return {"holds_released": await release_expired_holds(db)}


async def _sweep_no_shows(db: Any) -> Dict[str, int]:
    return {"no_shows_released": await release_no_shows(db)}


async def _sweep_service_calls(db: Any) -> Dict[str, int]:
    return {"service_calls_escalated": await escalate_pending_calls(db)}


# name -> coroutine
SWEEPS: List[Callable[[Any], Awaitable[Dict[str, int]]]] = [
    _sweep_holds,
    _sweep_no_shows,
    _sweep_service_calls,
]


async def run_maintenance_once() -> Dict[str, int]:
    """Run every registered sweep exactly once. Never raises."""
    if not db_module.db_available():
        return {}
    db = db_module.get_db()
    totals: Dict[str, int] = {}
    for sweep in SWEEPS:
        try:
            result = await sweep(db)
            for key, value in (result or {}).items():
                totals[key] = totals.get(key, 0) + int(value)
        except Exception as exc:  # pragma: no cover - defensive
            logger.error("Maintenance sweep %s failed: %s", getattr(sweep, "__name__", sweep), exc)
    return totals


async def maintenance_loop(stop_event: asyncio.Event) -> None:
    """Periodic maintenance loop; exits promptly when `stop_event` is set."""
    logger.info("DishLook v2 maintenance loop started (every %ss)", INTERVAL_SECONDS)
    while not stop_event.is_set():
        try:
            await run_maintenance_once()
        except Exception as exc:  # pragma: no cover
            logger.error("Maintenance loop iteration failed: %s", exc)
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=INTERVAL_SECONDS)
        except asyncio.TimeoutError:
            continue
    logger.info("DishLook v2 maintenance loop stopped")
