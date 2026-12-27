"""2-slot 3D scene persistence for DishLook v2.

At most two scenes per restaurant; exactly one may carry
`active_for_guests=True`. Deleting the active slot promotes the remaining slot
(safe fallback) so the guest walkthrough always has something to load.
"""

import logging
from typing import Any, Dict, List, Optional

from fastapi import HTTPException

from core.utils import new_id, utcnow
from models.scene import SCENE_SLOTS, normalize_slot

from .scene_templates import TEMPLATE_BY_ID, build_scene, normalize_params

logger = logging.getLogger(__name__)

# Template used to auto-seed a brand-new restaurant so the Floor Builder always
# has a scene to render (zero-setup editing) instead of an empty canvas.
DEFAULT_TEMPLATE_ID = "classic_dining_hall"


async def _raw_scenes(db: Any, restaurant_id: str) -> List[Dict[str, Any]]:
    return await db.scenes.find({"restaurant_id": restaurant_id}).sort("slot", 1).to_list(8)


async def list_slots(db: Any, restaurant_id: str) -> List[Dict[str, Any]]:
    """Always return exactly the two slots, flagged empty when unused."""
    existing = {s["slot"]: s for s in await _raw_scenes(db, restaurant_id)}
    out: List[Dict[str, Any]] = []
    for slot in SCENE_SLOTS:
        scene = existing.get(slot)
        if scene:
            out.append(scene)
        else:
            out.append({"restaurant_id": restaurant_id, "slot": slot, "empty": True, "active_for_guests": False})
    return out


async def _has_active(db: Any, restaurant_id: str) -> bool:
    doc = await db.scenes.find_one({"restaurant_id": restaurant_id, "active_for_guests": True})
    return bool(doc)


async def first_free_slot(db: Any, restaurant_id: str) -> str:
    used = {s["slot"] for s in await _raw_scenes(db, restaurant_id)}
    for slot in SCENE_SLOTS:
        if slot not in used:
            return slot
    raise HTTPException(status_code=409, detail="Both 3D scene slots are full. Delete one first.")


async def save_scene(
    db: Any,
    restaurant_id: str,
    *,
    template_id: str,
    params: Optional[Dict[str, Any]] = None,
    name: Optional[str] = None,
    slot: Optional[str] = None,
    mark_active: bool = False,
) -> Dict[str, Any]:
    """Generate a scene from a template and persist it into a slot."""
    template = TEMPLATE_BY_ID.get(template_id)
    if not template:
        raise HTTPException(status_code=400, detail=f"Unknown template: {template_id}")
    # Normalise cosmetic spellings ("1", "slot-1", …) before validating.
    if slot is not None and normalize_slot(slot) is None:
        raise HTTPException(status_code=400, detail=f"Invalid slot: {slot}")
    slot = normalize_slot(slot) or await first_free_slot(db, restaurant_id)

    scene = build_scene(template_id, params, name=name)
    now = utcnow()
    existing = await db.scenes.find_one({"restaurant_id": restaurant_id, "slot": slot})

    doc: Dict[str, Any] = {
        "restaurant_id": restaurant_id,
        "slot": slot,
        "template_id": template_id,
        "params": normalize_params(template, params),
        "name": scene["name"],
        "scene": scene,
        "updated_at": now,
    }
    if existing:
        doc["id"] = existing["id"]
        doc["created_at"] = existing.get("created_at", now)
        doc["active_for_guests"] = bool(existing.get("active_for_guests"))
        await db.scenes.update_one({"restaurant_id": restaurant_id, "slot": slot}, {"$set": doc})
    else:
        doc["id"] = new_id()
        doc["created_at"] = now
        doc["active_for_guests"] = False
        await db.scenes.insert_one(dict(doc))

    # First scene ever, or explicit request -> make it the guest-facing one.
    if mark_active or not await _has_active(db, restaurant_id):
        await activate_slot(db, restaurant_id, slot)
        doc["active_for_guests"] = True
    elif doc.get("active_for_guests"):
        from .availability_service import sync_scene_tables
        await sync_scene_tables(db, restaurant_id, scene.get("tables") or [], floor_id=f"scene:{slot}")
    return doc


async def activate_slot(db: Any, restaurant_id: str, slot: str) -> Dict[str, Any]:
    scene = await db.scenes.find_one({"restaurant_id": restaurant_id, "slot": slot})
    if not scene:
        raise HTTPException(status_code=404, detail="Scene slot is empty")
    now = utcnow()
    await db.scenes.update_many(
        {"restaurant_id": restaurant_id},
        {"$set": {"active_for_guests": False, "updated_at": now}},
    )
    await db.scenes.update_one(
        {"restaurant_id": restaurant_id, "slot": slot},
        {"$set": {"active_for_guests": True, "updated_at": now}},
    )
    scene["active_for_guests"] = True
    from .availability_service import sync_scene_tables
    scene_tables = (scene.get("scene") or {}).get("tables") or []
    if scene_tables:
        await sync_scene_tables(db, restaurant_id, scene_tables, floor_id=f"scene:{slot}")
    return scene


async def delete_slot(db: Any, restaurant_id: str, slot: str) -> Dict[str, Any]:
    scene = await db.scenes.find_one({"restaurant_id": restaurant_id, "slot": slot})
    if not scene:
        raise HTTPException(status_code=404, detail="Scene slot is empty")
    was_active = bool(scene.get("active_for_guests"))
    await db.scenes.delete_one({"restaurant_id": restaurant_id, "slot": slot})

    promoted: Optional[str] = None
    if was_active:
        other = await db.scenes.find_one({"restaurant_id": restaurant_id}, sort=[("updated_at", -1)])
        if other:
            await activate_slot(db, restaurant_id, other["slot"])
            promoted = other["slot"]
    return {"deleted": slot, "promoted": promoted}


