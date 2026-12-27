"""
dish_composer.py — turn a "dish spec" into ONE unified, genuinely three-dimensional
3D model (a real solid scene, never a flat billboard).

Pipeline
--------
1. Resolve every food in the spec against ``dish_library`` (name -> catalogue entry,
   or a knowledge-based fallback shape when the item is unknown).
2. Lay everything out on the chosen serving surface (plate / bowl / board / slate /
   none) using a packing layout, so a whole dish reads as one object rather than a
   pile of detached pieces.
3. Emit a single ``Sculta-Pipe`` script with all named parts positioned in 3D, run it
   through the Sculpta WASM engine (``sculta_engine``) and export one multi-node
   ``.glb`` scene + a studio preview ``.png``.
4. If the Sculpta engine is unavailable for any reason, fall back to a pure-Python
   (trimesh) composition so a complete model is *always* produced.

Every primitive used here is a closed solid with real volume and a flat base + shaped
top, so the back of each item is a modelled surface — never a mirror of the front.
"""

from __future__ import annotations

import io
import math
import os
import random
import re
import time
import uuid
import zlib
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import dish_library as lib

try:
    import numpy as np
    import trimesh
except Exception:  # pragma: no cover - trimesh is a hard backend dependency
    np = None
    trimesh = None

try:  # procedural albedo / roughness maps (100% open source, ships with Pillow)
    from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps
except Exception:  # pragma: no cover - Pillow is a backend dependency
    Image = ImageChops = ImageDraw = ImageFilter = ImageOps = None  # type: ignore

UPLOADS_DIR = Path(__file__).parent / "uploads"
UPLOADS_DIR.mkdir(exist_ok=True)

# Generic sizes used when a typed-in food is not in the catalogue (built from knowledge).
_GENERIC_SIZE: Dict[str, Tuple[float, ...]] = {
    "slab": (0.095, 0.072, 0.026),
    "blob": (0.052, 0.052, 0.046),
    "dome": (0.085, 0.042),
    "patty": (0.072, 0.016),
    "stick": (0.020, 0.020, 0.082),
    "wedge": (0.072, 0.062, 0.030),
    "disc": (0.050, 0.006),
    "leaf": (0.040, 0.030, 0.006),
    "stack": (0.100, 0.082),
    "bowl_food": (0.092, 0.046),
    "cup": (0.070, 0.092),
    "bowl_vessel": (0.110, 0.060),
}

_TYPE_COLOR: Dict[str, Tuple[float, float, float]] = {
    "meat": (0.60, 0.34, 0.17),
    "seafood": (0.86, 0.60, 0.42),
    "veg": (0.42, 0.58, 0.26),
    "starch": (0.88, 0.68, 0.34),
    "rice": (0.95, 0.93, 0.86),
    "noodle": (0.90, 0.80, 0.56),
    "bread": (0.84, 0.64, 0.38),
    "dairy": (0.95, 0.90, 0.66),
    "fruit": (0.80, 0.30, 0.24),
    "dessert": (0.86, 0.62, 0.46),
    "egg": (0.95, 0.92, 0.82),
    "herb": (0.28, 0.52, 0.24),
    "sauce": (0.72, 0.28, 0.16),
    "drink": (0.80, 0.72, 0.52),
    "condiment": (0.70, 0.34, 0.20),
    "unknown": (0.74, 0.58, 0.40),
}

# Realistic cutlery is roughly half the width of a dinner plate; the raw tableware
# builders are authored small, so extras are uniformly boosted to real size.
_UTENSIL_BOOST = 1.45

# Rough horizontal half-extent (metres) of each tableware piece, for layout spacing.
# Cutlery uses its true half-length (a dinner fork is ~19 cm, a dessert fork ~15 cm); a
# long thin piece does not need a circle as wide as its length, so these stay modest to
# keep the auto-sized wooden base compact while still preventing neighbour collisions.
_UTENSIL_RADIUS: Dict[str, float] = {
    "spoon": 0.080,
    "fork": 0.075,
    "knife": 0.090,
    "chopsticks": 0.130,
    "straw": 0.110,
    "napkin": 0.076,
    "glass": 0.062,
    "ramekin": 0.052,
    "saucer": 0.058,
    "tray": 0.300,
    "plate": 0.155,
    "bowl": 0.125,
    "board": 0.160,
    "slate": 0.150,
}

# Extras that are cutlery (they sit on the plate rim / beside the plate on the base)
# versus the other tableware (glasses, saucers, napkins, ramekins) which arrange around
# the plate exactly like an accompanying drink. Splitting these two lets the layout put
# drinks + tableware on the back arc and cutlery cleanly at the front, never overlapping.
_CUTLERY_KEYS = {"spoon", "fork", "knife", "chopsticks", "straw"}


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


def _slug(name: str) -> str:
    out = "".join(ch if ch.isalnum() else "_" for ch in (name or "").lower())
    out = out.strip("_")
    return out or "item"


def _shape_params(shape: str, size: Tuple[float, ...]) -> Tuple[float, ...]:
    if size:
        return tuple(float(v) for v in size)
    return _GENERIC_SIZE.get(shape, _GENERIC_SIZE["blob"])


def _radius(shape: str, size: Tuple[float, ...]) -> float:
    """Approximate horizontal half-extent of a food solid (metres)."""
    p = _shape_params(shape, size)
    if shape in ("patty", "dome", "bowl_food", "stack", "cup", "bowl_vessel"):
        return max(0.004, p[0] / 2.0)
    if shape == "disc":
        return max(0.004, p[0] / 2.0)
    if shape in ("slab", "stick", "wedge", "leaf", "blob", "nut"):
        return max(0.004, max(p[0], p[1]) / 2.0)
    return max(0.004, (p[0] if p else 0.05) / 2.0)


def _base_height(shape: str, size: Tuple[float, ...]) -> float:
    """Height above its own base of a shaped solid (metres)."""
    p = _shape_params(shape, size)
    if shape in ("slab", "stick", "wedge", "leaf", "blob", "nut"):
        return float(p[2]) if len(p) > 2 else 0.02
    if shape in ("patty", "dome", "bowl_food", "disc", "stack", "cup", "bowl_vessel"):
        return float(p[1]) if len(p) > 1 else 0.02
    return 0.02


def _shade(color: Tuple[float, float, float], factor: float) -> Tuple[float, float, float]:
    """Return ``color`` multiplied by ``factor`` and clamped to 0..1."""
    return tuple(_clamp(float(c) * factor, 0.0, 1.0) for c in color)


def _layer_details(shape: str, size: Tuple[float, ...], color: Tuple[float, float, float],
                   material: str) -> List[Dict[str, Any]]:
    """
    Add a thin, differently-coloured *top layer* to a single-primitive food so it does not
    read as one flat monochrome lump — a glaze/icing on a dessert, a crust on bread.
    Returns extra part dicts (relative offsets) or an empty list.
    """
    if material not in ("dessert", "bread", "dairy"):
        return []
    h = _base_height(shape, size)
    out: List[Dict[str, Any]] = []
    if shape in ("slab", "wedge"):
        out.append({
            "shape": "slab",
            "size": (size[0] * 0.90, size[1] * 0.90, max(h * 0.22, 0.0035)),
            "color": _shade(color, 0.78),
            "dz": h * 0.86,
            "roughness": 0.35,
            "material": "glaze",
        })
    elif shape in ("patty", "disc", "dome", "blob"):
        d = size[0]
        out.append({
            "shape": "disc",
            "size": (d * 0.86, max(h * 0.16, 0.0035)),
            "color": _shade(color, 0.80),
            "dz": h * 0.90,
            "roughness": 0.40,
            "material": "glaze",
        })
    # a small bright dollop/fruit accent on top for desserts
    if material == "dessert" and shape in ("patty", "disc", "dome", "slab", "wedge"):
        out.append({
            "shape": "dollop",
            "size": (size[0] * 0.30, max(size[0] * 0.22, 0.008)),
            "color": (0.94, 0.86, 0.72),
            "dz": h * 0.95,
            "dx": size[0] * 0.10,
            "dy": -size[0] * 0.06,
            "roughness": 0.45,
            "material": "cream",
        })
    return out


# ---------------------------------------------------------------------------
# Resolving spec items -> concrete geometry descriptors
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Free-text name modifiers — the recipe is only the *shape template*; the words the
# user actually typed refine the solids (a "black coffee" must not come out brown, a
# "Veg Sandwich" must not come out with a meat filling).
# ---------------------------------------------------------------------------

_NAME_COLORS: Dict[str, Tuple[float, float, float]] = {
    "black": (0.090, 0.070, 0.065),
    "dark": (0.160, 0.110, 0.080),
    "white": (0.955, 0.950, 0.930),
    "green": (0.320, 0.600, 0.290),
    "red": (0.780, 0.180, 0.140),
    "brown": (0.430, 0.270, 0.150),
    "yellow": (0.890, 0.780, 0.290),
    "orange": (0.920, 0.520, 0.150),
    "pink": (0.900, 0.560, 0.630),
    "purple": (0.490, 0.300, 0.610),
    "golden": (0.870, 0.670, 0.300),
}

_LIQUID_MATERIALS = {
    "coffee", "tea", "liquid", "juice", "soda", "water", "smoothie", "milk", "foam", "syrup",
}
_MEAT_MATERIALS = {
    "meat", "meat_filling", "bacon", "ham", "chicken", "pork", "beef", "sausage", "pepperoni",
}
_VEG_TOKENS = {"veg", "veggie", "veggies", "vegetarian", "vegan", "paneer", "aloo", "masala"}
_NONVEG_TOKENS = {"nonveg", "non", "chicken", "mutton", "egg", "meat", "fish"}

# Rigid / vessel materials must keep exact machined geometry — a mug or glass is not
# hand-formed, so they never receive layered organic variation. Everything else in a
# stacked dish does, so it reads as a real hand-built item instead of CAD blocks.
_RIGID_LAYER_MATERIALS = {
    "porcelain", "stoneware", "terracotta", "glassware", "copper", "gold_rim",
    "ceramic", "metal", "silver", "steel", "oak", "wood",
}
_LAYERED_SHAPES = {"slab", "disc", "stick", "leaf", "shard", "wedge"}


def _organic_layer_variation(parts: List[Dict[str, Any]], seed_text: str) -> List[Dict[str, Any]]:
    """
    Give each *stacked* layer of a multi-part dish a small, deterministic offset,
    rotation and thickness change so the item reads as a hand-built real dish rather
    than neatly stacked blocks. Vessels (cup / bowl) and rigid materials are skipped so
    tableware keeps precise geometry.
    """
    if len(parts) < 2:
        return parts
    rnd = random.Random(abs(zlib.crc32((seed_text or "").encode("utf-8"))) or 7)
    layered = [
        p for p in parts
        if str(p.get("shape")) in _LAYERED_SHAPES
        and str(p.get("material", "")).lower() not in _RIGID_LAYER_MATERIALS
    ]
    if len(layered) < 2:
        return parts
    layered_ids = {id(p) for p in layered}
    out: List[Dict[str, Any]] = []
    for p in parts:
        if id(p) not in layered_ids:
            out.append(p)
            continue
        q = dict(p)
        size = tuple(q.get("size") or ())
        extent = max(size) if size else 0.04
        off = tuple(q.get("offset") or (0.0, 0.0, 0.0))
        ox = float(off[0]) + rnd.uniform(-0.055, 0.055) * extent
        oy = float(off[1]) + rnd.uniform(-0.055, 0.055) * extent
        oz = float(off[2]) + rnd.uniform(-0.10, 0.10) * (size[2] if len(size) > 2 else 0.004)
        q["offset"] = (ox, oy, oz)
        q["rotz"] = float(q.get("rotz") or 0.0) + rnd.uniform(-7.0, 7.0)
        thin = 1 if str(q.get("shape")) == "disc" else 2
        if len(size) > thin:
            s = list(size)
            s[thin] = s[thin] * rnd.uniform(0.82, 1.20)     # uneven, natural thickness
            q["size"] = tuple(s)
        out.append(q)
    return out


def _apply_name_modifiers(parts: List[Dict[str, Any]], raw_name: str) -> List[Dict[str, Any]]:
    """Refine recipe solids so the geometry matches the exact typed name."""
    tokens = re.findall(r"[a-z]+", (raw_name or "").lower())
    if not tokens:
        return parts

    tint: Optional[Tuple[float, float, float]] = None
    for t in tokens:
        if t in _NAME_COLORS:
            tint = _NAME_COLORS[t]
            break

    tset = set(tokens)
    vegan = bool(tset & _VEG_TOKENS) and not bool(tset & _NONVEG_TOKENS)

    out: List[Dict[str, Any]] = []
    for p in parts:
        mat = str(p.get("material", "")).lower()
        if vegan and mat in _MEAT_MATERIALS:
            p = dict(p)
            p["material"] = "veg_filling"
            p["color"] = (0.905, 0.855, 0.660)      # paneer / potato / veg patty
            p["roughness"] = 0.58
        if tint is not None and mat in _LIQUID_MATERIALS:
            if mat == "foam" and tint == _NAME_COLORS["black"]:
                continue                            # a black coffee has no foam cap
            p = dict(p)
            p["color"] = tint
        out.append(p)
    return out


def _resolve_food_parts(item: Dict[str, Any], index: int) -> List[Dict[str, Any]]:
    """
    Resolve one spec food entry into one *or more* placement descriptors.

    A catalogue food that has a detailed multi-part recipe expands into several
    material-accurate parts (bread + filling + lettuce for a sandwich, mug + saucer
    + liquid for a coffee, ...) that share the item's own local origin, so a composed
    dish reads as a real item instead of a single bare primitive. Foods without a
    recipe resolve to a single shape as before.

    The ``label`` is always the user's *exact* typed name, so "Veg Sandwich" stays
    "Veg Sandwich" even though the geometry resolves to the generic ``sandwich`` recipe.
    """
    raw_name = str(item.get("name") or "").strip() or f"Food {index + 1}"
    scale = _clamp(float(item.get("scale") or 1.0), 0.45, 2.0)
    slug = _slug(raw_name)

    resolved = lib.resolve_food(raw_name)

    # ---- catalogue hit: prefer a detailed multi-part recipe when one exists ----
    if resolved is not None:
        key, meta = resolved
        recipe = lib.recipe_parts(key, scale)
        if recipe:
            extent = max(0.02, lib.recipe_extent(key, scale))
            out: List[Dict[str, Any]] = []
            for pi, p in enumerate(recipe):
                expr = None
                maker = p.get("expr")
                if callable(maker):
                    try:
                        expr = maker(scale)
                    except Exception:
                        expr = None
                out.append({
                    "name": f"{slug}_{index}_{pi}",
                    "label": raw_name,
                    "shape": p["shape"],
                    "size": tuple(p.get("size") or ()),
                    "color": tuple(p.get("color", _TYPE_COLOR["unknown"])),
                    "palette": item.get("palette"),
                    "roughness": float(p.get("roughness", 0.6)),
                    "metallic": float(p.get("metallic", 0.0)),
                    "alpha": p.get("alpha"),
                    "transmission": p.get("transmission"),
                    "ior": p.get("ior"),
                    "material": p.get("material", "food"),
                    "radius": extent,
                    "expr": expr,
                    "is_serving": False,
                    "rotz": float(p.get("rotz", 0.0)),
                    "offset": (
                        float(p.get("dx", 0.0)),
                        float(p.get("dy", 0.0)),
                        float(p.get("dz", 0.0)),
                    ),
                    "pos": (0.0, 0.0, 0.0),
                    "kind": "food",
                    # A drink lives beside the plate on the table, exactly like a real
                    # table setting — it is not part of the plated serving.
                    "on_table": meta.get("type") == "drink",
                })
            return _apply_name_modifiers(
                _organic_layer_variation(out, raw_name), raw_name
            )

        shape = meta["shape"]
        size = list(_shape_params(shape, meta["size"]))
        color = meta["color"]
        roughness = meta["roughness"]
        metallic = meta["metallic"]
        material = meta["type"]
    else:
        # ---- knowledge fallback for an unknown typed item ----
        type_key = str(item.get("type") or "unknown").lower()
        if type_key not in lib.TYPE_DEFAULT_SHAPE:
            type_key = "unknown"
        shape = lib.TYPE_DEFAULT_SHAPE.get(type_key, "blob")
        size = list(_GENERIC_SIZE.get(shape, _GENERIC_SIZE["blob"]))
        color = _TYPE_COLOR.get(type_key, _TYPE_COLOR["unknown"])
        roughness = 0.55
        metallic = 0.0
        material = type_key

    # scale the size uniformly
    size = [v * scale for v in size]

    # honour a detected / user colour when provided (only for non-recipe foods)
    req_color = item.get("color")
    if isinstance(req_color, (list, tuple)) and len(req_color) == 3:
        try:
            color = tuple(_clamp(float(c) / 255.0, 0.0, 1.0) for c in req_color)
        except Exception:
            pass

    parts: List[Dict[str, Any]] = [{
        "name": f"{slug}_{index}",
        "label": raw_name,
        "shape": shape,
        "size": tuple(size),
        "color": tuple(color),
        "palette": item.get("palette"),
        "roughness": float(roughness),
        "metallic": float(metallic),
        "alpha": None,
        "transmission": None,
        "ior": None,
        "material": material,
        "radius": _radius(shape, tuple(size)),
        "expr": None,
        "is_serving": False,
        "rotz": 0.0,
        "offset": (0.0, 0.0, 0.0),
        "pos": (0.0, 0.0, 0.0),
        "kind": "food",
        "on_table": material == "drink",
    }]
    # A plain single-primitive dessert/bread would read as one flat monochrome lump; add a
    # thin differently-coloured top layer (+ a cream accent) so it has real layering.
    for li, lay in enumerate(_layer_details(shape, tuple(size), tuple(color), material)):
        parts.append({
            "name": f"{slug}_{index}_L{li}",
            "label": raw_name,
            "shape": lay["shape"],
            "size": lay["size"],
            "color": lay["color"],
            "palette": item.get("palette"),
            "roughness": lay["roughness"],
            "metallic": 0.0,
            "alpha": None,
            "transmission": None,
            "ior": None,
            "material": lay["material"],
            "radius": _radius(lay["shape"], lay["size"]),
            "expr": None,
            "is_serving": False,
            "rotz": 0.0,
            "offset": (lay.get("dx", 0.0), lay.get("dy", 0.0), lay.get("dz", 0.0)),
            "pos": (0.0, 0.0, 0.0),
            "kind": "food",
            "on_table": material == "drink",
        })
    return _apply_name_modifiers(parts, raw_name)



