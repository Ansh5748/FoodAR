"""2-slot 3D scene manager + parametric template / prop catalog APIs.

Owners/editors (`edit_3d_floor`) generate scenes from 58 parametric templates
into up to two slots and mark exactly one `active_for_guests`. Guests load the
active scene anonymously via the public endpoint.
"""

import logging
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException

from core.audit import log_action
from core.deps import (
    assert_restaurant_access,
    get_db,
    require_any_permission,
    require_permission,
)
from core.permissions import (
    EDIT_3D_FLOOR,
    MANAGE_BOOKINGS,
    VIEW_ANALYTICS,
    VIEW_ORDERS,
)
from core.props import catalog_meta, scene_prop_catalog
from core.utils import serialize_doc
from core.ws_manager import emit
from models.scene import SCENE_SLOTS, SceneActivate, SceneRename, SceneSave, normalize_slot
from services.scene_service import (
    activate_slot,
    delete_slot,
    duplicate_slot,
    get_active_scene,
    list_slots,
    rename_slot,
    reset_slot,
    save_scene,
    scenes_summary,
    slot_summary,
)
from services.scene_templates import normalize_params, template_catalog

logger = logging.getLogger(__name__)

router = APIRouter(tags=["scenes"])

READ_PERMS = (VIEW_ORDERS, VIEW_ANALYTICS, MANAGE_BOOKINGS, EDIT_3D_FLOOR)


def _require_slot(slot: str) -> str:
    """Canonicalise a path slot, raising the familiar 400 on garbage input."""
    canonical = normalize_slot(slot)
    if canonical is None:
        raise HTTPException(status_code=400, detail=f"Invalid slot: {slot}")
    return canonical


def _with_catalog(scene_graph: Dict[str, Any]) -> Dict[str, Any]:
    """Attach the prop recipes (`catalog`) referenced by a scene graph."""
    if not scene_graph:
        return scene_graph
    ids = [p.get("prop_id") for p in scene_graph.get("props", [])]
    ids += [n.get("prop_id") for n in scene_graph.get("npcs", [])]
    ids += [s.get("prop_id") for s in scene_graph.get("stairs", []) if s.get("prop_id")]
    if scene_graph.get("reception", {}).get("prop_id"):
        ids.append(scene_graph["reception"]["prop_id"])
    if scene_graph.get("elevator", {}) and scene_graph["elevator"].get("prop_id"):
        ids.append(scene_graph["elevator"]["prop_id"])
    # Ensure core hero props are always available for in-world fallback/preview.
    ids += [
        "luxury_reception_desk",
        "glass_staircase_modern",
        "glass_elevator",
        "npc_receptionist",
        "npc_guest_seated",
        "npc_waiter",
    ]
    graph = dict(scene_graph)
    graph["catalog"] = scene_prop_catalog([i for i in ids if i])
    return graph


def _scene_payload(scene: Dict[str, Any]) -> Dict[str, Any]:
    """Serialize a stored scene doc, ensuring its graph carries the catalog."""
    doc = serialize_doc(scene)
    if isinstance(doc.get("scene"), dict):
        doc["scene"] = _with_catalog(doc["scene"])
    return doc


# ---- catalogs (staff) -----------------------------------------------------------
@router.get("/api/v2/scene/templates")
async def scene_templates(
    principal: Dict[str, Any] = Depends(require_any_permission(*READ_PERMS)),
):
    """Parametric template gallery (metadata only, no scene graphs)."""
    return {"templates": template_catalog(), "zone_layouts": _zone_layouts()}


def _zone_layouts():
    from services.scene_templates import ZONE_LAYOUTS

    return ZONE_LAYOUTS


@router.get("/api/v2/scene/props")
async def scene_props(
    include_parts: bool = False,
    principal: Dict[str, Any] = Depends(require_any_permission(*READ_PERMS)),
):
    """Procedural prop catalog (240+ luxury & modern props across 14 groups)."""
    return catalog_meta(include_parts=include_parts)


# ---- per-restaurant scene slots (staff) -----------------------------------------
@router.get("/api/v2/restaurants/{restaurant_id}/scenes")
async def list_scene_slots(
    restaurant_id: str,
    principal: Dict[str, Any] = Depends(require_any_permission(*READ_PERMS)),
    db: Any = Depends(get_db),
):
    await assert_restaurant_access(db, principal, restaurant_id)
    return await scenes_summary(db, restaurant_id)


