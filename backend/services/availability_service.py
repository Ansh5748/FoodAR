"""Slot & table availability for the customer booking flow.

Availability is derived from real MongoDB `tables`, `bookings`, and unexpired
`holds` using overlapping time-window checks (never dummy/static fallbacks).
Supports single tables AND combinable tables for larger parties. If a
restaurant has a published 3D scene but zero documents in `db.tables`, tables
are automatically synced from the active scene so booking slots never falsely
show "Full".
"""

import logging
from datetime import date as date_cls, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Set, Tuple

from core.utils import as_int, ensure_utc, new_id, utcnow
from core.ws_manager import emit

from .booking_service import (
    ACTIVE_STATUSES,
    HOLD_STATUS,
    _parse_hhmm,
    merged_settings,
    restaurant_local,
)

logger = logging.getLogger(__name__)


def _parse_date(value: Optional[str], tz_offset_minutes: int) -> date_cls:
    if value:
        try:
            return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()
        except ValueError:
            pass
    return restaurant_local(datetime.now(timezone.utc), tz_offset_minutes).date()


async def ensure_tables_synced_from_active_scene(db: Any, restaurant_id: str) -> int:
    """Ensure `db.tables` is populated when a restaurant has an active 3D scene.

    Returns the number of tables inserted (0 if tables already existed or no
    active scene exists).
    """
    existing_count = await db.tables.count_documents({"restaurant_id": restaurant_id})
    if existing_count > 0:
        return 0

    scene_doc = await db.scenes.find_one({"restaurant_id": restaurant_id, "active_for_guests": True})
    if not scene_doc:
        scene_doc = await db.scenes.find_one({"restaurant_id": restaurant_id}, sort=[("updated_at", -1)])
    if not scene_doc:
        return 0

    graph = scene_doc.get("scene") or {}
    scene_tables = graph.get("tables") or []
    if not scene_tables:
        return 0

    return await sync_scene_tables(db, restaurant_id, scene_tables, floor_id=f"scene:{scene_doc.get('slot', 'slot_1')}")


async def sync_scene_tables(
    db: Any,
    restaurant_id: str,
    scene_tables: List[Dict[str, Any]],
    *,
    floor_id: str = "scene:slot_1",
) -> int:
    """Upsert `db.tables` records from a 3D scene graph's `tables` array.

    Preserves live statuses and `current_booking_id` on existing tables, and
    never deletes tables that carry active bookings.
    """
    now = utcnow()
    existing = await db.tables.find({"restaurant_id": restaurant_id}).to_list(1000)
    by_scene_id = {t.get("scene_table_id"): t for t in existing if t.get("scene_table_id")}
    by_label = {str(t.get("label")): t for t in existing if t.get("label")}

    inserted = 0
    for idx, st in enumerate(scene_tables):
        st_id = st.get("id") or f"tbl_{idx + 1:03d}"
        label = str(st.get("label") or f"T{idx + 1}")
        max_seats = max(1, as_int(st.get("max_seats") or st.get("seats"), 4))
        min_seats = max(1, as_int(st.get("min_seats"), max(1, min(max_seats, max_seats - 2))))
        pos = st.get("position") or {"x": 0.0, "y": 0.0, "z": 0.0}
        rot = st.get("rotation") or {"x": 0.0, "y": 0.0, "z": 0.0}
        perks: List[str] = list(st.get("perks") or [])
        if st.get("is_vip") and "VIP" not in perks:
            perks.append("VIP")
        if st.get("is_window") and "Window view" not in perks:
            perks.append("Window view")
        if st.get("is_outdoor") and "Outdoor" not in perks:
            perks.append("Outdoor")

        match = by_scene_id.get(st_id) or by_label.get(label)
        if match:
            await db.tables.update_one(
                {"id": match["id"]},
                {
                    "$set": {
                        "scene_table_id": st_id,
                        "label": label,
                        "zone": st.get("zone") or match.get("zone") or "Main Hall",
                        "floor_level": as_int(st.get("floor_level"), 0),
                        "shape": st.get("shape") or match.get("shape") or "round",
                        "min_seats": min_seats,
                        "max_seats": max_seats,
                        "perks": perks or match.get("perks") or [],
                        "position": pos,
                        "rotation": rot,
                        "combinable_with": st.get("combinable_with") or match.get("combinable_with") or [],
                        "updated_at": now,
                    }
                },
            )
        else:
            doc = {
                "id": new_id(),
                "restaurant_id": restaurant_id,
                "floor_id": floor_id,
                "floor_level": as_int(st.get("floor_level"), 0),
                "scene_table_id": st_id,
                "label": label,
                "zone": st.get("zone") or "Main Hall",
                "tags": list(st.get("tags") or []),
                "shape": st.get("shape") or "round",
                "min_seats": min_seats,
                "max_seats": max_seats,
                "combinable_with": list(st.get("combinable_with") or []),
                "perks": perks,
                "position": pos,
                "rotation": rot,
                "scale": {"x": 1.0, "y": 1.0, "z": 1.0},
                "status": "free",
                "maintenance": False,
                "merged_into": None,
                "qr_code_id": None,
                "current_booking_id": None,
                "created_at": now,
                "updated_at": now,
            }
            await db.tables.insert_one(doc)
            inserted += 1
    return inserted