def _resolve_extra(key: str, count: int, scale: float, index: int) -> List[Dict[str, Any]]:
    """Resolve one additional-item entry into 1..count placement descriptors."""
    key = (key or "").strip().lower()
    item = lib.ADDITIONAL_BY_KEY.get(key)
    label = item["label"] if item else key
    color = item["color"] if item else (0.82, 0.84, 0.87)
    material = item["material"] if item else "clay"
    roughness = float(item["roughness"]) if item else 0.45
    metallic = float(item["metallic"]) if item else 0.0
    # Hard constraint: cutlery is always stainless steel / silver. A plate's colour is
    # configurable, but a knife/fork/spoon must never inherit a food or plate tint
    # (a red "knife" is an instant realism giveaway). Real polished steel: bright silver
    # body, high metallic, low roughness so it catches light instead of reading black.
    if key in ("spoon", "fork", "knife", "cutlery"):
        color = lib.UTENSIL_SILVER
        material = "steel"
        roughness = 0.27 if key != "knife" else 0.24
        metallic = 0.85
    elif key == "napkin":
        material = "linen"
        roughness = 0.90
        metallic = 0.0
    # Cutlery is modelled at true dinner-service proportions: a 10 cm spoon on a
    # 33 cm plate reads as a toy, so the *geometry* is boosted to real size. The
    # layout footprint below is the real half-length (``_UTENSIL_RADIUS``) scaled only
    # by the user's preference — applying the boost to it as well double-counts and
    # inflates the packing radius past the plate, which would fling cutlery far away
    # and blow up the auto-sized wooden base.
    user_scale = _clamp(float(scale or 1.0), 0.4, 1.6)
    scale = _clamp(user_scale * _UTENSIL_BOOST, 0.4, 1.6)
    count = int(_clamp(int(count or 1), 1, 12))

    placements: List[Dict[str, Any]] = []
    for k in range(count):
        placements.append({
            "name": f"{_slug(key)}_{index}_{k}",
            "label": label,
            "shape": "raw",
            "size": tuple(),
            "color": tuple(color),
            "roughness": roughness,
            "metallic": metallic,
            "material": material,
            "radius": _UTENSIL_RADIUS.get(key, 0.08) * user_scale,
            "expr": lib.utensil_expr(key, scale, tuple(color)),
            "is_serving": False,
            "rotz": 0.0,
            "pos": (0.0, 0.0, 0.0),
            "kind": "extra",
            "key": key,
        })
    return placements


# ---------------------------------------------------------------------------
# Layout helpers
# ---------------------------------------------------------------------------


def _spiral(count: int, R: float, radii: List[float]) -> List[Tuple[float, float]]:
    if count <= 0:
        return []
    if count == 1:
        return [(0.0, 0.0)]
    out: List[Tuple[float, float]] = []
    golden = math.pi * (3.0 - math.sqrt(5.0))
    for i in range(count):
        t = (i + 0.5) / count
        max_r = max(0.0, R - radii[i])
        rr = max_r * math.sqrt(t)
        rr = _clamp(rr, 0.0, max_r)
        th = i * golden
        out.append((rr * math.cos(th), rr * math.sin(th)))
    return out


def _grid(count: int, hx: float, hy: float) -> List[Tuple[float, float]]:
    if count <= 0:
        return []
    if count == 1:
        return [(0.0, 0.0)]
    cols = int(math.ceil(math.sqrt(count)))
    rows = int(math.ceil(count / cols))
    cw = (2.0 * hx) / cols
    ch = (2.0 * hy) / rows
    out: List[Tuple[float, float]] = []
    for i in range(count):
        c = i % cols
        r = i // cols
        out.append((-hx + (c + 0.5) * cw, -hy + (r + 0.5) * ch))
    return out


def _ring(count: int, R: float, phase: float = -math.pi / 2.0) -> List[Tuple[float, float]]:
    if count <= 0:
        return []
    if count == 1:
        return [(R * 0.55, -R * 0.55)]
    out: List[Tuple[float, float]] = []
    for i in range(count):
        th = phase + (2.0 * math.pi * i) / count
        out.append((R * math.cos(th), R * math.sin(th)))
    return out


def _spread(count: int, R: float, radii: List[float]) -> List[Tuple[float, float]]:
    """
    Lay ``count`` food groups on a circular surface of usable radius ``R`` without
    overlapping them.

    Small counts sit on an even ring whose radius is chosen so neighbouring items are
    at least one item-width apart (while still fitting inside ``R``); larger counts fall
    back to the golden-angle spiral packing.
    """
    if count <= 0:
        return []
    if count == 1:
        return [(0.0, 0.0)]

    radii = [max(0.004, r) for r in radii] or [0.05] * count
    rmax = max(radii)
    rho_fit = max(0.0, R - rmax)

    if count <= 4:
        need = rmax * 2.15                       # required centre-to-centre spacing
        sin_t = math.sin(math.pi / count)
        rho_gap = need / (2.0 * sin_t) if sin_t > 1e-6 else need
        rho = max(0.0, min(rho_gap, rho_fit))
        return _ring(count, rho) if rho > 1e-4 else [(0.0, 0.0)]

    return _spiral(count, R, radii)



def _rect_edges(count: int, hx: float, hy: float) -> List[Tuple[float, float]]:
    if count <= 0:
        return []
    out: List[Tuple[float, float]] = []
    n_side = (count + 1) // 2
    for i in range(count):
        side = i % 2
        k = i // 2
        frac = (k + 0.5) / max(1, n_side)
        x = -hx * 0.82 + (2.0 * hx * 0.82) * frac
        y = hy * 0.80 * (1.0 if side == 0 else -1.0)
        out.append((x, y))
    return out


# Minimum surface clearance between two neighbouring items (metres) — keeps a real
# gap so nothing interpenetrates or clips the plate rim.
_PACK_CLEARANCE = 0.008

# Extra radial safety pad for items seated AROUND a plate. Cup handles, saucers and
# napkin folds stick out beyond the declared footprint radius, so an outside item is
# pushed an extra pad past its own radius to guarantee a clear gap from the plate rim.
_OUTSIDE_PAD = 0.028


def _greedy_pack(
    radii: List[float],
    R_bound: float,
    clearance: float,
) -> Tuple[List[Optional[Tuple[float, float]]], List[int]]:
    """
    Greedy centre-out circle packing: each item in turn grabs the free spot closest to
    the plate centre. Great for mixed sizes, but it can waste space when several items
    are the same size (the first one hogs the middle), which is why ``_pack_circles``
    also tries the even-ring strategy and keeps the better result.
    """
    n = len(radii)
    centers: List[Optional[Tuple[float, float]]] = [None] * n
    placed: List[Tuple[float, float, float]] = []          # (x, y, r)
    overflow: List[int] = []

    for idx in range(n):
        r = max(0.004, float(radii[idx]))
        max_rr = R_bound - r - clearance
        if max_rr < 0.0:                                    # simply too big for the plate
            overflow.append(idx)
            continue

        # candidate positions: the centre first, then a dense spiral outwards
        step = max(0.0025, r * 0.30)
        cands: List[Tuple[float, float]] = [(0.0, 0.0)]
        k = 1
        while k * step <= max_rr + 1e-9 and len(cands) < 6000:
            rr = k * step
            n_ang = max(8, int(round(2.0 * math.pi * rr / step)))
            for a in range(n_ang):
                th = (2.0 * math.pi * a) / n_ang
                cands.append((rr * math.cos(th), rr * math.sin(th)))
            k += 1

        found = False
        for (x, y) in cands:
            if math.hypot(x, y) > max_rr + 1e-9:
                continue
            clash = False
            for (px, py, pr) in placed:
                if math.hypot(x - px, y - py) < r + pr + clearance:
                    clash = True
                    break
            if not clash:
                centers[idx] = (x, y)
                placed.append((x, y, r))
                found = True
                break
        if not found:
            overflow.append(idx)

    return centers, overflow


def _ring_pack(
    radii: List[float],
    R_bound: float,
    clearance: float,
) -> Tuple[List[Optional[Tuple[float, float]]], List[int]]:
    """
    Even-ring packing: spread as many items as possible, evenly, around one ring whose
    radius is just large enough that neighbours clear and every edge stays inside
    ``R_bound``. Items that still do not fit overflow. This keeps a handful of
    similar-sized foods neatly around the middle of the plate instead of one item
    hogging the centre.
    """
    n = len(radii)
    centers: List[Optional[Tuple[float, float]]] = [None] * n
    if n == 0:
        return centers, []
    if n == 1:
        if float(radii[0]) + clearance <= R_bound + 1e-9:
            return [(0.0, 0.0)], []
        return centers, [0]

    keep = n
    rho = 0.0
    while keep >= 2:
        rmax = max(float(r) for r in radii[:keep])
        sin_t = math.sin(math.pi / keep)
        need = rmax * 2.0 + clearance
        rho = need / (2.0 * sin_t) if sin_t > 1e-9 else need
        if rho + rmax <= R_bound + 1e-9:
            break
        keep -= 1

    if keep < 2:
        if float(radii[0]) + clearance <= R_bound + 1e-9:
            return [(0.0, 0.0)] + [None] * (n - 1), list(range(1, n))
        return centers, list(range(n))

    for i in range(keep):
        th = -math.pi / 2.0 + (2.0 * math.pi * i) / keep
        centers[i] = (rho * math.cos(th), rho * math.sin(th))
    return centers, list(range(keep, n))


def _pack_metric(centers: List[Optional[Tuple[float, float]]]) -> float:
    """Compactness score for a packing: larger (less negative) = tighter to the centre."""
    rads = [math.hypot(c[0], c[1]) for c in centers if c is not None]
    return -max(rads) if rads else 0.0


def _pack_circles(
    radii: List[float],
    R_bound: float,
    clearance: float = _PACK_CLEARANCE,
) -> Tuple[List[Optional[Tuple[float, float]]], List[int]]:
    """
    Non-overlapping 2D circle packing inside a disc of usable radius ``R_bound``.

    Items are packed in the caller's priority order (plated food first, then drinks and
    cutlery) so the food wins a spot on the plate. Two strategies are tried — a greedy
    centre-out pack and an even-ring pack — and whichever seats more items (ties broken
    by the tighter footprint) wins. Returns ``(centers, overflow)`` where ``centers[i]``
    is ``(x, y)`` for a packed item (``None`` when it did not fit) and ``overflow`` lists
    the indices that had to be placed outside the plate.
    """
    if not radii:
        return [], []
    a_centers, a_over = _greedy_pack(radii, R_bound, clearance)
    b_centers, b_over = _ring_pack(radii, R_bound, clearance)
    a_key = (-len(a_over), _pack_metric(a_centers))
    b_key = (-len(b_over), _pack_metric(b_centers))
    return (a_centers, a_over) if a_key >= b_key else (b_centers, b_over)


def _outside_positions(
    radii: List[float],
    R_outer: float,
    margin: float = 0.030,
    clearance: float = _PACK_CLEARANCE,
) -> List[Tuple[float, float]]:
    """
    Place overflow circles on a ring that sits entirely *outside* a round serving piece,
    spaced so neighbours never touch and nothing clips the plate rim. Each item hugs the
    rim by its own radius, so a small item is not pushed out as far as a large one.
    """
    count = len(radii)
    if count == 0:
        return []
    radii = [max(0.004, r) for r in radii]
    if count == 1:
        rr = R_outer + margin + radii[0]
        return [(rr, 0.0)]

    def ring_for(gap: float) -> List[Tuple[float, float]]:
        # each item's inner edge sits `gap` beyond the plate rim
        out: List[Tuple[float, float]] = []
        for i in range(count):
            th = -math.pi / 2.0 + (2.0 * math.pi * i) / count
            rr = R_outer + gap + radii[i]
            out.append((rr * math.cos(th), rr * math.sin(th)))
        return out

    # grow the outward gap until every neighbouring pair clears by `clearance`
    gap = margin
    for _ in range(400):
        pts = ring_for(gap)
        ok = True
        for i in range(count):
            for j in range(i + 1, count):
                dx = pts[i][0] - pts[j][0]
                dy = pts[i][1] - pts[j][1]
                if math.hypot(dx, dy) < radii[i] + radii[j] + clearance:
                    ok = False
                    break
            if not ok:
                break
        if ok:
            return pts
        gap += 0.010
    return ring_for(gap)


def _plate_positions(
    radii: List[float],
    R_bound: float,
    clearance: float = _PACK_CLEARANCE,
) -> Tuple[List[Optional[Tuple[float, float]]], List[int]]:
    """
    Balanced, symmetric placement of the *plated food* inside a round serving piece —
    the strict plate rule that works for any item count:

    * 1 item  -> the exact centre of the plate,
    * 2 items -> side by side, slightly left and slightly right of centre,
    * 3+ items -> evenly spread on one balanced ring around the centre (so the group
      reads as a composed serving, never one item hogging the middle).

    Items that cannot fit inside without touching the rim are returned as ``overflow``
    so the caller can seat them cleanly on the surrounding surface.
    """
    n = len(radii)
    centers: List[Optional[Tuple[float, float]]] = [None] * n
    if n == 0:
        return centers, []
    radii = [max(0.004, float(r)) for r in radii]

    if n == 1:
        if radii[0] <= R_bound + 1e-9:
            return [(0.0, 0.0)], []
        return centers, [0]

    if n == 2:
        r0, r1 = radii[0], radii[1]
        rho = (r0 + r1 + clearance) / 2.0            # left / right of centre
        if rho + max(r0, r1) <= R_bound + 1e-9:
            return [(-rho, 0.0), (rho, 0.0)], []
        if r0 <= R_bound + 1e-9:
            return [(0.0, 0.0), None], [1]
        return centers, [0, 1]

    keep = n
    rho = 0.0
    while keep >= 3:
        rmax = max(radii[:keep])
        sin_t = math.sin(math.pi / keep)
        need = rmax * 2.0 + clearance
        rho = need / (2.0 * sin_t) if sin_t > 1e-9 else need
        if rho + rmax <= R_bound + 1e-9:
            break
        keep -= 1

    if keep < 3:
        # fall back to the 1/2-item rules for whatever still fits
        sub, over = _plate_positions(radii[:keep], R_bound, clearance)
        for i in range(keep):
            centers[i] = sub[i]
        return centers, list(range(keep, n))

    for i in range(keep):
        th = -math.pi / 2.0 + (2.0 * math.pi * i) / keep
        centers[i] = (rho * math.cos(th), rho * math.sin(th))
    return centers, list(range(keep, n))


# Angles (radians) for the DRINK / tableware arc around the back of the plate:
# 1 drink -> upper-right, 2 -> upper-left + upper-right, 3 -> the back arc, 4+ -> evenly
# spaced across the back so the arrangement always reads balanced and presentable.
def _back_angles(count: int) -> List[float]:
    if count <= 0:
        return []
    if count == 1:
        return [math.radians(45.0)]
    if count == 2:
        return [math.radians(135.0), math.radians(45.0)]
    if count == 3:
        return [math.radians(150.0), math.radians(90.0), math.radians(30.0)]
    lo, hi = 20.0, 160.0
    return [math.radians(lo + (hi - lo) * i / (count - 1)) for i in range(count)]


# Angles (radians) for the cutlery arc — the front of the plate, on the base beside it.
def _front_angles(count: int) -> List[float]:
    if count <= 0:
        return []
    if count == 1:
        return [math.radians(-90.0)]
    if count == 2:
        return [math.radians(-55.0), math.radians(-125.0)]
    lo, hi = -20.0, -160.0
    return [math.radians(lo + (hi - lo) * i / (count - 1)) for i in range(count)]