async def rename_slot(db: Any, restaurant_id: str, slot: str, name: str) -> Dict[str, Any]:
    scene = await db.scenes.find_one({"restaurant_id": restaurant_id, "slot": slot})
    if not scene:
        raise HTTPException(status_code=404, detail="Scene slot is empty")
    await db.scenes.update_one(
        {"restaurant_id": restaurant_id, "slot": slot},
        {"$set": {"name": name, "updated_at": utcnow()}},
    )
    scene["name"] = name
    return scene


async def get_active_scene(db: Any, restaurant_id: str) -> Optional[Dict[str, Any]]:
    scene = await db.scenes.find_one({"restaurant_id": restaurant_id, "active_for_guests": True})
    if scene:
        return scene
    # Safe fallback: newest saved scene if the active slot was deleted.
    return await db.scenes.find_one({"restaurant_id": restaurant_id}, sort=[("updated_at", -1)])


async def ensure_default_scene(db: Any, restaurant_id: str) -> Optional[Dict[str, Any]]:
    """Auto-seed ``slot_1`` from the default template when a restaurant has no scene.

    Guarantees the Floor Builder (and the guest walkthrough) always has an active
    3D model to render, so editing/Preview starts with zero setup and a fresh
    restaurant never shows an empty canvas.
    """
    existing = await db.scenes.find_one({"restaurant_id": restaurant_id})
    if existing:
        return existing
    template_id = DEFAULT_TEMPLATE_ID if DEFAULT_TEMPLATE_ID in TEMPLATE_BY_ID else next(iter(TEMPLATE_BY_ID), None)
    if not template_id:
        return None
    logger.info("Auto-seeding default 3D scene for restaurant %s", restaurant_id)
    return await save_scene(
        db,
        restaurant_id,
        template_id=template_id,
        name="Default Layout",
        slot="slot_1",
        mark_active=True,
    )


async def duplicate_slot(db: Any, restaurant_id: str, slot: str) -> Dict[str, Any]:
    """Copy one slot's saved scene into the other slot (overwriting it).

    Powers the Floor Builder's 1-click "Duplicate" action without re-generating
    from a template, so any manual edits are preserved verbatim.
    """
    src = await db.scenes.find_one({"restaurant_id": restaurant_id, "slot": slot})
    if not src:
        raise HTTPException(status_code=404, detail="Scene slot is empty")
    target = next((s for s in SCENE_SLOTS if s != slot), None)
    if not target:
        raise HTTPException(status_code=400, detail="No other slot to duplicate into")
    now = utcnow()
    existing = await db.scenes.find_one({"restaurant_id": restaurant_id, "slot": target})
    doc: Dict[str, Any] = {
        "restaurant_id": restaurant_id,
        "slot": target,
        "template_id": src.get("template_id"),
        "params": src.get("params") or {},
        "name": f"{src.get('name') or 'Scene'} (copy)",
        "scene": src.get("scene"),
        "updated_at": now,
        "active_for_guests": bool(existing.get("active_for_guests")) if existing else False,
    }
    if existing:
        doc["id"] = existing["id"]
        doc["created_at"] = existing.get("created_at", now)
        await db.scenes.update_one({"restaurant_id": restaurant_id, "slot": target}, {"$set": doc})
    else:
        doc["id"] = new_id()
        doc["created_at"] = now
        await db.scenes.insert_one(dict(doc))
    return doc


async def reset_slot(db: Any, restaurant_id: str, slot: str) -> Dict[str, Any]:
    """Re-generate a slot from its stored template + params (discard manual edits)."""
    src = await db.scenes.find_one({"restaurant_id": restaurant_id, "slot": slot})
    if not src:
        raise HTTPException(status_code=404, detail="Scene slot is empty")
    template_id = src.get("template_id")
    if template_id not in TEMPLATE_BY_ID:
        raise HTTPException(status_code=400, detail=f"Unknown template: {template_id}")
    return await save_scene(
        db,
        restaurant_id,
        template_id=template_id,
        params=src.get("params") or {},
        name=src.get("name"),
        slot=slot,
        mark_active=bool(src.get("active_for_guests")),
    )


def slot_summary(scene: Dict[str, Any]) -> Dict[str, Any]:
    if scene.get("empty"):
        return {"slot": scene["slot"], "empty": True, "active_for_guests": False}
    return {
        "slot": scene["slot"],
        "empty": False,
        "name": scene.get("name"),
        "template_id": scene.get("template_id"),
        "params": scene.get("params"),
        "active_for_guests": bool(scene.get("active_for_guests")),
        "category": (scene.get("scene") or {}).get("category"),
        "updated_at": scene.get("updated_at"),
    }


async def scenes_summary(db: Any, restaurant_id: str) -> Dict[str, Any]:
    # Auto-seed a default active scene the first time an owner opens the builder.
    await ensure_default_scene(db, restaurant_id)
    slots = await list_slots(db, restaurant_id)
    active = next((s for s in slots if not s.get("empty") and s.get("active_for_guests")), None)
    return {
        "slots": [slot_summary(s) for s in slots],
        "active_slot": active["slot"] if active else None,
    }