async def fetch_active_tables(
    db: Any,
    restaurant_id: str,
    *,
    zone: Optional[str] = None,
    floor_id: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """All bookable active tables for a restaurant (ignores party size & time)."""
    query: Dict[str, Any] = {
        "restaurant_id": restaurant_id,
        "maintenance": {"$ne": True},
        "status": {"$ne": "blocked"},
        "merged_into": None,
    }
    if zone:
        query["zone"] = zone
    if floor_id:
        query["floor_id"] = floor_id
    return await db.tables.find(query).sort("label", 1).to_list(1000)


async def fetch_candidate_tables(
    db: Any,
    restaurant_id: str,
    *,
    party_size: int,
    zone: Optional[str] = None,
    floor_id: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Tables that could host `party_size` guests singly (ignores time)."""
    await ensure_tables_synced_from_active_scene(db, restaurant_id)
    all_tables = await fetch_active_tables(db, restaurant_id, zone=zone, floor_id=floor_id)
    need = as_int(party_size, 2)
    return [t for t in all_tables if as_int(t.get("max_seats"), 4) >= need]


def table_summary(table: Dict[str, Any], *, combined_with: Optional[List[str]] = None) -> Dict[str, Any]:
    out = {
        "table_id": table.get("id"),
        "scene_table_id": table.get("scene_table_id"),
        "label": table.get("label"),
        "zone": table.get("zone"),
        "floor_id": table.get("floor_id"),
        "floor_level": as_int(table.get("floor_level"), 0),
        "shape": table.get("shape"),
        "min_seats": table.get("min_seats"),
        "max_seats": table.get("max_seats"),
        "perks": table.get("perks") or [],
        "tags": table.get("tags") or [],
        "position": table.get("position"),
        "rotation": table.get("rotation"),
    }
    if combined_with:
        out["combined_with"] = combined_with
        out["is_combinable"] = True
    return out


def _find_combinable_pairs(
    free_tables: List[Dict[str, Any]],
    party_size: int,
) -> List[Tuple[Dict[str, Any], Dict[str, Any]]]:
    """Find disjoint pairs of free tables that combine to seat `party_size`."""
    if len(free_tables) < 2:
        return []
    pairs: List[Tuple[Dict[str, Any], Dict[str, Any]]] = []
    used: Set[str] = set()
    by_id = {t["id"]: t for t in free_tables}

    # 1. Explicit `combinable_with` links first.
    for t in free_tables:
        if t["id"] in used:
            continue
        for partner_id in (t.get("combinable_with") or []):
            partner = by_id.get(partner_id)
            if not partner or partner["id"] in used or partner["id"] == t["id"]:
                continue
            if as_int(t.get("max_seats"), 4) + as_int(partner.get("max_seats"), 4) >= party_size:
                pairs.append((t, partner))
                used.add(t["id"])
                used.add(partner["id"])
                break

    # 2. Fallback: pair two free tables in the same zone/floor.
    remaining = [t for t in free_tables if t["id"] not in used]
    remaining.sort(key=lambda t: (t.get("zone") or "", as_int(t.get("floor_level"), 0), as_int(t.get("max_seats"), 4)))
    for i, a in enumerate(remaining):
        if a["id"] in used:
            continue
        for b in remaining[i + 1 :]:
            if b["id"] in used:
                continue
            same_zone = (a.get("zone") or "") == (b.get("zone") or "")
            same_floor = as_int(a.get("floor_level"), 0) == as_int(b.get("floor_level"), 0)
            if not (same_zone and same_floor):
                continue
            if as_int(a.get("max_seats"), 4) + as_int(b.get("max_seats"), 4) >= party_size:
                pairs.append((a, b))
                used.add(a["id"])
                used.add(b["id"])
                break
    return pairs


def _slot_label(count: int) -> str:
    if count <= 0:
        return "Full"
    if count <= 2:
        return f"{count} left"
    return f"{count} tables free"


async def get_availability(
    db: Any,
    restaurant: Dict[str, Any],
    *,
    date: Optional[str] = None,
    party_size: int = 2,
    zone: Optional[str] = None,
    floor_id: Optional[str] = None,
) -> Dict[str, Any]:
    await ensure_tables_synced_from_active_scene(db, restaurant["id"])

    settings = merged_settings(restaurant)
    tz_off = settings["tz_offset_minutes"]
    day = _parse_date(date, tz_off)
    need = max(1, as_int(party_size, 2))

    open_h, open_m = _parse_hhmm(settings["open_time"], "10:00")
    close_h, close_m = _parse_hhmm(settings["close_time"], "22:00")
    tz = timezone(timedelta(minutes=tz_off))

    duration = max(15, settings["slot_duration_minutes"])
    step = max(15, settings["step_minutes"])

    day_open_local = datetime(day.year, day.month, day.day, open_h, open_m, tzinfo=tz)
    day_close_local = datetime(day.year, day.month, day.day, close_h, close_m, tzinfo=tz)
    if day_close_local <= day_open_local:
        day_close_local += timedelta(days=1)

    # Generate slots from opening_time to closing_time - avg_booking_duration_mins.
    last_seating_offset = max(duration, as_int(settings.get("last_seating_offset_minutes"), duration))
    last_seating_local = day_close_local - timedelta(minutes=last_seating_offset)
    if last_seating_local < day_open_local:
        last_seating_local = day_open_local

    slot_locals: List[datetime] = []
    cursor_local = day_open_local
    while cursor_local <= last_seating_local:
        slot_locals.append(cursor_local)
        cursor_local += timedelta(minutes=step)

    day_open_utc = day_open_local.astimezone(timezone.utc)
    day_end_utc = day_close_local.astimezone(timezone.utc)

    all_tables = await fetch_active_tables(db, restaurant["id"], zone=zone, floor_id=floor_id)
    single_candidates = [t for t in all_tables if as_int(t.get("max_seats"), 4) >= need]
    all_table_ids = [t["id"] for t in all_tables]

    now = datetime.now(timezone.utc)
    raw_bookings = (
        await db.bookings.find(
            {
                "restaurant_id": restaurant["id"],
                "table_id": {"$in": all_table_ids},
                "status": {"$in": list(ACTIVE_STATUSES)},
                "slot_start": {"$lt": day_end_utc},
                "slot_end": {"$gt": day_open_utc},
            }
        ).to_list(5000)
        if all_table_ids
        else []
    )

    # Pre-parse booking intervals and skip expired holds.
    active_intervals: List[Tuple[str, datetime, datetime, str, int]] = []
    for b in raw_bookings:
        if b.get("status") == HOLD_STATUS:
            exp = ensure_utc(b.get("hold_expires_at"))
            if exp and exp <= now:
                continue
        b_start = ensure_utc(b.get("slot_start"))
        b_end = ensure_utc(b.get("slot_end"))
        if not isinstance(b_start, datetime) or not isinstance(b_end, datetime):
            continue
        active_intervals.append(
            (b["table_id"], b_start, b_end, str(b.get("status") or ""), as_int(b.get("party_size"), 0))
        )

    total_seats = sum(as_int(t.get("max_seats"), 0) for t in all_tables)
    slots: List[Dict[str, Any]] = []

    for slot_local in slot_locals:
        grid_start = slot_local.astimezone(timezone.utc)
        grid_end = grid_start + timedelta(minutes=duration)

        busy_ids: Set[str] = set()
        seated_guests = 0
        for tid, b_start, b_end, status, psize in active_intervals:
            if b_start < grid_end and b_end > grid_start:
                busy_ids.add(tid)
                if status in ("confirmed", "seated"):
                    seated_guests += psize

        free_all = [t for t in all_tables if t["id"] not in busy_ids]
        free_single = [t for t in single_candidates if t["id"] not in busy_ids]
        free_tables = [table_summary(t) for t in free_single]

        # Combinable tables (used when single tables can't fit party_size or as bonus options)
        combinable_pairs = _find_combinable_pairs(free_all, need) if len(free_single) == 0 else []
        combinable_summaries = [
            table_summary(
                {**a, "max_seats": as_int(a.get("max_seats"), 4) + as_int(b.get("max_seats"), 4)},
                combined_with=[b["id"]],
            )
            for a, b in combinable_pairs
        ]

        available_count = len(free_tables) + len(combinable_summaries)
        combined_list = free_tables + combinable_summaries
        status_key = "full" if available_count == 0 else ("limited" if available_count <= 2 else "available")

        slots.append(
            {
                "start": grid_start.isoformat(),
                "end": grid_end.isoformat(),
                "label": slot_local.strftime("%H:%M"),
                "is_past": grid_start < now,
                "available_count": available_count,
                "single_available_count": len(free_tables),
                "combinable_available_count": len(combinable_summaries),
                "available_tables": combined_list,
                "status": status_key,
                "status_label": _slot_label(available_count),
                "seated_guests": seated_guests,
                "seats_total": total_seats,
                "occupancy_pct": round(seated_guests / total_seats * 100, 1) if total_seats else 0.0,
            }
        )

    zones = sorted({t.get("zone") for t in all_tables if t.get("zone")})
    perks = sorted({p for t in all_tables for p in (t.get("perks") or [])})
    next_free_slots = [s["label"] for s in slots if not s["is_past"] and s["available_count"] > 0][:6]

    return {
        "restaurant_id": restaurant["id"],
        "date": day.isoformat(),
        "party_size": need,
        "zone": zone,
        "floor_id": floor_id,
        "tz_offset_minutes": tz_off,
        "open_time": settings["open_time"],
        "close_time": settings["close_time"],
        "slot_duration_minutes": duration,
        "step_minutes": step,
        "table_count": len(all_tables),
        "eligible_table_count": len(single_candidates),
        "zones": zones,
        "perks": perks,
        "next_free_slots": next_free_slots,
        "slots": slots,
    }


async def get_floor_view(
    db: Any,
    restaurant: Dict[str, Any],
    *,
    floor_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Public, read-only 3D floor snapshot: layout objects + live table statuses."""
    settings = merged_settings(restaurant)
    query: Dict[str, Any] = {"restaurant_id": restaurant["id"]}
    if floor_id:
        query["id"] = floor_id

    floors = await db.floors.find(query).sort("level", 1).to_list(20)
    tables = await db.tables.find({"restaurant_id": restaurant["id"]}).to_list(2000)
    tables_by_id = {t["id"]: t for t in tables}

    payload_floors = []
    for floor in floors:
        objects = []
        for obj in floor.get("objects") or []:
            item = dict(obj)
            table = tables_by_id.get(item.get("table_id")) if item.get("table_id") else None
            if table:
                item["status"] = table.get("status")
                item["maintenance"] = table.get("maintenance", False)
                item["min_seats"] = table.get("min_seats")
                item["max_seats"] = table.get("max_seats")
                item["perks"] = table.get("perks") or []
            objects.append(item)
        payload_floors.append(
            {
                "id": floor.get("id"),
                "name": floor.get("name"),
                "level": floor.get("level"),
                "zones": floor.get("zones") or [],
                "grid_size": floor.get("grid_size"),
                "lighting": floor.get("lighting") or {"mode": "day"},
                "background_color": floor.get("background_color"),
                "objects": objects,
            }
        )

    return {
        "restaurant_id": restaurant["id"],
        "currency_symbol": settings["currency_symbol"],
        "tz_offset_minutes": settings["tz_offset_minutes"],
        "floors": payload_floors,
        "table_count": len(tables),
    }


async def broadcast_table_status(db: Any, restaurant_id: str, table_id: str, status: str) -> int:
    """Push a table status change to every connected floor/booking client."""
    return await emit(restaurant_id, "table.status", {"table_id": table_id, "status": status}, channel="floor")