def _outside_ring(
    radii: List[float],
    R_outer: float,
    angles: List[float],
    margin: float = 0.032,
    clearance: float = _PACK_CLEARANCE,
) -> List[Tuple[float, float]]:
    """
    Seat items on a ring *outside* a round serving piece. Each item hugs the rim by its
    own radius plus ``margin`` plus the safety pad ``_OUTSIDE_PAD`` (which covers cup
    handles / saucers that stick out beyond the declared footprint) so there is always a
    clear physical gap from the plate's outer rim — never merging, overlapping or cutting
    into the plate. The outward gap is grown until every neighbouring pair also clears by
    ``clearance``.
    """
    count = len(radii)
    if count == 0:
        return []
    radii = [max(0.004, float(r)) for r in radii]

    def pts(gap: float) -> List[Tuple[float, float]]:
        out: List[Tuple[float, float]] = []
        for i in range(count):
            rr = R_outer + gap + radii[i] + _OUTSIDE_PAD
            out.append((rr * math.cos(angles[i]), rr * math.sin(angles[i])))
        return out

    gap = margin
    for _ in range(600):
        p = pts(gap)
        ok = True
        for i in range(count):
            for j in range(i + 1, count):
                if math.hypot(p[i][0] - p[j][0], p[i][1] - p[j][1]) < radii[i] + radii[j] + clearance:
                    ok = False
                    break
            if not ok:
                break
        if ok:
            return p
        gap += 0.008
    return pts(gap)


def _unit_radius(unit: Dict[str, Any]) -> float:
    """Horizontal half-extent of a layout unit (a food group or a tableware extra)."""
    if "parts" in unit:
        return max((float(p.get("radius", 0.03)) for p in unit.get("parts", [])), default=0.03)
    return float(unit.get("radius", 0.06) or 0.06)



# ---------------------------------------------------------------------------
# Placement construction
# ---------------------------------------------------------------------------


def _food_identity(item: Dict[str, Any]) -> str:
    """A stable identity for a spec food entry — its normalised name + subject type."""
    name = str(item.get("name") or item.get("label") or "").strip().lower()
    name = re.sub(r"[^a-z0-9]+", " ", name).strip()
    return f"{name}|{str(item.get('type') or '').strip().lower()}"


def _dedup_food_spec(foods: List[Any]) -> List[Dict[str, Any]]:
    """
    Collapse repeated food entries that normalise to the same item.

    Two entries with the same name + type are the *same* thing the user wants served
    once; they are merged and their counts summed so a duplicate reading from the
    detector / UI can never spawn the same dish twice. Order is preserved (first
    occurrence wins) so the primary item keeps its priority in the layout.
    """
    out: List[Dict[str, Any]] = []
    by_id: Dict[str, Dict[str, Any]] = {}
    for item in foods:
        if not isinstance(item, dict):
            continue
        ident = _food_identity(item)
        if ident in by_id:
            prev = by_id[ident]
            prev["count"] = int(_clamp(int(prev.get("count") or 1) + int(item.get("count") or 1), 1, 8))
            continue
        merged = dict(item)
        by_id[ident] = merged
        out.append(merged)
    return out