# NOTE: this static ``/scenes/preview`` route MUST be declared before the dynamic
# ``/scenes/{slot}`` routes below. FastAPI matches routes in declaration order, so
# otherwise "preview" would be captured as a slot value and rejected as an
# "Invalid slot" — the exact bug the Floor Builder's Generate Preview hit.
@router.get("/api/v2/restaurants/{restaurant_id}/scenes/preview")
async def preview_scene(
    restaurant_id: str,
    template_id: str,
    floors: int = 0,
    tables: int = 0,
    seats_per_table: int = 0,
    zone_layout: str = "",
    principal: Dict[str, Any] = Depends(require_any_permission(*READ_PERMS)),
    db: Any = Depends(get_db),
):
    """Owner 'Preview as Guest': build an unsaved scene for a template + params."""
    await assert_restaurant_access(db, principal, restaurant_id)
    from services.scene_templates import TEMPLATE_BY_ID, build_scene

    if template_id not in TEMPLATE_BY_ID:
        raise HTTPException(status_code=400, detail=f"Unknown template: {template_id}")
    params: Dict[str, Any] = {}
    if floors:
        params["floors"] = floors
    if tables:
        params["tables"] = tables
    if seats_per_table:
        params["seats_per_table"] = seats_per_table
    if zone_layout:
        params["zone_layout"] = zone_layout
    template = TEMPLATE_BY_ID[template_id]
    return {"scene": _with_catalog(build_scene(template_id, params)), "params": normalize_params(template, params)}


@router.get("/api/v2/restaurants/{restaurant_id}/scenes/{slot}")
async def get_scene_slot(
    restaurant_id: str,
    slot: str,
    principal: Dict[str, Any] = Depends(require_any_permission(*READ_PERMS)),
    db: Any = Depends(get_db),
):
    """Full scene graph (with prop catalog) for one saved slot."""
    slot = _require_slot(slot)
    await assert_restaurant_access(db, principal, restaurant_id)
    scene = await db.scenes.find_one({"restaurant_id": restaurant_id, "slot": slot})
    if not scene:
        raise HTTPException(status_code=404, detail="Scene slot is empty")
    return {"scene": _scene_payload(scene), "summary": slot_summary(scene)}


@router.post("/api/v2/restaurants/{restaurant_id}/scenes")
async def create_scene(
    restaurant_id: str,
    payload: SceneSave,
    principal: Dict[str, Any] = Depends(require_permission(EDIT_3D_FLOOR)),
    db: Any = Depends(get_db),
):
    """Generate a scene from a template into a slot (defaults to first free)."""
    await assert_restaurant_access(db, principal, restaurant_id)
    scene = await save_scene(
        db,
        restaurant_id,
        template_id=payload.template_id,
        params=payload.params,
        name=payload.name,
        slot=payload.slot,
        mark_active=payload.mark_active,
    )
    await log_action(
        db,
        restaurant_id,
        "scene.save",
        actor=principal,
        target_type="scene",
        target_id=scene.get("id"),
        details={"slot": scene["slot"], "template_id": payload.template_id, "active": scene.get("active_for_guests")},
    )
    await emit(restaurant_id, "scene.updated", {"slot": scene["slot"], "action": "save"}, channel="scene")
    return {"scene": _scene_payload(scene), "summary": slot_summary(scene)}


@router.post("/api/v2/restaurants/{restaurant_id}/scenes/{slot}/activate")
async def activate_scene_slot(
    restaurant_id: str,
    slot: str,
    principal: Dict[str, Any] = Depends(require_permission(EDIT_3D_FLOOR)),
    db: Any = Depends(get_db),
):
    """Mark one slot `active_for_guests` (deactivates the other)."""
    slot = _require_slot(slot)
    await assert_restaurant_access(db, principal, restaurant_id)
    scene = await activate_slot(db, restaurant_id, slot)
    await log_action(db, restaurant_id, "scene.activate", actor=principal, target_type="scene", target_id=scene.get("id"), details={"slot": slot})
    await emit(restaurant_id, "scene.updated", {"slot": slot, "action": "activate"}, channel="scene")
    return {"scene": _scene_payload(scene), "summary": slot_summary(scene)}


@router.post("/api/v2/restaurants/{restaurant_id}/scenes/{slot}/duplicate")
async def duplicate_scene_slot(
    restaurant_id: str,
    slot: str,
    principal: Dict[str, Any] = Depends(require_permission(EDIT_3D_FLOOR)),
    db: Any = Depends(get_db),
):
    """Copy one slot verbatim into the other slot (Floor Builder 'Duplicate')."""
    slot = _require_slot(slot)
    await assert_restaurant_access(db, principal, restaurant_id)
    scene = await duplicate_slot(db, restaurant_id, slot)
    await log_action(db, restaurant_id, "scene.duplicate", actor=principal, target_type="scene", target_id=scene.get("id"), details={"from": slot, "to": scene["slot"]})
    await emit(restaurant_id, "scene.updated", {"slot": scene["slot"], "action": "duplicate"}, channel="scene")
    return {"scene": _scene_payload(scene), "summary": slot_summary(scene)}