def _build_placements(spec: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Return (placements, meta) where meta carries serving info used for reporting."""
    serving_key = str(spec.get("serving") or lib.DEFAULT_SERVING).strip().lower()
    if serving_key not in lib.SERVING_SURFACES:
        serving_key = lib.DEFAULT_SERVING

    serving_color = spec.get("serving_color")
    srv_color: Optional[Tuple[float, float, float]] = None
    if isinstance(serving_color, (list, tuple)) and len(serving_color) == 3:
        try:
            srv_color = tuple(_clamp(float(c) / 255.0, 0.0, 1.0) for c in serving_color)
        except Exception:
            srv_color = None

    placements: List[Dict[str, Any]] = []

    # ---- serving surface ----
    serving_expr_str = ""
    top_z = 0.0
    footprint = "none"
    if serving_key != "none":
        serving_expr_str, top_z, footprint = lib.serving_expr(serving_key, srv_color)
        if serving_expr_str:
            placements.append({
                "name": "serving",
                "label": lib.SERVING_SURFACES[serving_key]["label"],
                "shape": "raw",
                "size": tuple(),
                "color": tuple(srv_color or lib.SERVING_SURFACES[serving_key]["color"]),
                "palette": spec.get("serving_palette"),
                "roughness": lib.SERVING_SURFACES[serving_key]["roughness"],
                "metallic": lib.SERVING_SURFACES[serving_key]["metallic"],
                "material": lib.SERVING_SURFACES[serving_key]["material"],
                "radius": lib.SERVING_SURFACES[serving_key].get("radius", 0.15),
                "expr": serving_expr_str,
                "is_serving": True,
                "rotz": 0.0,
                "pos": (0.0, 0.0, 0.0),
                "kind": "serving",
            })

    # ---- foods (each item may expand into several recipe parts sharing one origin) ----
    # Collapse any repeated list entries FIRST: two entries that normalise to the same
    # item (same name + type) are the same thing the user wants once — merging them (and
    # summing their counts) guarantees every distinct item spawns exactly once regardless
    # of what the detector / UI handed us.
    foods_spec = _dedup_food_spec(spec.get("foods") or [])
    food_groups: List[Dict[str, Any]] = []
    fi = 0
    for item in foods_spec:
        if not isinstance(item, dict):
            continue
        count = int(_clamp(int(item.get("count") or 1), 1, 8))
        parts = _resolve_food_parts(item, fi)
        # Tag every part with the *source* item it came from so the Image-to-3D stage can
        # later swap this item's procedural solids for a photo-faithful generated mesh
        # (per detected item), and so each instance can be traced back to its photo crop.
        ident = _food_identity(item)
        box = item.get("bbox") or item.get("image_bbox")
        if not box and isinstance(item.get("bboxes"), (list, tuple)) and item["bboxes"]:
            box = item["bboxes"][0]
        for p in parts:
            p["food_index"] = fi
            p["food_ident"] = ident
            p["food_bbox"] = box
        fi += 1
        if not parts:
            continue
        radius = max(p["radius"] for p in parts)
        for c in range(count):
            group_parts: List[Dict[str, Any]] = []
            for p in parts:
                q = dict(p)
                if count > 1:
                    q["name"] = f"{p['name']}_{c + 1}"
                group_parts.append(q)
            food_groups.append({
                "parts": group_parts,
                "radius": radius,
                # A drink is served *beside* the plate on the table, not plated. The
                # flag lives on the parts (set per recipe); the group mirrors it so the
                # layout can split plated food from drinks + cutlery.
                "on_table": bool(group_parts and group_parts[0].get("on_table")),
            })

    # ---- extras ----
    extras_spec = spec.get("extras") or []
    extras: List[Dict[str, Any]] = []
    ei = 0
    for item in extras_spec:
        if not isinstance(item, dict):
            continue
        key = item.get("key")
        if not key or key == "none":
            continue
        if key in lib.SERVING_ITEM_KEYS:
            # user asked for a serving piece as an "extra": treat as a small side
            # serving piece only when it is not the main surface
            if key == serving_key:
                continue
        count = int(_clamp(int(item.get("count") or 1), 1, 12))
        extras.extend(_resolve_extra(key, count, float(item.get("scale") or 1.0), ei))
        ei += 1

    # Guard: never emit an empty scene.
    if not food_groups and not extras and not placements:
        serving_expr_str, top_z, footprint = lib.serving_expr("plate", None)
        placements.append({
            "name": "serving", "label": "Ceramic Plate", "shape": "raw", "size": tuple(),
            "color": lib.SERVING_SURFACES["plate"]["color"], "roughness": 0.28, "metallic": 0.0,
            "material": "porcelain", "radius": 0.155, "expr": serving_expr_str,
            "is_serving": True, "rotz": 0.0, "pos": (0.0, 0.0, 0.0), "kind": "serving",
        })
        serving_key = "plate"

    # ---- layout: ONE centred coordinate system, plate flat at (0, 0, 0) ----
    # Everything is split into FOUR explicit groups so the composition follows the strict
    # placement rules for ANY menu item on ANY plate:
    #   * plated food  -> balanced inside the plate (1 centre / 2 left-right / 3+ ring),
    #   * drinks       -> a balanced arc AROUND the outside of the plate (clear gap),
    #   * tableware    -> the rest of the drinks-like tableware (glasses, napkins, ...),
    #   * cutlery      -> the front arc, on the base beside the plate.
    surface_groups = [g for g in food_groups if not g.get("on_table")]
    drink_groups = [g for g in food_groups if g.get("on_table")]
    cutlery = [e for e in extras if str(e.get("key", "")) in _CUTLERY_KEYS]
    tableware = [e for e in extras if str(e.get("key", "")) not in _CUTLERY_KEYS]

    def _emit(unit: Dict[str, Any], x: float, y: float, z: float) -> None:
        # A "unit" is either a food group (dict carrying "parts") or a single
        # placement. Surface food groups have no "kind" key, so detect them by the
        # presence of "parts" — otherwise they would be appended raw and later crash
        # the script/fallback builders with a missing "shape".
        if "parts" in unit:
            group_radius = float(unit.get("radius") or 0.06)
            for p in unit["parts"]:
                dx, dy, dz = p.get("offset", (0.0, 0.0, 0.0))
                p["pos"] = (x + dx, y + dy, z + dz)
                # The item's own origin + footprint, so the Image-to-3D stage can drop a
                # single photo-faithful mesh exactly where this item's procedural parts
                # sat (one mesh reused for every instance of the same item).
                p["group_pos"] = (x, y, z)
                p["group_radius"] = group_radius
                placements.append(p)
        else:
            unit["rotz"] = math.degrees(math.atan2(y, x) + math.pi / 2.0)
            unit["pos"] = (x, y, z)
            placements.append(unit)

    if footprint.startswith("round:"):
        parts_fp = footprint.split(":")
        R = float(parts_fp[1])                      # usable (flat) well radius
        R_out = float(parts_fp[2]) if len(parts_fp) > 2 else R

        if not surface_groups and drink_groups:
            # DRINKS-only plate: the exact same balanced rule is applied to the drinks
            # themselves (1 at centre, 2 left/right, 3+ evenly spaced around the middle).
            centers, drink_overflow = _plate_positions(
                [_unit_radius(g) for g in drink_groups], R)
            for i, g in enumerate(drink_groups):
                c = centers[i]
                if c is not None:
                    _emit(g, c[0], c[1], top_z)
            outside = [drink_groups[i] for i in drink_overflow] + list(tableware)
        else:
            # (a) plated food — balanced on the plate
            food_radii = [_unit_radius(g) for g in surface_groups]
            centers, food_overflow = _plate_positions(food_radii, R)
            for i, g in enumerate(surface_groups):
                c = centers[i]
                if c is not None:
                    _emit(g, c[0], c[1], top_z)
            # (b) everything else: drinks + tableware (plus any plated food that did not
            # fit) on the BACK arc, with a clear gap from the plate's outer rim.
            outside = ([surface_groups[i] for i in food_overflow]
                       + list(drink_groups) + list(tableware))

        if outside:
            pts = _outside_ring([_unit_radius(u) for u in outside], R_out,
                                _back_angles(len(outside)))
            for (x, y), u in zip(pts, outside):
                _emit(u, x, y, 0.0)

        # (c) cutlery — the front arc, beside the plate on the wooden base.
        if cutlery:
            c_pts = _outside_ring([_unit_radius(u) for u in cutlery], R_out,
                                  _front_angles(len(cutlery)))
            for (x, y), u in zip(c_pts, cutlery):
                _emit(u, x, y, 0.0)
    elif footprint.startswith("rect:"):
        _, hx_s, hy_s = footprint.split(":")
        hx, hy = float(hx_s), float(hy_s)
        centers = _plate_positions([_unit_radius(g) for g in surface_groups],
                                   max(hx, hy) * 0.72)[0]
        for g, c in zip(surface_groups, centers):
            if c is not None:
                _emit(g, c[0], c[1], top_z)
        bench = list(tableware) + list(cutlery) + list(drink_groups)
        if bench:
            for u, (x, y) in zip(bench, _rect_edges(len(bench), hx, hy)):
                _emit(u, x, y, 0.0)
    else:
        # no serving surface: pack everything in one cluster, overflow on an outer ring
        units: List[Dict[str, Any]] = list(surface_groups) + list(drink_groups) + list(extras)
        unit_radii = [_unit_radius(u) for u in units]
        R = 0.17
        centers, overflow = _pack_circles(unit_radii, R)
        for i, u in enumerate(units):
            c = centers[i]
            if c is not None:
                _emit(u, c[0], c[1], 0.0)
        if overflow:
            out_pos = _outside_positions([unit_radii[i] for i in overflow], R)
            for k, i in enumerate(overflow):
                _emit(units[i], out_pos[k][0], out_pos[k][1], 0.0)

    # Guarantee every placement carries a UNIQUE mesh name so no item can ever be
    # duplicated or silently merged in the exported scene graph.
    seen: Dict[str, int] = {}
    for pl in placements:
        nm = str(pl.get("name") or "part")
        if nm in seen:
            seen[nm] += 1
            pl["name"] = f"{nm}_{seen[nm]}"
        else:
            seen[nm] = 1

    # ---- auto-expanding bottom wooden base (covers EVERY item, inside + outside) ----
    base_meta = _add_wooden_base(spec, placements, footprint, serving_key)

    meta = {
        "serving": serving_key,
        "serving_color": srv_color,
        "food_count": len(food_groups),
        "extra_count": len(extras),
        "footprint": footprint,
        "top_z": top_z,
        "wooden_base": base_meta,
    }
    return placements, meta


# ---------------------------------------------------------------------------
# Auto-expanding bottom wooden base (Part 2)
# ---------------------------------------------------------------------------

# Clean margin between the outermost item and the edge of the wooden base, plus a
# small extra rim so nothing ever looks like it is hanging off the board.
_BASE_MARGIN = 0.022
_BASE_PADDING = 0.010
# Medium-thickness board — thick enough to read as real wood, thin enough to look
# like a serving board / trivet rather than a plank.
_BASE_THICKNESS = 0.034

# True outer radius of each round serving piece (the catalogue ``radius`` is the flat
# well, the geometry is wider — the base must cover the widest of the two).
_SERVING_EXTENT: Dict[str, float] = {
    "plate": 0.168,
    "bowl": 0.128,
    "board": 0.175,
    "slate": 0.160,
    "tray": 0.300,
}
_RECT_SERVING = {"board", "slate", "tray"}


def _add_wooden_base(
    spec: Dict[str, Any],
    placements: List[Dict[str, Any]],
    footprint: str,
    serving_key: str,
) -> Dict[str, Any]:
    """
    Size (and, when wanted, add) the bottom wooden base so it supports **every** item in
    the scene — the plate, everything packed inside it and everything laid out around it.

    The footprint is measured as the union reach of all placements, so the board grows
    automatically with the layout: nothing is cut off and nothing floats in mid-air.
    All existing placements are lifted by the base thickness so they rest on the board.
    """
    wanted = spec.get("wooden_base")
    enabled = True if wanted is None else bool(wanted)
    if serving_key == "board":
        # A wooden serving board already *is* the base — never stack a second one.
        return {"enabled": False, "reason": "serving surface is already a wooden board"}
    if not enabled:
        return {"enabled": False}

    reach = 0.0
    half_x = 0.0
    half_y = 0.0
    for pl in placements:
        x, y, _z = pl.get("pos", (0.0, 0.0, 0.0))
        if pl.get("name") == "serving":
            r = max(
                float(pl.get("radius", 0.16) or 0.16),
                _SERVING_EXTENT.get(serving_key, 0.16),
            )
        else:
            r = float(pl.get("radius", 0.05) or 0.05)
        reach = max(reach, math.hypot(x, y) + r)
        half_x = max(half_x, abs(x) + r)
        half_y = max(half_y, abs(y) + r)

    round_base = serving_key not in _RECT_SERVING
    if round_base:
        radius = max(0.135, reach + _BASE_MARGIN + _BASE_PADDING)
        expr, top = lib.wooden_base_expr(radius=radius, thickness=_BASE_THICKNESS)
        geometry = {"base_shape": "round", "radius": round(radius, 4)}
    else:
        bx = max(0.150, half_x + _BASE_MARGIN + _BASE_PADDING)
        by = max(0.120, half_y + _BASE_MARGIN + _BASE_PADDING)
        expr, top = lib.wooden_base_expr(half_x=bx, half_y=by, thickness=_BASE_THICKNESS)
        geometry = {"base_shape": "rect", "half_x": round(bx, 4), "half_y": round(by, 4)}

    placements.insert(0, {
        "name": "wooden_base",
        "label": "Wooden Base",
        "shape": "raw",
        "size": tuple(),
        "color": lib.BASE_WOOD_COLOR,
        "roughness": lib.BASE_WOOD_ROUGHNESS,
        "metallic": 0.0,
        "material": "oak",
        "radius": float(geometry.get("radius") or max(geometry.get("half_x", 0), geometry.get("half_y", 0))),
        "expr": expr,
        "is_serving": True,
        "kind": "base",
        "rotz": 0.0,
        "pos": (0.0, 0.0, 0.0),
        "thickness": top,
        **geometry,
    })

    # Lift the whole dish (plate + food + drinks + cutlery) onto the board.
    for pl in placements[1:]:
        x, y, z = pl.get("pos", (0.0, 0.0, 0.0))
        pl["pos"] = (x, y, z + top)

    return {
        "enabled": True,
        "thickness": round(top, 4),
        "reach": round(reach, 4),
        "margin": _BASE_MARGIN,
        "material": "oak",
        "roughness": lib.BASE_WOOD_ROUGHNESS,
        **geometry,
    }


# ---------------------------------------------------------------------------
# Backend 1 — Sculpta script + engine
# ---------------------------------------------------------------------------


def _mat_op(pl: Dict[str, Any]) -> str:
    """Build the ``mat(...)`` op for a placement, including optional PBR extensions."""
    r, g, b = pl.get("color", (0.72, 0.60, 0.45))
    args = [
        f"color=({r:.3f},{g:.3f},{b:.3f})",
        f'roughness={float(pl.get("roughness", 0.6)):.2f}',
        f'metallic={float(pl.get("metallic", 0.0)):.2f}',
    ]
    if pl.get("alpha") is not None:
        args.append(f'alpha={float(pl["alpha"]):.2f}')
    if pl.get("transmission") is not None:
        args.append(f'transmission={float(pl["transmission"]):.2f}')
    if pl.get("ior") is not None:
        args.append(f'ior={float(pl["ior"]):.2f}')
    return f'mat("{pl.get("material", "clay")}", ' + ", ".join(args) + ")"


def _sculta_script(placements: List[Dict[str, Any]]) -> str:
    lines: List[str] = []
    for pl in placements:
        expr = pl.get("expr")
        if not expr:
            expr = lib.build_shape(pl.get("shape", "blob"), pl.get("size", tuple()))

        ops: List[str] = []
        if not _expr_has_material(pl):
            ops.append(_mat_op(pl))
        if abs(pl.get("rotz", 0.0)) > 1e-6:
            ops.append(f'rot(0,0,{pl["rotz"]:.3f})')
        x, y, z = pl.get("pos", (0.0, 0.0, 0.0))
        if abs(x) > 1e-6 or abs(y) > 1e-6 or abs(z) > 1e-6:
            ops.append(f'move({x:.4f},{y:.4f},{z:.4f})')

        line = expr
        for op in ops:
            line += f" | {op}"
        lines.append(f'{pl.get("name", "part")} = {line}')
    return "\n".join(lines)


def _expr_has_material(pl: Dict[str, Any]) -> bool:
    """Utensil / serving expressions already embed their own ``mat(...)``."""
    return pl.get("is_serving", False) or pl.get("kind") == "extra"


# ---------------------------------------------------------------------------
# Backend 2 — pure-Python trimesh fallback (guarantees a model always exists)
# ---------------------------------------------------------------------------


def _primitive_mesh(shape: str, size: Tuple[float, ...]):
    """Build an approximate closed solid for a shape id (metres, base at z=0)."""
    p = _shape_params(shape, size)
    if shape in ("slab", "stick", "wedge", "leaf"):
        m = trimesh.creation.box(extents=(p[0], p[1], p[2]))
    elif shape == "blob":
        m = trimesh.creation.uv_sphere(radius=0.5, count=[40, 24])
        m.apply_scale((p[0], p[1], p[2]))
    elif shape in ("dome", "patty", "bowl_food", "stack"):
        m = trimesh.creation.uv_sphere(radius=0.5, count=[40, 24])
        m.apply_scale((p[0], p[1], p[1] * 1.4))
    elif shape == "disc":
        m = trimesh.creation.cylinder(radius=p[0] / 2.0, height=p[1], sections=64)
    elif shape in ("cup", "bowl_vessel"):
        m = trimesh.creation.cylinder(radius=p[0] / 2.0, height=p[1], sections=72)
    else:
        m = trimesh.creation.box(extents=(p[0], p[1], p[2] if len(p) > 2 else 0.03))
    # move base to z=0
    if m.bounds is not None:
        m.apply_translation((0.0, 0.0, -m.bounds[0][2]))
    return m


# ---------------------------------------------------------------------------
# Realistic tableware meshes for the pure-Python fallback (Backend 2)
# ---------------------------------------------------------------------------
#
# Sculpta builds cutlery / cloth from its own primitives; the trimesh fallback must
# build genuinely contoured solids too, otherwise a napkin reads as a flat white square
# and a fork / knife / spoon as a blocky stick. Each helper returns ONE centred solid
# (base approx at z=0) ready to be placed by the layout.


def _subdiv(mesh: Any, times: int = 2) -> Any:
    """Loop-subdivide a mesh so deformations have vertices to move."""
    if np is None or trimesh is None:
        return mesh
    try:
        v, f = np.asarray(mesh.vertices), np.asarray(mesh.faces)
        for _ in range(max(0, int(times))):
            v, f = trimesh.remesh.subdivide(v, f)
        return trimesh.Trimesh(vertices=v, faces=f, process=False)
    except Exception:
        return mesh


def _concat(meshes: List[Any]) -> Any:
    """Merge several solids into one geometry (disjoint parts render fine)."""
    valid = [m for m in meshes if m is not None and len(getattr(m, "faces", ())) > 0]
    if not valid:
        return None
    if len(valid) == 1:
        return valid[0]
    try:
        return trimesh.util.concatenate(valid)
    except Exception:
        return valid[0]


def _ground(mesh: Any) -> Any:
    if mesh is not None and mesh.bounds is not None:
        mesh.apply_translation((0.0, 0.0, -float(mesh.bounds[0][2])))
    return mesh


def _round_bar(hx: float, hy: float, hz: float, taper: float = 0.0,
               round_ends: bool = True) -> Any:
    """A tapered, end-rounded bar centred at origin with its long axis along X."""
    m = _subdiv(trimesh.creation.box(extents=(2 * hx, 2 * hy, 2 * hz)), 3)
    v = np.asarray(m.vertices, dtype=np.float64)
    u = np.clip(v[:, 0] / hx, -1.0, 1.0)
    tw = 1.0 - taper * 0.5 * (u + 1.0)
    v[:, 1] *= np.clip(tw, 0.2, 1.0)
    if round_ends:
        rf = np.sqrt(np.clip(1.0 - np.abs(u) ** 8, 0.0, 1.0))
        v[:, 1] *= (0.30 + 0.70 * rf)
        v[:, 2] *= (0.35 + 0.65 * rf)
    m.vertices = v
    return m


def _dish(rx: float, ry: float, rz: float, depth: float) -> Any:
    """A shallow concave scoop (spoon bowl): flattened sphere with a dished top."""
    m = trimesh.creation.uv_sphere(radius=0.5, count=[48, 28])
    m.apply_scale((2 * rx, 2 * ry, 2 * rz))
    v = np.asarray(m.vertices, dtype=np.float64)
    rr = np.sqrt((v[:, 0] / rx) ** 2 + (v[:, 1] / ry) ** 2)
    top = v[:, 2] > 0.0
    dep = depth * np.clip(1.0 - rr, 0.0, 1.0) ** 1.3
    v[top, 2] = v[top, 2] - dep[top]
    m.vertices = v
    return m


def _napkin_mesh(scale: float = 1.0) -> Any:
    """A real *bundle* of ~25 folded linen sheets stacked into a serviette bundle.

    Not a single flat white shape: every sheet is a thin softly-draped linen pad with a
    small alternating rotation and sideways drift so the stack reads as genuinely layered
    cloth, and the stack carries a true (~2 cm) folded height.
    """
    if trimesh is None or np is None:
        return None
    s = max(0.6, min(float(scale), 1.4))
    sheets = 25
    half = 0.046 * s
    t = 0.00082 * s
    parts: List[Any] = []
    z = 0.0
    for i in range(sheets):
        th = t * (1.0 + 0.15 * ((i % 3) - 1))
        top = i == sheets - 1
        hx = half * (0.97 if top else 1.0)
        m = _subdiv(trimesh.creation.box(extents=(2 * hx, 2 * hx, th)), 2 if top else 1)
        v = np.asarray(m.vertices, dtype=np.float64)
        u, wv = v[:, 0] / hx, v[:, 1] / hx
        corner = (np.abs(u) ** 4) * (np.abs(wv) ** 4)
        v[:, 0] *= (1.0 - 0.34 * corner)                 # rounded cloth corners
        v[:, 1] *= (1.0 - 0.34 * corner)
        edge = np.maximum(np.abs(u), np.abs(wv))
        v[:, 2] *= (1.0 - 0.45 * np.clip(edge, 0.0, 1.0) ** 4)   # soft, tapered cloth edge
        v[:, 2] += (0.00060 * s if top else 0.00026 * s) * np.sin(6.0 * (v[:, 0] + v[:, 1]) / hx + i)
        m.vertices = v
        ang = math.radians((4.5 if i % 2 else -4.0) + ((i % 4) - 1.5) * 0.7)
        m.apply_transform(trimesh.transformations.rotation_matrix(ang, [0, 0, 1]))
        dx = 0.0009 * s * (((i * 7) % 5) - 2) / 2.0
        dy = 0.0007 * s * (((i * 5) % 5) - 2) / 2.0
        m.apply_translation((dx, dy, z + th * 0.5))
        parts.append(m)
        z += th
    return _concat(parts)


def _cutlery_mesh(key: str, scale: float = 1.0) -> Any:
    """Contoured steel fork / spoon / knife — a real silhouette, never a flat stick."""
    if trimesh is None or np is None:
        return None
    s = max(0.6, min(float(scale), 1.4))
    handle = _round_bar(0.040 * s, 0.0058 * s, 0.0022 * s, taper=0.30)
    parts: List[Any] = [handle]
    if key == "spoon":
        neck = _round_bar(0.012 * s, 0.0040 * s, 0.0018 * s)
        neck.apply_translation((0.048 * s, 0.0, 0.0004 * s))
        bowl = _dish(0.021 * s, 0.015 * s, 0.0042 * s, 0.0030 * s)
        bowl.apply_translation((0.070 * s, 0.0, 0.0020 * s))
        tip = trimesh.creation.uv_sphere(radius=0.5, count=[16, 10])
        tip.apply_scale((0.010 * s, 0.0072 * s, 0.0044 * s))
        tip.apply_translation((-0.040 * s, 0.0, 0.0))
        parts += [neck, bowl, tip]
    elif key == "fork":
        neck = _round_bar(0.012 * s, 0.0060 * s, 0.0018 * s)
        neck.apply_translation((0.048 * s, 0.0, 0.0002 * s))
        head = _round_bar(0.013 * s, 0.0098 * s, 0.0016 * s)
        head.apply_translation((0.062 * s, 0.0, 0.0))
        parts += [neck, head]
        for off in (-0.0056, -0.0019, 0.0019, 0.0056):
            tine = _round_bar(0.014 * s, 0.0014 * s, 0.0014 * s, taper=0.25)
            tine.apply_translation((0.076 * s, off * s, 0.0))
            tip = trimesh.creation.uv_sphere(radius=0.5, count=[12, 8])
            tip.apply_scale((0.0032 * s, 0.0028 * s, 0.0028 * s))
            tip.apply_translation((0.089 * s, off * s, 0.0))
            parts += [tine, tip]
    else:  # knife — beveled blade + thicker rounded handle
        blade = _round_bar(0.040 * s, 0.0085 * s, 0.0011 * s, taper=0.55)
        bv = np.asarray(blade.vertices, dtype=np.float64)
        bu = np.clip(bv[:, 0] / (0.040 * s), -1.0, 1.0)
        bv[:, 1] *= (0.45 + 0.55 * np.sqrt(np.clip(1.0 - bu ** 6, 0.0, 1.0)))
        bv[:, 2] += 0.0010 * s * (bu * 0.5 + 0.5)        # gentle rise toward the spine
        blade.vertices = bv
        blade.apply_translation((0.046 * s, 0.0, 0.0006 * s))
        khandle = _round_bar(0.026 * s, 0.0078 * s, 0.0058 * s, taper=0.12)
        khandle.apply_translation((-0.032 * s, 0.0, 0.0))
        parts += [blade, khandle]
    mesh = _concat(parts)
    if mesh is not None:                                 # gentle natural downward bow
        v = np.asarray(mesh.vertices, dtype=np.float64)
        x = v[:, 0]
        span = max(float(x.max() - x.min()), 1e-9)
        v[:, 2] += 0.0016 * s * ((x - x.min()) / span) ** 2
        mesh.vertices = v
    return mesh


def _extra_mesh(pl: Dict[str, Any]) -> Any:
    """Build a realistic solid for one tableware extra (falls back to a soft block)."""
    key = str(pl.get("key") or "").lower()
    try:
        if key == "napkin":
            return _napkin_mesh(1.0)
        if key in ("spoon", "fork", "knife", "cutlery"):
            return _cutlery_mesh(key)
    except Exception:
        pass
    r = _UTENSIL_RADIUS.get(key, 0.08)
    return trimesh.creation.box(extents=(2 * r, 0.02, 0.006))


def _fallback_scene(placements: List[Dict[str, Any]]):
    scene = trimesh.Scene()
    for pl in placements:
        kind = pl.get("kind")
        if kind == "base":
            t = float(pl.get("thickness", 0.034))
            if pl.get("base_shape") == "rect":
                mesh = trimesh.creation.box(extents=(
                    2.0 * float(pl.get("half_x", 0.15)),
                    2.0 * float(pl.get("half_y", 0.12)),
                    t,
                ))
            else:
                mesh = trimesh.creation.cylinder(
                    radius=float(pl.get("radius", 0.18)), height=t, sections=96
                )
        elif kind == "serving":
            key = None
            for k, spec in lib.SERVING_SURFACES.items():
                if pl["label"] == spec["label"]:
                    key = k
                    break
            if lib.SERVING_SURFACES.get(key, {}).get("kind") == "rect":
                mesh = trimesh.creation.box(extents=(0.32, 0.22, 0.016))
            else:
                mesh = trimesh.creation.cylinder(radius=0.155, height=0.02, sections=96)
        elif kind == "extra":
            mesh = _extra_mesh(pl)
            if mesh is None:
                r = _UTENSIL_RADIUS.get(pl.get("key", ""), 0.08)
                mesh = trimesh.creation.box(extents=(2 * r, 0.02, 0.006))
        else:
            mesh = _primitive_mesh(pl.get("shape", "blob"), pl.get("size", tuple()))

        if mesh.bounds is not None:
            mesh.apply_translation((0.0, 0.0, -mesh.bounds[0][2]))
        if abs(pl.get("rotz", 0.0)) > 1e-6:
            mesh.apply_transform(
                trimesh.transformations.rotation_matrix(math.radians(pl["rotz"]), [0, 0, 1])
            )
        x, y, z = pl.get("pos", (0.0, 0.0, 0.0))
        mesh.apply_translation((x, y, z))
        rgba = [int(_clamp(c, 0.0, 1.0) * 255) for c in pl.get("color", (0.72, 0.60, 0.45))] + [255]
        mesh.visual = trimesh.visual.TextureVisuals(
            material=trimesh.visual.material.PBRMaterial(
                baseColorFactor=rgba,
                metallicFactor=float(pl.get("metallic", 0.0)),
                roughnessFactor=float(pl.get("roughness", 0.5)),
            )
        )
        geom_name = pl.get("name", "part")
        scene.add_geometry(mesh, geom_name=geom_name, node_name=geom_name)
    return scene


# ---------------------------------------------------------------------------
# Backend 3 — procedural PBR texture bake (albedo + metallic/roughness maps)
# ---------------------------------------------------------------------------
#
# Everything here is generated with Pillow at compose time and baked straight into the
# GLB, so surfaces carry real material detail (crumb, glaze, latte art, seeds, flutes,
# metal brushing, wood grain) instead of one flat plastic colour per part.

_TEX_SIZE = 256
_TEX_CACHE: Dict[Any, Any] = {}
_TEX_CACHE_LIMIT = 48

# Sculta material name -> texture family.
_MATERIAL_FAMILY: Dict[str, str] = {
    "sponge": "crumb", "cake": "crumb", "brownie": "crumb", "muffin": "crumb",
    "bread": "crumb", "cookie": "crumb", "biscuit": "crumb", "crumb": "crumb",
    "pastry": "crumb", "dough": "crumb",
    "ganache": "glaze", "glaze": "glaze", "chocolate": "glaze", "fudge": "glaze",
    "custard": "glaze", "jam": "glaze", "sauce": "glaze", "caramel": "glaze",
    "honey": "glaze", "pudding": "glaze",
    "foam": "foam", "latte": "foam", "crema": "foam", "milk": "foam",
    "coffee": "drink", "espresso": "drink", "tea": "drink", "drink": "drink",
    "juice": "drink", "water": "drink", "smoothie": "drink",
    "strawberry": "berry", "berry": "berry", "raspberry": "berry", "cherry": "berry",
    "porcelain": "ceramic", "stoneware": "ceramic", "ceramic": "ceramic",
    "bowl": "ceramic", "plate": "ceramic", "saucer": "ceramic", "cup": "ceramic",
    "mug": "ceramic", "earthenware": "ceramic", "terracotta": "ceramic",
    "oak": "wood", "wood": "wood", "board": "wood", "walnut": "wood", "bamboo": "wood",
    "steel": "metal", "silver": "metal", "gold": "metal", "gold_rim": "metal",
    "brass": "metal", "metal": "metal", "copper": "metal", "chrome": "metal",
    "cream": "cream", "icing": "cream", "frosting": "cream", "butter": "cream",
    "yogurt": "cream", "mascarpone": "cream", "cheese": "cream",
    "nut": "nut", "almond": "nut", "peanut": "nut", "pistachio": "nut", "hazelnut": "nut",
    "glassware": "glass", "glass": "glass",
    "linen": "cloth", "napkin": "cloth", "cloth": "cloth",
    "slate": "stone", "stone": "stone", "granite": "stone",
}

# Part-name overrides: more specific than the shared material bucket.
_NAME_FAMILY: List[Tuple[str, str]] = [
    ("strawberry", "berry"), ("wooden_base", "wood"), ("napkin", "cloth"),
]

_FAMILY_ROUGHNESS: Dict[str, float] = {
    "crumb": 0.90, "glaze": 0.20, "foam": 0.52, "drink": 0.34, "berry": 0.42,
    "ceramic": 0.35, "wood": 0.66, "metal": 0.26, "cream": 0.32, "nut": 0.68,
    "cloth": 0.86, "stone": 0.55, "glass": 0.08, "default": 0.60,
}
_FAMILY_METALLIC: Dict[str, float] = {"metal": 0.45, "glass": 0.0}

# Ceramic is never blown-out pure white — warm off-white is the reference look.
_CERAMIC_OFFWHITE = (0.929, 0.910, 0.875)      # #ede8df


def _c255(v: float) -> int:
    return max(0, min(255, int(round(v))))


def _rgb255(color, scale: float = 1.0) -> Tuple[int, int, int]:
    r, g, b = (float(c) for c in tuple(color)[:3])
    return (_c255(r * 255.0 * scale), _c255(g * 255.0 * scale), _c255(b * 255.0 * scale))


def _shade(color, factor: float) -> Tuple[int, int, int]:
    return _rgb255(color, factor)


def _field(size: int, block: int, seed: int, amount: float) -> Any:
    """Coarse organic noise as an 8-bit ``L`` image (tiny image, upscaled)."""
    rnd = random.Random(seed)
    small = Image.new("L", (block, block))
    small.putdata([_c255(128 + rnd.uniform(-amount, amount)) for _ in range(block * block)])
    return small.resize((size, size), Image.BICUBIC)


def _modulate(img: Any, field: Any, strength: float) -> Any:
    """Multiply an image by a noise field so it gains ±``strength`` brightness."""
    table = [_c255(255.0 * (1.0 + strength * (v / 255.0 - 0.5) * 2.0)) for v in range(256)]
    shaped = field.point(table)
    if img.mode == "L":
        return ImageChops.multiply(img, shaped)
    return ImageChops.multiply(img, shaped.convert("RGB"))


def _speckles(size: int, seed: int, count: int, color, alpha: int,
              radius: Tuple[float, float] = (0.6, 2.0)) -> Any:
    """RGBA overlay of wrapped random dots (wraps horizontally so u=0/1 matches)."""
    layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    rnd = random.Random(seed)
    r, g, b = color
    for _ in range(count):
        rad = rnd.uniform(*radius)
        x = rnd.uniform(0.0, size)
        y = rnd.uniform(0.0, size)
        a = int(alpha * rnd.uniform(0.45, 1.0))
        for dx in (0.0, -size, size):
            xx = x + dx
            if -rad * 2 < xx < size + rad * 2:
                d.ellipse([xx - rad, y - rad, xx + rad, y + rad], fill=(r, g, b, a))
    return layer


def _over(base: Any, layer: Any) -> Any:
    return Image.alpha_composite(base.convert("RGBA"), layer).convert("RGB")


def _vertical_gradient(size: int, top, bottom) -> Any:
    strip = Image.new("RGB", (1, size))
    for y in range(size):
        t = y / max(1.0, size - 1.0)
        strip.putpixel((0, y), tuple(_c255(top[i] + (bottom[i] - top[i]) * t) for i in range(3)))
    return strip.resize((size, size), Image.BILINEAR)


def _palette_base(
    size: int,
    tones: Tuple[Tuple[float, float, float], ...],
    is_top: bool,
    seed: int,
) -> Any:
    """
    Multi-tone base albedo built from a REAL image palette: a smooth gradient/mottling
    blend across the darkest -> lightest tones of the item's own photo region, so a
    surface carries genuine colour variation (seared / toasted edge fading into a lighter
    interior, mottled mid-tones) instead of one flat fill.
    """
    n = len(tones)
    if n < 2:
        return Image.new("RGB", (size, size), _rgb255(tones[0] if tones else (0.5, 0.5, 0.5)))
    if np is not None:
        yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
        u = xx / max(1.0, size - 1.0)
        v = yy / max(1.0, size - 1.0)
        if is_top:
            rr = np.sqrt((u - 0.5) ** 2 + (v - 0.5) ** 2) * 2.0   # 0 centre -> ~1.4 corner
            t = np.clip(rr * 0.92, 0.0, 1.0)                      # darker cooked rim
        else:
            t = np.clip(v * 0.62 + 0.18 * np.sin(u * 6.283), 0.0, 1.0)
        rnd = random.Random(seed ^ 0x9E3779B9)
        for fa, fb, amp in ((3.0, 2.0, 0.16), (7.0, 5.0, 0.10), (13.0, 11.0, 0.06)):
            pa, pb = rnd.uniform(0.0, 6.283), rnd.uniform(0.0, 6.283)
            t = t + amp * (np.sin(u * fa * 6.283 + pa) * np.sin(v * fb * 6.283 + pb))
        t = np.clip(t, 0.0, 1.0)
        arr = np.array(tones, dtype=np.float32)                   # (n, 3)
        pos = t * (n - 1)
        i0 = np.clip(np.floor(pos), 0, n - 2).astype(np.int32)
        frac = (pos - i0)[..., None]
        lo = arr[i0]
        hi = arr[np.clip(i0 + 1, 0, n - 1)]
        rgb = lo * (1.0 - frac) + hi * frac
        return Image.fromarray((np.clip(rgb, 0.0, 1.0) * 255.0).astype(np.uint8), "RGB")
    # pure-Python fallback
    img = Image.new("RGB", (size, size))
    px = img.load()
    for y in range(size):
        v = y / max(1.0, size - 1.0)
        for x in range(size):
            u = x / max(1.0, size - 1.0)
            if is_top:
                rr = math.hypot(u - 0.5, v - 0.5) * 2.0
                t = min(1.0, rr * 0.92)
            else:
                t = min(1.0, max(0.0, v * 0.62 + 0.18 * math.sin(u * 6.283)))
            t = min(1.0, max(0.0, t + 0.16 * math.sin(u * 18.85) * math.sin(v * 12.57)))
            pos = t * (n - 1)
            i0 = max(0, min(n - 2, int(pos)))
            frac = pos - i0
            lo, hi = tones[i0], tones[i0 + 1]
            px[x, y] = tuple(_c255(lo[k] * (1.0 - frac) + hi[k] * frac) for k in range(3))
    return img



# ---------------------------------------------------------------------------
# Procedural NORMAL / BUMP maps — the detail that stops light from sliding across a
# mathematically smooth polygon. Every family gets a height field (porous crumbs,
# micro-bubbles in crema, fluted ceramic ridges, wood-grain pores, fruit flesh, brushed
# metal) which is differentiated into a tangent-space normal map and baked into the GLB.
# ---------------------------------------------------------------------------

# Relief strength per family (0 = perfectly smooth, 1 = strongly bumpy).
_FAMILY_NORMAL: Dict[str, float] = {
    "crumb": 0.95, "nut": 0.85, "foam": 0.70, "berry": 0.75, "cream": 0.55,
    "wood": 0.80, "ceramic": 0.55, "metal": 0.45, "stone": 0.70, "cloth": 0.80,
    "glaze": 0.22, "drink": 0.16, "glass": 0.04, "default": 0.45,
}


def _bump_speckles(size: int, seed: int, count: int, value: float, alpha: int,
                   radius: Tuple[float, float] = (0.6, 2.0)) -> Any:
    """Grey RGBA blobs used to raise/lower a height field (porosity, crumbs, bubbles)."""
    layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    rnd = random.Random(seed)
    v = _c255(value)
    for _ in range(count):
        rad = rnd.uniform(*radius)
        x = rnd.uniform(0.0, size)
        y = rnd.uniform(0.0, size)
        a = int(alpha * rnd.uniform(0.45, 1.0))
        for dx in (0.0, -size, size):
            xx = x + dx
            if -rad * 2 < xx < size + rad * 2:
                d.ellipse([xx - rad, y - rad, xx + rad, y + rad], fill=(v, v, v, a))
    return layer


def _height_over(base_l: Any, layer_rgba: Any) -> Any:
    return Image.alpha_composite(base_l.convert("RGBA"), layer_rgba).convert("L")


def _bump_field(family: str, mode: str, seed: int) -> Any:
    """Height (bump) field for one (family, projection): 128 = flat, >128 = raised."""
    S = _TEX_SIZE
    is_top = mode == "top"
    rnd = random.Random(seed ^ 0x5BD1E9)
    if family == "crumb":
        h = _field(S, 30, seed, 58)
        h = _height_over(h, _bump_speckles(S, seed + 1, 1500, 60, 210, (0.6, 2.2)))
        h = _height_over(h, _bump_speckles(S, seed + 2, 900, 200, 160, (0.5, 1.5)))
        if not is_top:
            d = ImageDraw.Draw(h)
            for i in range(5):
                y = int(S * (i + 0.5) / 5 + rnd.uniform(-6, 6))
                d.line([(0, y), (S, y)], fill=158, width=2)
    elif family == "foam":
        h = _field(S, 70, seed, 22)
        h = _height_over(h, _bump_speckles(S, seed + 3, 2600, 212, 185, (0.6, 1.8)))
    elif family == "glaze":
        h = ImageChops.blend(_field(S, 40, seed, 16), _field(S, 10, seed + 7, 34), 0.5)
    elif family == "drink":
        h = _field(S, 20, seed, 7)
        if is_top:                                   # soft meniscus near the cup wall
            ring = Image.new("L", (S, S), 128)
            ImageDraw.Draw(ring).ellipse(
                [S * 0.03, S * 0.03, S * 0.97, S * 0.97], outline=146, width=int(S * 0.06))
            h = ImageChops.blend(h, ring.filter(ImageFilter.GaussianBlur(4)), 0.5)
    elif family == "berry":
        h = _field(S, 26, seed, 40)
        h = _height_over(h, _bump_speckles(S, seed + 1, 40 if is_top else 70, 224, 235, (0.9, 2.0)))
    elif family == "ceramic":
        if is_top:
            h = _field(S, 30, seed, 20)
            ImageDraw.Draw(h).ellipse(               # raised inner-rim bevel
                [S * 0.08, S * 0.08, S * 0.92, S * 0.92], outline=150, width=int(S * 0.05))
            h = h.filter(ImageFilter.GaussianBlur(2))
        else:
            h = Image.new("L", (S, S), 128)
            band = S / 18.0
            d = ImageDraw.Draw(h)
            for i in range(18):
                d.rectangle([i * band, 0, i * band + band * 0.42, S], fill=154)
                d.rectangle([i * band + band * 0.62, 0, i * band + band * 0.94, S], fill=104)
            h = h.filter(ImageFilter.GaussianBlur(1.4))
    elif family == "wood":
        h = _field(S, 7, seed, 40)
        d = ImageDraw.Draw(h)
        for _ in range(46):
            shade = rnd.choice([104, 118, 148, 168])
            width = rnd.choice([1, 1, 2])
            amp = rnd.uniform(1.0, 4.0)
            phase = rnd.uniform(0.0, 6.283)
            freq = rnd.uniform(2.0, 5.0)
            if is_top:
                y0 = rnd.uniform(0, S)
                d.line([(x, y0 + math.sin(x / S * freq * math.pi + phase) * amp)
                        for x in range(0, S + 1, 8)], fill=shade, width=width)
            else:
                x0 = rnd.uniform(0, S)
                d.line([(x0 + math.sin(y / S * freq * math.pi + phase) * amp, y)
                        for y in range(0, S + 1, 8)], fill=shade, width=width)
        h = h.filter(ImageFilter.GaussianBlur(0.6))
    elif family == "metal":
        h = Image.new("L", (S, S), 128)
        d = ImageDraw.Draw(h)
        for _ in range(260):
            y = rnd.uniform(0, S)
            d.line([(0, y), (S, y + rnd.uniform(-1.5, 1.5))],
                   fill=128 + rnd.choice([-22, -12, 12, 22]), width=1)
        h = h.filter(ImageFilter.GaussianBlur(0.7))
    elif family == "cream":
        h = _field(S, 22, seed, 26)
        swirl = Image.new("L", (S, S), 128)
        ds = ImageDraw.Draw(swirl)
        for _ in range(12):
            rr = rnd.uniform(0.10, 0.50) * S
            cx, cy = rnd.uniform(0.2, 0.8) * S, rnd.uniform(0.2, 0.8) * S
            ds.arc([cx - rr, cy - rr * 0.6, cx + rr, cy + rr * 0.6],
                   rnd.uniform(0, 180), rnd.uniform(200, 340), fill=170, width=rnd.randint(2, 6))
        h = ImageChops.blend(h, swirl.filter(ImageFilter.GaussianBlur(4)), 0.5)
    elif family == "nut":
        h = _field(S, 12, seed, 60)
        h = _height_over(h, _bump_speckles(S, seed + 1, 900, 88, 150, (0.5, 1.6)))
    elif family == "cloth":
        h = Image.new("L", (S, S), 128)
        dw = ImageDraw.Draw(h)
        for i in range(0, S, 4):
            dw.line([(i, 0), (i, S)], fill=140, width=1)
            dw.line([(0, i), (S, i)], fill=116, width=1)
    elif family == "stone":
        h = _field(S, 24, seed, 55)
        h = _height_over(h, _bump_speckles(S, seed + 1, 800, 200, 80, (0.4, 1.2)))
    else:
        h = _field(S, 20, seed, 30)
    return h


def _normal_from_height(height: Any, strength: float = 2.4) -> Any:
    """Differentiate a height field into a tangent-space normal map (RGB)."""
    if np is not None:
        a = np.asarray(height, dtype=np.float32) / 255.0
        dx = np.roll(a, -1, axis=1) - np.roll(a, 1, axis=1)
        dy = np.roll(a, -1, axis=0) - np.roll(a, 1, axis=0)
        nx = -dx * strength
        ny = dy * strength
        nz = np.ones_like(a)
        ln = np.sqrt(nx * nx + ny * ny + nz * nz)
        rgb = np.stack([nx / ln * 0.5 + 0.5, ny / ln * 0.5 + 0.5, nz / ln * 0.5 + 0.5], axis=-1)
        return Image.fromarray((np.clip(rgb, 0.0, 1.0) * 255.0).astype(np.uint8), "RGB")
    w, h = height.size                                   # pure-Python fallback
    px = height.load()
    out = Image.new("RGB", (w, h))
    op = out.load()
    for y in range(h):
        for x in range(w):
            dx = (px[(x + 1) % w, y] - px[(x - 1) % w, y]) / 255.0 * strength
            dy = (px[x, (y + 1) % h] - px[x, (y - 1) % h]) / 255.0 * strength
            ln = math.sqrt(dx * dx + dy * dy + 1.0) or 1.0
            op[x, y] = (_c255((-dx / ln * 0.5 + 0.5) * 255),
                        _c255((dy / ln * 0.5 + 0.5) * 255),
                        _c255((1.0 / ln * 0.5 + 0.5) * 255))
    return out


def _paint_family(
    family: str,
    mode: str,
    color: Tuple[float, float, float],
    roughness: float,
    metallic: float,
    seed: int,
    palette: Optional[Tuple[Tuple[float, float, float], ...]] = None,
) -> Tuple[Any, Any]:
    """Paint one (family, projection) pair -> (albedo RGB image, roughness L image)."""
    S = _TEX_SIZE
    is_top = mode == "top"
    rnd = random.Random(seed)
    col = tuple(float(c) for c in color[:3])
    # Multi-tone base: when the item carries a real image palette, paint the albedo from
    # a gradient/mottling blend across the palette tones (dark cooked rim -> lighter
    # interior) instead of a single constant fill. Family micro-detail is layered on top.
    tones = palette if (palette and family in _PALETTE_FAMILIES) else None
    if tones:
        base = _palette_base(S, tones, is_top, seed)
        dk = _rgb255(tuple(tones[0]))
        lt = _rgb255(tuple(tones[-1]))
        md = _rgb255(tuple(tones[len(tones) // 2]))
    else:
        base = Image.new("RGB", (S, S), _rgb255(col))
        dk = _shade(col, 0.52)
        lt = _shade(col, 1.42)
        md = _rgb255(col)
    rough = Image.new("L", (S, S), _c255(roughness * 255.0))

    if family == "crumb":
        # dense matte crumb with darker pores + lighter baked crumbs
        base = _modulate(base, _field(S, 26, seed, 58), 0.22)
        dark = dk
        light = lt
        base = _over(base, _speckles(S, seed + 1, 1500, dark, 105, (0.6, 2.2)))
        base = _over(base, _speckles(S, seed + 2, 950, light, 95, (0.5, 1.5)))
        base = _over(base, _speckles(S, seed + 3, 120, dark, 70, (2.0, 4.2)))
        if not is_top:                                  # visible bake layers on the cut side
            d = ImageDraw.Draw(base)
            for i in range(5):
                y = int(S * (i + 0.5) / 5 + rnd.uniform(-7, 7))
                d.line([(0, y), (S, y)], fill=lt, width=2)
        rough = _modulate(rough, _field(S, 16, seed + 5, 70), 0.09)

    elif family == "glaze":
        # glossy chocolate / custard: soft broad swirls, low roughness
        swirl = Image.new("L", (S, S), 128)
        ds = ImageDraw.Draw(swirl)
        for _ in range(20):
            rr = rnd.uniform(0.08, 0.55) * S
            cx, cy = rnd.uniform(0, S), rnd.uniform(0, S)
            ds.ellipse([cx - rr, cy - rr * 0.45, cx + rr, cy + rr * 0.45],
                       outline=_c255(128 + rnd.choice([-46, 46])), width=rnd.randint(2, 9))
        swirl = swirl.filter(ImageFilter.GaussianBlur(6))
        base = _modulate(base, swirl, 0.32 if is_top else 0.20)
        rough = _modulate(rough, swirl, 0.28)
        if is_top:                                      # fine powdered-sugar dusting
            base = _over(base, _speckles(S, seed + 9, 420, (255, 250, 242), 46, (0.5, 1.2)))

    elif family == "foam":
        if is_top:
            # crema with a poured latte-art heart (cappuccino reference look)
            base = Image.new("RGB", (S, S), (150, 96, 54))
            base = _modulate(base, _field(S, 12, seed, 42), 0.16)
            d = ImageDraw.Draw(base)
            cx = cy = S // 2
            for i, rr in enumerate((0.22, 0.30, 0.38, 0.46)):
                ring = (198, 150, 100) if i % 2 == 0 else (170, 116, 70)
                d.ellipse([cx - rr * S, cy - rr * S, cx + rr * S, cy + rr * S],
                          outline=ring, width=3)
            mask = Image.new("L", (S, S), 0)
            dm = ImageDraw.Draw(mask)
            r = 0.115 * S
            dm.ellipse([cx - 0.125 * S - r, cy - 0.105 * S - r,
                        cx - 0.125 * S + r, cy - 0.105 * S + r], fill=255)
            dm.ellipse([cx + 0.125 * S - r, cy - 0.105 * S - r,
                        cx + 0.125 * S + r, cy - 0.105 * S + r], fill=255)
            dm.polygon([(cx - 0.240 * S, cy - 0.100 * S),
                        (cx + 0.240 * S, cy - 0.100 * S),
                        (cx, cy + 0.280 * S)], fill=255)
            mask = mask.filter(ImageFilter.GaussianBlur(3))
            base.paste(Image.new("RGB", (S, S), (247, 241, 229)), (0, 0), mask)
            rough = _modulate(rough, _field(S, 14, seed + 7, 40), 0.10)
        else:
            base = _vertical_gradient(S, _shade(col, 0.86), _shade(col, 1.18))
            base = _modulate(base, _field(S, 10, seed, 34), 0.14)

    elif family == "drink":
        if is_top:
            # crema ring fading into the dark liquid surface
            base = Image.new("RGB", (S, S), _shade(col, 0.72))
            d = ImageDraw.Draw(base)
            for i, rr in enumerate((0.30, 0.38, 0.45, 0.49)):
                shade = _shade(col, 1.05 + i * 0.14)
                d.ellipse([S / 2 - rr * S, S / 2 - rr * S, S / 2 + rr * S, S / 2 + rr * S],
                          outline=shade, width=6)
            base = base.filter(ImageFilter.GaussianBlur(4))
        else:
            base = _vertical_gradient(S, _shade(col, 0.78), _shade(col, 1.06))
        base = _modulate(base, _field(S, 14, seed, 26), 0.09)
        rough = _modulate(rough, _field(S, 12, seed + 3, 30), 0.06)

    elif family == "berry":
        if is_top:
            # sliced strawberry: pale pink-white flesh inside a red seeded skin ring
            base = Image.new("RGB", (S, S), (240, 209, 210))
            base = _modulate(base, _field(S, 18, seed, 30), 0.10)
            d = ImageDraw.Draw(base)
            d.ellipse([S * 0.02, S * 0.02, S * 0.98, S * 0.98], outline=(196, 44, 48), width=int(S * 0.11))
            d.ellipse([S * 0.17, S * 0.17, S * 0.83, S * 0.83], outline=(226, 178, 178), width=2)
            base = _over(base, _speckles(S, seed + 1, 26, (255, 238, 170), 220, (1.0, 2.0)))
            rough = _modulate(rough, _field(S, 18, seed + 2, 30), 0.10)
        else:
            base = _vertical_gradient(S, _shade(col, 0.74), _shade(col, 1.16))
            base = _modulate(base, _field(S, 20, seed, 34), 0.12)
            seeds = Image.new("RGBA", (S, S), (0, 0, 0, 0))
            ds = ImageDraw.Draw(seeds)
            rnd2 = random.Random(seed + 11)
            for _ in range(52):
                x, y = rnd2.uniform(0, S), rnd2.uniform(0, S)
                rad = rnd2.uniform(1.1, 1.9)
                for dx in (0.0, -S, S):
                    ds.ellipse([x + dx - rad * 1.6, y - rad, x + dx + rad * 1.6, y + rad],
                               fill=(255, 233, 168, 235))
            base = _over(base, seeds)

    elif family == "ceramic":
        cw = _CERAMIC_OFFWHITE if min(col) >= 0.90 else col
        base = Image.new("RGB", (S, S), _rgb255(cw))
        base = _modulate(base, _field(S, 22, seed, 32), 0.09)
        if is_top:
            d = ImageDraw.Draw(base)
            for rr in (0.20, 0.32, 0.44):
                d.ellipse([S / 2 - rr * S, S / 2 - rr * S, S / 2 + rr * S, S / 2 + rr * S],
                          outline=_shade(cw, 0.955), width=2)
        else:
            # vertical flutes — the ribbed stoneware mugs in the reference photo
            d = ImageDraw.Draw(base)
            flutes = 18
            band = S / flutes
            for i in range(flutes):
                d.rectangle([i * band, 0, i * band + band * 0.42, S], fill=_shade(cw, 1.035))
            base = base.filter(ImageFilter.GaussianBlur(1.6))
        base = _over(base, _speckles(S, seed + 4, 320, _shade(cw, 0.90), 26, (0.4, 1.1)))
        rough = _modulate(rough, _field(S, 18, seed + 9, 42), 0.10)

    elif family == "wood":
        base = _modulate(base, _field(S, 6, seed, 46), 0.18)
        d = ImageDraw.Draw(base)
        for _ in range(46):
            shade = _shade(col, rnd.uniform(0.76, 1.20))
            width = rnd.choice([1, 1, 2, 3])
            amp = rnd.uniform(1.0, 5.0)
            phase = rnd.uniform(0.0, 6.283)
            freq = rnd.uniform(2.0, 5.0)
            if is_top:                                  # grain runs along the board
                y0 = rnd.uniform(0, S)
                d.line([(x, y0 + math.sin(x / S * freq * math.pi + phase) * amp)
                        for x in range(0, S + 1, 8)], fill=shade, width=width)
            else:                                       # vertical grain on the cut edge
                x0 = rnd.uniform(0, S)
                d.line([(x0 + math.sin(y / S * freq * math.pi + phase) * amp, y)
                        for y in range(0, S + 1, 8)], fill=shade, width=width)
        for _ in range(2):                               # two knots
            kx, ky = rnd.uniform(0, S), rnd.uniform(0, S)
            for j in range(3):
                rx, ry = 8 + j * 6, 5 + j * 4
                d.ellipse([kx - rx, ky - ry, kx + rx, ky + ry],
                          outline=_shade(col, 0.62), width=1)
        base = base.filter(ImageFilter.GaussianBlur(0.6))
        rough = _modulate(rough, _field(S, 8, seed + 4, 52), 0.12)

    elif family == "metal":
        brushed = Image.new("L", (S, S), 128)
        db = ImageDraw.Draw(brushed)
        for _ in range(260):
            y = rnd.uniform(0, S)
            db.line([(0, y), (S, y + rnd.uniform(-1.5, 1.5))],
                    fill=_c255(128 + rnd.choice([-32, -18, 18, 32])), width=1)
        brushed = brushed.filter(ImageFilter.GaussianBlur(0.7))
        base = _modulate(base, brushed, 0.20)
        rough = _modulate(rough, brushed, 0.20)
        if not is_top:
            base = base.transpose(Image.ROTATE_90)
            rough = rough.transpose(Image.ROTATE_90)

    elif family == "cream":
        base = _modulate(base, _field(S, 20, seed, 24), 0.12)
        swirl = Image.new("L", (S, S), 128)
        ds = ImageDraw.Draw(swirl)
        for _ in range(12):
            rr = rnd.uniform(0.10, 0.50) * S
            cx, cy = rnd.uniform(0.2, 0.8) * S, rnd.uniform(0.2, 0.8) * S
            ds.arc([cx - rr, cy - rr * 0.6, cx + rr, cy + rr * 0.6],
                   rnd.uniform(0, 180), rnd.uniform(200, 340),
                   fill=200, width=rnd.randint(2, 6))
        swirl = swirl.filter(ImageFilter.GaussianBlur(4))
        base = _modulate(base, swirl, 0.16)
        rough = _modulate(rough, swirl, 0.16)
        # scattered icing-sugar / crumb dust so cream never reads as one flat surface
        base = _over(base, _speckles(S, seed + 6, 300, (255, 252, 246), 40, (0.5, 1.1)))
        base = _over(base, _speckles(S, seed + 8, 90, _shade(col, 0.82), 60, (0.5, 1.3)))

    elif family == "nut":
        base = _modulate(base, _field(S, 10, seed, 52), 0.20)
        base = _over(base, _speckles(S, seed + 1, 520, dk, 90, (0.5, 1.6)))

    elif family == "cloth":
        weave = Image.new("L", (S, S), 128)
        dw = ImageDraw.Draw(weave)
        for i in range(0, S, 4):
            dw.line([(i, 0), (i, S)], fill=142, width=1)
            dw.line([(0, i), (S, i)], fill=114, width=1)
        base = _modulate(base, weave, 0.16)
        rough = _modulate(rough, weave, 0.10)

    elif family == "stone":
        base = _modulate(base, _field(S, 24, seed, 60), 0.22)
        base = _over(base, _speckles(S, seed + 1, 700, (255, 255, 255), 24, (0.4, 1.2)))

    elif family == "glass":
        base = Image.new("RGB", (S, S), _rgb255(col, 1.18))
        base = _modulate(base, _field(S, 12, seed, 22), 0.08)
        rough = Image.new("L", (S, S), _c255(min(roughness, 0.12) * 255))

    else:
        base = _modulate(base, _field(S, 16, seed, 34), 0.14)
        # generic food: darker + lighter mottling so no surface is one flat colour
        base = _over(base, _speckles(S, seed + 21, 130, dk, 26, (1.4, 3.2)))
        base = _over(base, _speckles(S, seed + 22, 90, lt, 22, (1.0, 2.4)))

    # Spatially varying sheen: matte dry patches vs glossy wet / glazed / saucy areas, so
    # an object never carries one uniform roughness number across its whole surface.
    rough = _modulate(rough, _field(S, 9, seed + 31, 46), 0.13)

    # Vary roughness WITHIN the same object (one flat number per material looks CG):
    # glazed / cream / foamy tops read glossier than their matte sides, a porous crumb
    # side is duller than its top, and a ceramic well catches a sharper highlight than
    # its satin rim.
    if is_top and family in ("glaze", "cream", "foam"):
        rough = rough.point(lambda v: _c255(v * 0.82))
    if is_top and family == "ceramic":
        rough = rough.point(lambda v: _c255(v * 0.90))
    if (not is_top) and family in ("crumb", "nut"):
        rough = rough.point(lambda v: _c255(v * 1.06))

    return base, rough


def _texture_pair(
    family: str,
    mode: str,
    color,
    roughness: float,
    metallic: float,
    palette: Optional[Tuple[Tuple[float, float, float], ...]] = None,
) -> Any:
    """Cached (albedo, metallicRoughness, normal) texture set for one material instance."""
    # A compact, hashable signature of the multi-tone palette so two items that share a
    # family/colour/roughness but carry different image palettes still get distinct bakes.
    pal_sig = (
        tuple(tuple(round(float(v), 3) for v in t[:3]) for t in palette)
        if palette else ()
    )
    key = (
        family, mode,
        tuple(round(float(c), 3) for c in tuple(color)[:3]),
        round(float(roughness), 2), round(float(metallic), 2),
        pal_sig,
    )
    cached = _TEX_CACHE.get(key)
    if cached is not None:
        return cached
    seed = abs(zlib.crc32(
        ("%s|%s|%s|%.2f|%.2f|%s" % (family, mode, key[2], key[3], key[4], pal_sig)).encode("utf-8")
    ))
    albedo, rough_l = _paint_family(family, mode, tuple(color), roughness, metallic, seed, palette)
    mr = Image.merge("RGB", (
        Image.new("L", rough_l.size, 255),                  # R = occlusion
        rough_l,                                            # G = roughness
        Image.new("L", rough_l.size, _c255(metallic * 255.0)),  # B = metallic
    ))
    # Procedural normal/bump map so light catches real surface relief.
    bump = _bump_field(family, mode, seed)
    normal = _normal_from_height(bump, 1.1 + 2.4 * _FAMILY_NORMAL.get(family, 0.45))
    pair = (albedo, mr, normal)
    if len(_TEX_CACHE) < _TEX_CACHE_LIMIT:
        _TEX_CACHE[key] = pair
    return pair


def _family_for(name: str, geom: Any, pl: Optional[Dict[str, Any]]) -> str:
    raw = ""
    if pl and pl.get("material"):
        raw = str(pl["material"])
    else:
        try:
            raw = str(getattr(geom.visual.material, "name", "") or "")
        except Exception:
            raw = ""
    fam = _MATERIAL_FAMILY.get(raw.strip().lower())
    lowered = (name or "").lower()
    for keyword, override in _NAME_FAMILY:
        if keyword in lowered:
            fam = override
            break
    return fam or "default"


def _placement_color(pl: Optional[Dict[str, Any]], geom: Any) -> Tuple[float, float, float]:
    if pl and pl.get("color"):
        try:
            return tuple(float(c) for c in tuple(pl["color"])[:3])  # type: ignore[return-value]
        except Exception:
            pass
    try:
        bcf = getattr(geom.visual.material, "baseColorFactor", None)
        if bcf is not None:
            vals = [float(v) for v in list(bcf)]
            if vals and max(vals[:3]) > 1.0:
                return tuple(v / 255.0 for v in vals[:3])  # type: ignore[return-value]
            return tuple(vals[:3])  # type: ignore[return-value]
    except Exception:
        pass
    return (0.72, 0.58, 0.42)


# Families that paint real multi-tone colour from the image palette. Rigid / naturally
# single-tone materials (ceramic, glass, metal, wood, stone, cloth) keep their own
# physically-correct off-white / grain look so a plate never blows out and wood stays
# wood.
_PALETTE_FAMILIES = {"crumb", "glaze", "foam", "cream", "berry", "nut", "drink", "default"}


def _placement_palette(
    pl: Optional[Dict[str, Any]],
) -> Optional[Tuple[Tuple[float, float, float], ...]]:
    """
    Parse the multi-tone palette attached to a placement (a list of RGB triples, either
    0-255 or 0-1, dark -> light) into normalised float tones. Returns ``None`` when no
    usable palette is present so the single-colour path is kept intact.
    """
    if not pl:
        return None
    raw = pl.get("palette")
    if not isinstance(raw, (list, tuple)) or len(raw) < 2:
        return None
    tones: List[Tuple[float, float, float]] = []
    for c in raw:
        try:
            vals = [float(v) for v in tuple(c)[:3]]
        except Exception:
            continue
        if len(vals) < 3:
            continue
        if max(vals) > 1.0:
            vals = [v / 255.0 for v in vals]
        tones.append(tuple(_clamp(v, 0.0, 1.0) for v in vals))  # type: ignore[arg-type]
    if len(tones) < 2:
        return None
    tones.sort(key=lambda t: 0.299 * t[0] + 0.587 * t[1] + 0.114 * t[2])
    return tuple(tones)



def _uv_project(mesh: Any, mode: str, world_scale: Optional[float] = None) -> Any:
    """
    UV set for a mesh: planar top-down projection or a cylindrical wrap.

    ``world_scale`` is the world-space size one full 0..1 texture tile should cover.
    When it is supplied the *same* scale is used for both the top and the rim, so a
    round board's wood grain keeps a constant density as it wraps over the curved
    edge instead of being stretched along the thin rim (the classic "smeared grain"
    artefact). UVs are allowed outside 0..1 in that case — the baked textures tile.
    """
    verts = mesh.vertices
    lo, hi = mesh.bounds
    cx, cy = (lo[0] + hi[0]) * 0.5, (lo[1] + hi[1]) * 0.5
    uv = np.zeros((len(verts), 2), dtype=np.float64)
    if mode == "top":
        span = float(world_scale) if world_scale else max(hi[0] - lo[0], hi[1] - lo[1], 1e-6)
        uv[:, 0] = (verts[:, 0] - cx) / span + 0.5
        uv[:, 1] = (verts[:, 1] - cy) / span + 0.5
        return np.clip(uv, 0.0, 1.0)
    if world_scale:
        # World-consistent cylindrical wrap: horizontal coordinate is the arc length
        # around the axis, vertical is the height — both divided by the SAME scale the
        # top face uses, so the two regions match at the edge and nothing stretches.
        radius = np.hypot(verts[:, 0] - cx, verts[:, 1] - cy).max()
        radius = float(radius) if np.isfinite(radius) and radius > 1e-9 else 1e-9
        ang = np.arctan2(verts[:, 1] - cy, verts[:, 0] - cx)
        uv[:, 0] = (ang / (2.0 * math.pi)) * (2.0 * math.pi * radius) / world_scale + 0.5
        uv[:, 1] = (verts[:, 2] - lo[2]) / world_scale + 0.5
        return uv
    span = max(hi[2] - lo[2], 1e-6)
    uv[:, 0] = np.arctan2(verts[:, 1] - cy, verts[:, 0] - cx) / (2.0 * math.pi) + 0.5
    uv[:, 1] = (verts[:, 2] - lo[2]) / span
    return np.clip(uv, 0.0, 1.0)


def _split_mesh(geom: Any) -> Dict[str, Any]:
    """Split a solid into its facing-up/down 'top' faces and its 'side' faces."""
    try:
        nz = geom.face_normals[:, 2]
    except Exception:
        return {"top": geom}
    flat = np.abs(nz) >= 0.45
    n_flat = int(flat.sum())
    n_side = int(len(flat) - n_flat)
    if n_flat < 6 or n_side < 6:
        return {"top" if n_flat >= n_side else "side": geom}
    out: Dict[str, Any] = {}
    for key, mask in (("top", flat), ("side", ~flat)):
        try:
            sub = geom.submesh([np.nonzero(mask)[0]], append=True)
        except Exception:
            continue
        if sub is not None and len(sub.faces):
            out[key] = sub
    return out or {"top": geom}


def _material_spec(pl: Optional[Dict[str, Any]], geom: Any, family: str) -> Dict[str, Any]:
    rough = _FAMILY_ROUGHNESS.get(family, 0.55)
    metal = _FAMILY_METALLIC.get(family, 0.0)
    alpha = 1.0
    double_sided = False
    alpha_mode = None
    if pl:
        if pl.get("roughness") is not None:
            rough = float(pl["roughness"])
        if pl.get("metallic") is not None:
            metal = float(pl["metallic"])
        if pl.get("alpha") is not None:
            alpha = float(pl["alpha"])
    try:
        src = geom.visual.material
        double_sided = bool(getattr(src, "doubleSided", False))
        alpha_mode = getattr(src, "alphaMode", None)
        bcf = getattr(src, "baseColorFactor", None)
        if bcf is not None and len(list(bcf)) == 4:
            a = float(list(bcf)[3])
            alpha = a / 255.0 if a > 1.0 else a
    except Exception:
        pass
    if family == "glass":
        rough = min(rough, 0.12)
    color = _placement_color(pl, geom)
    if family == "ceramic" and min(color) >= 0.90:
        color = _CERAMIC_OFFWHITE
    return {
        "family": family, "color": color, "roughness": rough, "metallic": metal,
        "alpha": alpha, "double_sided": double_sided, "alpha_mode": alpha_mode,
        "palette": _placement_palette(pl),
    }


def _build_pbr_material(spec: Dict[str, Any], mode: str) -> Any:
    albedo, mr, normal = _texture_pair(
        spec["family"], mode, spec["color"], spec["roughness"], spec["metallic"],
        spec.get("palette"),
    )
    kwargs = dict(
        name=f'{spec["family"]}-{mode}',
        baseColorFactor=[255, 255, 255, _c255(float(spec["alpha"]) * 255.0)],
        metallicFactor=1.0,
        roughnessFactor=1.0,
        baseColorTexture=albedo,
        metallicRoughnessTexture=mr,
        doubleSided=bool(spec["double_sided"]),
        alphaMode=spec["alpha_mode"],
    )
    try:                                    # normal/bump map (falls back if unsupported)
        return trimesh.visual.material.PBRMaterial(normalTexture=normal, **kwargs)
    except Exception:
        return trimesh.visual.material.PBRMaterial(**kwargs)


# Organic food families get a real deform pass (not just micro-jitter): the mesh is
# optionally subdivided so it can carry detail, then displaced with multi-octave noise so
# its silhouette and surface read as naturally formed rather than CAD-machined. Thin /
# flat components additionally get a ruffled, slightly curled contour so layered items
# look hand-made instead of ruler-straight. Rigid ceramics / glass / metal stay crisp.
_ORGANIC_FAMILIES = {"crumb", "glaze", "foam", "cream", "berry", "nut", "drink", "default"}
_JITTER_AMP: Dict[str, float] = {
    "crumb": 0.034, "glaze": 0.018, "foam": 0.010, "cream": 0.030, "berry": 0.028,
    "nut": 0.034, "drink": 0.006, "default": 0.024,
}
_ORGANIC_MIN_VERTS = 900       # subdivide coarse meshes up to this so waves are visible
_ORGANIC_MAX_VERTS = 60000     # hard cap so the GLB / bake stays reasonable


def _subdivide_to(mesh: Any, target: int) -> Any:
    """Loop-subdivide a mesh until it has at least ``target`` vertices (bounded)."""
    if np is None or trimesh is None:
        return mesh
    try:
        remesh = getattr(trimesh, "remesh", None)
        subdivide = getattr(remesh, "subdivide", None) if remesh is not None else None
        if subdivide is None:
            return mesh
        v, f = np.asarray(mesh.vertices), np.asarray(mesh.faces)
        if len(v) >= target or len(v) >= _ORGANIC_MAX_VERTS:
            return mesh
        for _ in range(5):
            if len(v) >= target or len(v) >= _ORGANIC_MAX_VERTS:
                break
            v, f = subdivide(v, f)
        if len(v) == len(mesh.vertices):
            return mesh
        return trimesh.Trimesh(vertices=v, faces=f, process=False)
    except Exception:
        return mesh


def _jitter_mesh(mesh: Any, family: str) -> Any:
    """
    Universally deform an organic food solid so it never reads as a raw flat primitive.

    * Coarse meshes are subdivided first so wave detail has somewhere to live.
    * Vertices are displaced along their normals with multi-octave smooth noise, giving
      soft edges and a naturally irregular surface instead of mathematically perfect
      planes / spheres / cylinders. The displacement is faded to zero at the base so the
      item keeps a flat footprint and stays flush on its support.
    * Thin / flat components (layers, leaves, garnish, slabs) additionally get a ruffled,
      slightly curled contour with a gentle outer overhang — an undulating hand-formed
      edge rather than a ruler-straight horizontal slab.

    Returns the (possibly re-subdivided) mesh so the caller can keep using it.
    """
    if np is None or trimesh is None or family not in _ORGANIC_FAMILIES:
        return mesh
    try:
        mesh = _subdivide_to(mesh, _ORGANIC_MIN_VERTS)
        v = np.asarray(mesh.vertices, dtype=np.float64)
        if v is None or len(v) == 0:
            return mesh
        lo = np.min(v, axis=0)
        hi = np.max(v, axis=0)
        dims = hi - lo
        span = float(np.max(dims))
        if span <= 1e-9:
            return mesh
        cx, cy = (lo[0] + hi[0]) * 0.5, (lo[1] + hi[1]) * 0.5
        amp = _JITTER_AMP.get(family, 0.024) * span

        x, y, z = v[:, 0], v[:, 1], v[:, 2]
        # multi-octave smooth noise -> natural waviness across surface + silhouette
        n = (np.sin(x * 41.0 + y * 27.0 + z * 17.0)
             + 0.55 * np.sin(x * 13.0 - y * 31.0 + z * 23.0)
             + 0.32 * np.sin(x * 79.0 + y * 53.0 + z * 61.0)) / 1.87
        hfrac = (z - lo[2]) / max(float(dims[2]), 1e-9)
        fade = np.clip(hfrac * 2.2, 0.0, 1.0)          # keep a flat footprint at the base

        try:
            nrm = np.asarray(mesh.vertex_normals, dtype=np.float64)
        except Exception:
            nrm = None
        disp = (n * fade * amp)[:, None]
        if nrm is not None and len(nrm) == len(v):
            v = v + nrm * disp
        else:
            v = v + disp * np.array([0.6, 0.6, 1.0])

        # Thin / flat components: ruffle the contour (undulating edge + slight curl +
        # natural overhang) so a layer / leaf / garnish is never a straight-edged slab.
        thin = dims[2] <= max(0.42 * max(dims[0], dims[1]), 1e-9)
        if thin and max(dims[0], dims[1]) > 1e-6:
            dx, dy = x - cx, y - cy
            r = np.sqrt(dx * dx + dy * dy)
            rmax = max(float(np.max(r)), 1e-9)
            edge = np.clip(r / rmax, 0.0, 1.0)
            th = np.arctan2(dy, dx)
            lob = 3.0 + 3.0 * (0.5 + 0.5 * np.sin(cx * 7.0 + cy * 5.0))    # 3-6 lobes
            wave = (0.6 * np.sin(lob * th + 1.3 * z * 30.0)
                    + 0.4 * np.sin((lob + 2.0) * th - 1.1 * z * 18.0))
            rr = wave * edge * amp * 1.5
            with np.errstate(invalid="ignore", divide="ignore"):
                ux = np.where(r > 1e-9, dx / r, 0.0)
                uy = np.where(r > 1e-9, dy / r, 0.0)
            v[:, 0] += ux * rr
            v[:, 1] += uy * rr
            v[:, 2] += (edge ** 2) * np.sin(lob * th + 0.7) * amp * 0.8 * fade

        mesh.vertices = v
        return mesh
    except Exception:
        return mesh


def bake_pbr_textures(
    glb_bytes: bytes,
    placements: List[Dict[str, Any]],
) -> Tuple[bytes, int]:
    """
    Bake procedural albedo + metallic/roughness + normal textures (and a little organic
    micro-displacement) into every mesh of a GLB.

    Returns ``(glb_bytes, textured_mesh_count)``. Never raises: on any problem the
    original (complete) GLB is returned unchanged so a model always exists.
    """
    if trimesh is None or np is None or Image is None or ImageDraw is None:
        return glb_bytes, 0
    try:
        loaded = trimesh.load(io.BytesIO(glb_bytes), file_type="glb", process=False)
        if isinstance(loaded, trimesh.Scene):
            scene_in = loaded
        elif isinstance(loaded, trimesh.Trimesh):
            scene_in = trimesh.Scene()
            scene_in.add_geometry(loaded, geom_name="part_0", node_name="part_0")
        else:
            return glb_bytes, 0
    except Exception:
        return glb_bytes, 0

    by_name: Dict[str, Dict[str, Any]] = {}
    for pl in placements:
        name = pl.get("name")
        if name:
            by_name[str(name)] = pl

    scene_out = trimesh.Scene()
    cache: Dict[Any, Any] = {}
    textured = 0
    try:
        for node in list(scene_in.graph.nodes):
            try:
                transform, geom_name = scene_in.graph.get(node)
            except Exception:
                continue
            if not geom_name or geom_name not in scene_in.geometry:
                continue
            geom = scene_in.geometry[geom_name]
            if geom.is_empty or not len(geom.faces):
                continue
            pl = by_name.get(str(geom_name))
            family = _family_for(str(geom_name), geom, pl)
            spec = _material_spec(pl, geom, family)
            geom = _jitter_mesh(geom, family)          # soften organic food silhouettes
            groups = _split_mesh(geom)
            # Rigid, single-tone solids (a wooden board, a plate, a slate) are mapped
            # with one shared world scale across their top AND their rim so grain /
            # glazing never stretches around the curved edge.
            world_scale: Optional[float] = None
            if family in ("wood", "ceramic", "metal", "stone", "glass"):
                b = geom.bounds
                if b is not None:
                    world_scale = float(max(b[1][0] - b[0][0], b[1][1] - b[0][1], 1e-6))
            _pal = spec.get("palette")
            pal_key = tuple(tuple(round(v, 3) for v in t[:3]) for t in _pal) if _pal else ()
            for mode, sub in groups.items():
                key = (family, mode, tuple(round(c, 3) for c in spec["color"]),
                       round(spec["roughness"], 2), round(spec["metallic"], 2),
                       round(float(spec["alpha"]), 2), pal_key)
                material = cache.get(key)
                if material is None:
                    material = _build_pbr_material(spec, mode)
                    cache[key] = material
                sub.visual = trimesh.visual.TextureVisuals(
                    uv=_uv_project(sub, mode, world_scale), material=material
                )
                if len(groups) == 1:
                    scene_out.add_geometry(sub, geom_name=str(geom_name),
                                           node_name=str(node), transform=transform)
                else:
                    scene_out.add_geometry(sub, geom_name=f"{geom_name}__{mode}",
                                           node_name=f"{node}__{mode}", transform=transform)
                textured += 1
        if not len(scene_out.geometry):
            return glb_bytes, 0
        data = scene_out.export(file_type="glb")
    except Exception:
        return glb_bytes, 0
    if not data or len(data) < 64:
        return glb_bytes, 0
    return data, textured


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------


def _source_image_bytes(spec: Dict[str, Any]) -> Tuple[Optional[bytes], Optional[str]]:
    """
    Load the source photo a spec refers to (uploaded ``/uploads/...`` file or a data
    URL), so the free Image-to-3D front stage can be offered it. Never raises.
    """
    import base64

    ref = spec.get("image") or spec.get("image_url") or spec.get("source_image")
    if not isinstance(ref, str) or not ref.strip():
        return None, None
    ref = ref.strip()
    try:
        if ref.startswith("data:"):
            head, _, payload = ref.partition(",")
            ext = ".png" if "png" in head else ".jpg"
            return base64.b64decode(payload), f"source{ext}"
        name = Path(ref.split("?")[0]).name
        path = UPLOADS_DIR / name
        if path.exists() and path.is_file():
            return path.read_bytes(), name or "source.jpg"
    except Exception:
        return None, None
    return None, None


# ---------------------------------------------------------------------------
# Object isolation — crop ONE detected item out of the uploaded photo
# ---------------------------------------------------------------------------
#
# Before a photo goes to a free/open-source Image-to-3D generator we isolate the single
# item the mesh is meant to represent: crop it out with its detected bounding box, strip
# the surrounding background (rembg, when installed — 100% open source) and re-centre it
# on a square canvas. That way background clutter, walls and neighbouring dishes can
# never leak into the generated geometry or its texture.

_ISOLATE_PAD = 0.12          # fractional padding grown around the detected bbox
_ISOLATE_CANVAS = 768        # square canvas size fed to the generator


def _image_to_3d_enabled() -> bool:
    """True unless the caller explicitly disabled the Image-to-3D front stage."""
    return str(os.environ.get("DISH_IMAGE_TO_3D", "1")).strip().lower() not in (
        "0", "false", "no", "off",
    )


def _rembg_enabled() -> bool:
    """Background stripping (segmentation) is on by default; opt out with the env var."""
    return str(os.environ.get("DISH_ISOLATE_REMBG", "1")).strip().lower() not in (
        "0", "false", "no", "off",
    )


def _refine_bbox(box: Any) -> Optional[Tuple[float, float, float, float]]:
    """Validate a normalised ``[x0, y0, x1, y1]`` bbox and return it ordered/clamped."""
    try:
        x0, y0, x1, y1 = (float(v) for v in list(box)[:4])
    except Exception:
        return None
    if not all(math.isfinite(v) for v in (x0, y0, x1, y1)):
        return None
    x0, x1 = sorted((_clamp(x0, 0.0, 1.0), _clamp(x1, 0.0, 1.0)))
    y0, y1 = sorted((_clamp(y0, 0.0, 1.0), _clamp(y1, 0.0, 1.0)))
    if (x1 - x0) < 0.02 or (y1 - y0) < 0.02:
        return None
    return x0, y0, x1, y1


def _strip_background(img):
    """Best-effort background removal so clutter outside the item is dropped."""
    if not _rembg_enabled():
        return img
    try:
        from rembg import remove  # optional, open source (u2net)
    except Exception:
        return img
    try:
        out = remove(img)
        return out.convert("RGBA")
    except Exception:
        return img


def isolate_item_image(
    spec: Dict[str, Any],
    box: Any = None,
    square: int = _ISOLATE_CANVAS,
) -> Optional[bytes]:
    """
    Crop the source photo to one item and return clean, isolated PNG bytes.

    ``box`` is the item's normalised ``[x0, y0, x1, y1]`` detection bbox (a missing box
    means "the whole photo is this one item"). The crop is padded, background-stripped
    when possible and re-centred on a square canvas so the generator gets a single,
    uncluttered object that fills the frame. Never raises — returns ``None`` on failure.
    """
    if Image is None:
        return None
    image_bytes, _name = _source_image_bytes(spec)
    if not image_bytes:
        return None
    try:
        img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    except Exception:
        return None
    W, H = img.size
    if W < 16 or H < 16:
        return None

    rbox = _refine_bbox(box)
    if rbox:
        x0, y0, x1, y1 = rbox
        pw = (x1 - x0) * _ISOLATE_PAD
        ph = (y1 - y0) * _ISOLATE_PAD
        crop = img.crop((
            int(_clamp(x0 - pw, 0.0, 1.0) * W),
            int(_clamp(y0 - ph, 0.0, 1.0) * H),
            int(_clamp(x1 + pw, 0.0, 1.0) * W),
            int(_clamp(y1 + ph, 0.0, 1.0) * H),
        ))
    else:
        crop = img
    if crop.width < 8 or crop.height < 8:
        return None

    crop = _strip_background(crop)

    try:
        side = max(crop.size)
        canvas = Image.new("RGBA", (side, side), (255, 255, 255, 0))
        canvas.paste(crop, ((side - crop.width) // 2, (side - crop.height) // 2),
                     crop if crop.mode == "RGBA" else None)
        if canvas.width != square:
            canvas = canvas.resize((square, square), Image.LANCZOS)
        buf = io.BytesIO()
        canvas.save(buf, format="PNG")
        return buf.getvalue()
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Per-item Image-to-3D — generate one photo-faithful mesh per detected item
# ---------------------------------------------------------------------------


def _collect_item_targets(placements: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Group food placements back into their source items.

    Returns one target per distinct detected item carrying ``ident``, its isolation
    ``bbox``, the item's layout footprint ``radius`` and the list of world positions
    (one per placed instance, so a count>1 item reuses one generated mesh).
    """
    groups: Dict[str, Dict[str, Any]] = {}
    order: List[str] = []
    for pl in placements:
        if pl.get("kind") != "food":
            continue
        ident = pl.get("food_ident")
        if not ident:
            continue
        g = groups.get(ident)
        if g is None:
            g = {"ident": ident, "box": None, "radius": 0.06, "positions": []}
            groups[ident] = g
            order.append(ident)
        if g["box"] is None and pl.get("food_bbox"):
            g["box"] = pl.get("food_bbox")
        g["radius"] = max(g["radius"], float(pl.get("group_radius") or pl.get("radius") or 0.06))
        gp = tuple(round(float(v), 5) for v in pl.get("group_pos", (0.0, 0.0, 0.0)))
        if gp not in g["positions"]:
            g["positions"].append(gp)
    return [groups[i] for i in order]


def _rot_x(deg: float):
    """Rotation matrix about +X by ``deg`` degrees."""
    return trimesh.transformations.rotation_matrix(math.radians(deg), [1, 0, 0])


def _detect_up_axis(scene, fallback: int = 2) -> int:
    """
    Which axis is "up" in a *loaded* GLB scene (0=X, 1=Y, 2=Z).

    trimesh reads and writes glTF coordinates verbatim, so a mesh exported by a Y-up
    engine (three.js / the Sculpta bridge) comes back Y-up, while a trimesh-authored one
    stays Z-up. The widest, flattest geometry — the wooden base or serving piece — marks
    the up axis reliably: a board/plate is far broader than it is tall, so its smallest
    extent points up. Falls back to the thinnest axis of the whole scene.
    """
    if np is None:
        return fallback
    best_score = -1.0
    best_ext = None
    for name, geom in scene.geometry.items():
        if geom is None or geom.is_empty or not len(geom.faces):
            continue
        b = geom.bounds
        if b is None:
            continue
        ext = np.asarray(b[1], dtype=float) - np.asarray(b[0], dtype=float)
        if not np.all(np.isfinite(ext)) or float(np.min(ext)) <= 1e-9:
            continue
        area = float(ext[0] * ext[1] + ext[1] * ext[2] + ext[0] * ext[2])
        nm = str(name).lower()
        score = area * (4.0 if ("base" in nm or "serving" in nm or "plate" in nm) else 1.0)
        if score > best_score:
            best_score, best_ext = score, ext
    if best_ext is None:
        b = scene.bounds
        if b is not None:
            best_ext = np.asarray(b[1], dtype=float) - np.asarray(b[0], dtype=float)
    if best_ext is None:
        return fallback
    return int(np.argmin(best_ext))