@router.post("/api/v2/restaurants/{restaurant_id}/scenes/{slot}/reset")
async def reset_scene_slot(
    restaurant_id: str,
    slot: str,
    principal: Dict[str, Any] = Depends(require_permission(EDIT_3D_FLOOR)),
    db: Any = Depends(get_db),
):
    """Rebuild a slot from its stored template + params ('Reset to Template')."""
    slot = _require_slot(slot)
    await assert_restaurant_access(db, principal, restaurant_id)
    scene = await reset_slot(db, restaurant_id, slot)
    await log_action(db, restaurant_id, "scene.reset", actor=principal, target_type="scene", target_id=scene.get("id"), details={"slot": slot})
    await emit(restaurant_id, "scene.updated", {"slot": slot, "action": "reset"}, channel="scene")
    return {"scene": _scene_payload(scene), "summary": slot_summary(scene)}


@router.put("/api/v2/restaurants/{restaurant_id}/scenes/{slot}/rename")
async def rename_scene_slot(
    restaurant_id: str,
    slot: str,
    payload: SceneRename,
    principal: Dict[str, Any] = Depends(require_permission(EDIT_3D_FLOOR)),
    db: Any = Depends(get_db),
):
    slot = _require_slot(slot)
    await assert_restaurant_access(db, principal, restaurant_id)
    scene = await rename_slot(db, restaurant_id, slot, payload.name)
    await emit(restaurant_id, "scene.updated", {"slot": slot, "action": "rename"}, channel="scene")
    return {"scene": _scene_payload(scene), "summary": slot_summary(scene)}


@router.put("/api/v2/restaurants/{restaurant_id}/scenes/{slot}/graph")
async def update_scene_graph(
    restaurant_id: str,
    slot: str,
    payload: Dict[str, Any],
    principal: Dict[str, Any] = Depends(require_permission(EDIT_3D_FLOOR)),
    db: Any = Depends(get_db),
):
    """Persist manual edits (placed/moved/rotated/deleted props & tables) into a slot."""
    slot = _require_slot(slot)
    await assert_restaurant_access(db, principal, restaurant_id)
    existing = await db.scenes.find_one({"restaurant_id": restaurant_id, "slot": slot})
    if not existing:
        raise HTTPException(status_code=404, detail="Scene slot is empty")

    incoming = (payload or {}).get("scene") if isinstance(payload, dict) else None
    if not isinstance(incoming, dict):
        raise HTTPException(status_code=400, detail="Missing scene graph payload")

    # Strip resolved catalog before storing to keep Mongo docs lean.
    clean_graph = {k: v for k, v in incoming.items() if k != "catalog"}
    from core.utils import utcnow
    now = utcnow()
    await db.scenes.update_one(
        {"restaurant_id": restaurant_id, "slot": slot},
        {"$set": {"scene": clean_graph, "updated_at": now}},
    )
    existing["scene"] = clean_graph
    existing["updated_at"] = now
    if existing.get("active_for_guests") and clean_graph.get("tables"):
        from services.availability_service import sync_scene_tables
        await sync_scene_tables(db, restaurant_id, clean_graph["tables"], floor_id=f"scene:{slot}")
    await emit(restaurant_id, "scene.updated", {"slot": slot, "action": "graph_update"}, channel="scene")
    return {"scene": _scene_payload(existing), "summary": slot_summary(existing)}


@router.delete("/api/v2/restaurants/{restaurant_id}/scenes/{slot}")
async def delete_scene_slot(
    restaurant_id: str,
    slot: str,
    principal: Dict[str, Any] = Depends(require_permission(EDIT_3D_FLOOR)),
    db: Any = Depends(get_db),
):
    """Delete a slot; if it was active the other slot is auto-promoted."""
    slot = _require_slot(slot)
    await assert_restaurant_access(db, principal, restaurant_id)
    result = await delete_slot(db, restaurant_id, slot)
    await log_action(db, restaurant_id, "scene.delete", actor=principal, target_type="scene", details=result, severity="warning")
    await emit(restaurant_id, "scene.updated", {"slot": slot, "action": "delete", **result}, channel="scene")
    return result


# ---- public ---------------------------------------------------------------------
@router.get("/api/v2/public/restaurants/{restaurant_id}/active-scene")
async def public_active_scene(restaurant_id: str, db: Any = Depends(get_db)):
    """Anonymous read of the restaurant's guest-facing 3D scene."""
    restaurant = await db.restaurants.find_one({"id": restaurant_id})
    if not restaurant:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    scene = await get_active_scene(db, restaurant_id)
    if not scene:
        raise HTTPException(status_code=404, detail="No 3D scene published yet")
    scene_doc = scene.get("scene") or {}
    return {
        "restaurant_id": restaurant_id,
        "restaurant_name": restaurant.get("name"),
        "slot": scene.get("slot"),
        "name": scene.get("name"),
        "template_id": scene.get("template_id"),
        "scene": _with_catalog(scene_doc),
    }