def _scene_to_zup(scene, up: int) -> None:
    """Rotate a loaded scene in place so +Z is up (the composer's own frame)."""
    if trimesh is None:
        return
    if up == 1:      # glTF / three.js Y-up -> Z-up
        scene.apply_transform(_rot_x(90.0))


def _scene_to_yup(scene) -> None:
    """Rotate a Z-up scene in place back to glTF's Y-up convention for <model-viewer>."""
    if trimesh is None:
        return
    scene.apply_transform(_rot_x(-90.0))


def _load_generated_scene(glb_bytes: bytes, radius: float):
    """
    Load a generated GLB and normalise it for placement in the composer's Z-up frame:
    glTF-spec Y-up is rotated to Z-up, the mesh is centred in XY, grounded at z=0 and
    uniformly scaled to the item's layout footprint — so its own height/width ratio (i.e.
    its real proportions) is preserved. Returns a ``trimesh.Scene`` or ``None``.
    """
    if trimesh is None or not glb_bytes:
        return None
    try:
        loaded = trimesh.load(io.BytesIO(glb_bytes), file_type="glb")
    except Exception:
        return None
    if isinstance(loaded, trimesh.Trimesh):
        scene = trimesh.Scene()
        scene.add_geometry(loaded)
    elif isinstance(loaded, trimesh.Scene):
        scene = loaded
    else:
        return None
    if scene.is_empty or scene.bounds is None:
        return None
    # Every supported generator (Hunyuan3D / TRELLIS.2 / Pixal3D / TripoSG / Modly)
    # exports glTF-spec Y-up, so bring it into the composer's Z-up frame.
    _scene_to_zup(scene, 1)
    lo, hi = (np.asarray(b, dtype=float) for b in scene.bounds)
    ext = hi - lo
    horiz = float(max(ext[0], ext[1]))
    if horiz <= 1e-6:
        return None
    scene.apply_transform(trimesh.transformations.scale_matrix((2.0 * float(radius)) / horiz))
    lo, hi = (np.asarray(b, dtype=float) for b in scene.bounds)
    cx = float((lo[0] + hi[0]) / 2.0)
    cy = float((lo[1] + hi[1]) / 2.0)
    scene.apply_translation((-cx, -cy, -float(lo[2])))
    return scene


def _merge_scene(dest, src, prefix: str) -> None:
    """Copy every real mesh from ``src`` into ``dest`` with a unique name."""
    for node in list(src.graph.nodes):
        try:
            transform, geom_name = src.graph.get(node)
        except Exception:
            continue
        if not geom_name or geom_name not in src.geometry:
            continue
        geom = src.geometry[geom_name]
        if geom is None or geom.is_empty or not len(geom.faces):
            continue
        name = f"{prefix}_{geom_name}"
        try:
            dest.add_geometry(geom, geom_name=name, node_name=name, transform=transform)
        except Exception:
            continue


def _merge_generated_items(
    glb_bytes: bytes,
    generated: Dict[str, Dict[str, Any]],
) -> Optional[bytes]:
    """
    Merge every generated item mesh into the composed GLB at its exact layout position.

    The composed scene (plate, base, non-generated food, cutlery, ...) is loaded, each
    generated item is dropped into place — one copy per placed instance, all sharing the
    item's single generated mesh — and the result is re-exported. Returns the new GLB
    bytes, or ``None`` when the merge is impossible so the caller keeps the (complete)
    procedural GLB.
    """
    if trimesh is None or not glb_bytes:
        return None
    try:
        loaded = trimesh.load(io.BytesIO(glb_bytes), file_type="glb")
    except Exception:
        return None
    if isinstance(loaded, trimesh.Trimesh):
        scene = trimesh.Scene()
        scene.add_geometry(loaded, geom_name="composed_part", node_name="composed_part")
    elif isinstance(loaded, trimesh.Scene):
        scene = loaded
    else:
        return None
    # Work in the composer's Z-up frame (the generated meshes were normalised to it too),
    # then hand the finished scene back in glTF's Y-up for <model-viewer>.
    _scene_to_zup(scene, _detect_up_axis(scene))
    for ident, item in generated.items():
        positions = list(item.get("positions") or []) or [(0.0, 0.0, 0.0)]
        prefix = f"gen_{_slug(ident)}"
        for k, pos in enumerate(positions):
            try:
                inst = item["scene"].copy()
                inst.apply_translation((float(pos[0]), float(pos[1]), float(pos[2])))
            except Exception:
                continue
            _merge_scene(scene, inst, f"{prefix}_{k}")
    _scene_to_yup(scene)
    try:
        return scene.export(file_type="glb")
    except Exception:
        return None


def _generate_item_meshes(
    spec: Dict[str, Any],
    placements: List[Dict[str, Any]],
) -> Tuple[Dict[str, Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Isolate every detected item and ask a free/open-source Image-to-3D back-end to build
    a photo-faithful mesh for it.

    Returns ``(generated, status)`` where ``generated`` maps item identity ->
    ``{"scene", "radius", "positions", "model"}`` for the items that succeeded (their
    procedural parts are then swapped out in the composer) and ``status`` is a
    per-item report. Never raises — a failed item simply keeps its procedural solids.
    """
    generated: Dict[str, Dict[str, Any]] = {}
    status: List[Dict[str, Any]] = []
    if trimesh is None or not _image_to_3d_enabled():
        return generated, status
    if not _source_image_bytes(spec)[0]:
        return generated, status
    try:
        import open_3d_gen
    except Exception as exc:  # pragma: no cover - optional module
        return generated, [{"used": False, "error": f"open_3d_gen unavailable: {exc}"}]
    if not open_3d_gen.available():
        return generated, [{"used": False,
                            "error": "no free/open-source image-to-3D transport available"}]

    targets = _collect_item_targets(placements)
    single = len(targets) == 1
    for g in targets:
        ident = g["ident"]
        if not g["box"] and not single:
            status.append({"item": ident, "used": False,
                           "error": "no bbox — item could not be isolated"})
            continue
        isolated = isolate_item_image(spec, g["box"])
        if not isolated:
            status.append({"item": ident, "used": False, "error": "isolation failed"})
            continue
        result = open_3d_gen.generate(isolated, f"{_slug(ident)}.png", want_texture=True)
        if not (result.get("ok") and result.get("glb_bytes")):
            status.append({"item": ident, "used": False, "model": result.get("model"),
                           "error": result.get("error") or "generator produced no model"})
            continue
        scene = _load_generated_scene(result["glb_bytes"], g["radius"])
        if scene is None:
            status.append({"item": ident, "used": False, "model": result.get("model"),
                           "error": "generated GLB could not be read"})
            continue
        generated[ident] = {
            "scene": scene,
            "radius": g["radius"],
            "positions": g["positions"],
            "model": result.get("model"),
            "transport": result.get("transport"),
        }
        status.append({"item": ident, "used": True, "model": result.get("model"),
                       "transport": result.get("transport")})
    return generated, status


def compose_dish_3d(spec: Dict[str, Any]) -> Dict[str, Any]:
    """
    Compose one unified 3D dish model from a spec and return a serialisable result
    matching the media pipeline contract (url / thumbnail_url / triangles / ...).

    The pipeline is always: free open-source Image-to-3D endpoint (when configured and
    a source photo is supplied) -> textured Sculpta build -> trimesh fallback, so a
    complete, non-empty GLB is returned in every case.
    """
    t0 = time.time()
    spec = spec or {}
    placements, meta = _build_placements(spec)
    unique_id = uuid.uuid4().hex[:12]

    glb_bytes: Optional[bytes] = None
    thumb_bytes: Optional[bytes] = None
    engine_used = "sculta"
    tris = 0
    watertight = False
    parts: List[str] = []
    engine_error: Optional[str] = None
    textured_meshes = 0
    thumb_url_override: Optional[str] = None

    # --- stage 0 (optional): free / open-source Image-to-3D — ONE mesh per detected item.
    #     Every item is isolated out of the photo and generated separately; items the local
    #     / remote generator can't handle keep their procedural solids, so the scene is
    #     always complete. The generated meshes are merged into the composed scene below,
    #     so they never replace the plate/base or spill into each other. ---
    generated, vision_items = _generate_item_meshes(spec, placements)
    replaced = set(generated.keys())
    used_placements = [
        pl for pl in placements
        if not (pl.get("kind") == "food" and pl.get("food_ident") in replaced)
    ]
    vision_stage: Dict[str, Any] = {
        "attempted": bool(vision_items),
        "used": bool(generated),
        "items": vision_items,
        "model": next((g.get("model") for g in generated.values()), None),
        "error": None if generated else (vision_items[0].get("error") if vision_items else None),
    }
    if generated:
        engine_used = "sculta+image-to-3d"

    # --- stage 1: the Sculpta engine (procedural, textured) ---
    if not glb_bytes:
        try:
            import sculta_engine
            if sculta_engine.sculta_available():
                code = _sculta_script(used_placements)
                res = sculta_engine.compose_with_sculta(code)
                if res.get("ok") and res.get("glb_bytes"):
                    glb_bytes = res["glb_bytes"]
                    thumb_bytes = res.get("png_bytes")
                    tris = int(res.get("tris", 0))
                    watertight = bool(res.get("watertight", False))
                    parts = list(res.get("parts", []))
                else:
                    engine_error = res.get("error")
                    engine_used = "trimesh-fallback"
            else:
                engine_error = "sculta engine unavailable"
                engine_used = "trimesh-fallback"
        except Exception as exc:  # pragma: no cover - defensive
            engine_error = f"sculta engine error: {exc}"
            engine_used = "trimesh-fallback"

    # --- stage 2: pure-Python fallback so a complete model is ALWAYS produced ---
    if not glb_bytes:
        if trimesh is None:
            raise RuntimeError("no 3D backend available (sculta failed and trimesh missing)")
        scene = _fallback_scene(used_placements)
        glb_bytes = scene.export(file_type="glb")
        tris = int(sum(len(g.faces) for g in scene.geometry.values()))
        watertight = True
        parts = list(scene.geometry.keys())

    # --- bake real procedural PBR textures into the GLB (no flat toy colours) ---
    baked, textured_meshes = bake_pbr_textures(glb_bytes, used_placements)
    if baked and len(baked) > len(glb_bytes) // 2:
        glb_bytes = baked

    # --- merge the per-item Image-to-3D meshes into the composed scene ---
    # Each generated item is dropped exactly where its procedural parts sat (same
    # footprint, grounded at z=0) so proportions and grounding stay exact, and it is
    # reused for every instance of that item — never duplicated or left floating.
    if generated:
        merged = _merge_generated_items(glb_bytes, generated)
        if merged and len(merged) > 64:
            glb_bytes = merged
            try:
                loaded = trimesh.load(io.BytesIO(glb_bytes), file_type="glb")
                if isinstance(loaded, trimesh.Scene):
                    parts = [str(n) for n in loaded.geometry.keys()]
                    tris = int(sum(len(g.faces) for g in loaded.geometry.values()))
                elif isinstance(loaded, trimesh.Trimesh):
                    parts, tris = ["mesh"], int(len(loaded.faces))
            except Exception:
                pass

    if not glb_bytes or len(glb_bytes) < 64:
        raise RuntimeError("3D composition produced an empty model")

    # --- write GLB ---
    glb_filename = f"dish_3d_{unique_id}.glb"
    glb_path = UPLOADS_DIR / glb_filename
    with open(glb_path, "wb") as f:
        f.write(glb_bytes)

    # --- write thumbnail (real 3D studio render when available) ---
    thumb_url: Optional[str] = thumb_url_override
    if thumb_bytes and not thumb_url:
        thumb_filename = f"dish_thumb_{unique_id}.png"
        (UPLOADS_DIR / thumb_filename).write_bytes(thumb_bytes)
        thumb_url = f"/uploads/{thumb_filename}"

    elapsed = round(time.time() - t0, 2)
    base_meta = meta.get("wooden_base") or {}
    return {
        "url": f"/uploads/{glb_filename}",
        "filename": glb_filename,
        "thumbnail_url": thumb_url,
        "file_size": glb_path.stat().st_size,
        "triangles": tris,
        "parts": parts,
        "total_meshes": len(parts),
        "watertight": watertight,
        "engine": engine_used,
        "engine_error": engine_error,
        "textured_meshes": textured_meshes,
        "generated_meshes": len(generated),
        "textures": "procedural-pbr" if textured_meshes else "none",
        "wooden_base": base_meta,
        "image_to_3d": vision_stage,
        "serving": meta["serving"],
        "food_count": meta["food_count"],
        "extra_count": meta["extra_count"],
        "processing_time": elapsed,
        "status": "success",
        "message": (
            f"Unified 3D dish composed with {len(parts)} solid parts via {engine_used} "
            f"in {elapsed}s"
            + (f", {textured_meshes} PBR-textured meshes" if textured_meshes else "")
            + (f", wooden base r={base_meta.get('radius')}m" if base_meta.get("radius") else "")
        ),
    }
