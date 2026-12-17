"""
dish_library.py — the "library" behind the Dish Composer.

Two things live here:

1. **Shape recipes** — small parametric Sculta-Pipe expressions that build genuinely
   three-dimensional food solids (a flat bottom + a domed/tactile top, rounded walls,
   real volume). Nothing here is a flat billboard: every recipe is a closed solid, so the
   back of an item is a real modelled surface, never a copy of the front.

2. **The catalogue** — foods, serving surfaces and tableware, each with a material,
   a default size (metres) and search keywords. The UI searches this catalogue, and the
   composer turns a user-picked selection into one unified 3D scene.

All colours are sRGB floats in ``0..1`` (Sculpta converts them to linear on ``.glb`` export).
"""

from __future__ import annotations

import difflib
import re
from typing import Any, Dict, List, Optional, Tuple

# ---------------------------------------------------------------------------
# Shape builders — each returns a Sculta-Pipe expression with its base at z=0,
# centred on the XY origin, sized in metres.
# ---------------------------------------------------------------------------


def _rev(profile: List[Tuple[float, float]], segs: int = 72) -> str:
    pts = ",".join(f"({r:.4f},{z:.4f})" for r, z in profile)
    return f"revolve([{pts}], segs={segs})"


def shape_patty(d: float, h: float) -> str:
    """Round patty / pancake — flat with softly rounded top and bottom edges."""
    r = d / 2.0
    return _rev([(0, 0), (r * 0.86, 0), (r, h * 0.22), (r, h * 0.78), (r * 0.86, h), (0, h)], 72)


def shape_dome(d: float, h: float) -> str:
    """Mound (rice, mash, scoop) — flat base, gently domed top."""
    r = d / 2.0
    return _rev(
        [(0, 0), (r * 0.9, 0), (r, h * 0.16), (r * 0.86, h * 0.55), (r * 0.55, h * 0.85), (r * 0.22, h), (0, h)],
        72,
    )


def shape_bowl_food(d: float, h: float) -> str:
    """Deep rounded mound (noodles, stew, pudding)."""
    r = d / 2.0
    return _rev(
        [(0, 0), (r * 0.85, 0), (r, h * 0.3), (r * 0.92, h * 0.7), (r * 0.6, h * 0.93), (r * 0.2, h), (0, h)],
        72,
    )


def shape_blob(a: float, b: float, c: float) -> str:
    """Organic rounded lump (meatball, tomato, fruit, egg) — rounded all round."""
    return (
        f"sphere(1, segs=40, rings=22) | scale({a / 2:.4f},{b / 2:.4f},{c / 2:.4f}) | align_z0(0)"
    )


def _safe_bevel(*dims: float, ratio: float = 0.40) -> float:
    """A bevel width that always stays below half the thinnest dimension."""
    return max(0.0006, min(dims) * ratio)


def shape_slab(a: float, b: float, c: float) -> str:
    """Rounded slab (steak, fillet, cheese, brownie, bread slice)."""
    r = _safe_bevel(a, b, c, ratio=0.44)
    return (
        f"box({a:.4f},{b:.4f},{c:.4f}) | bevel(all, {r:.4f}, segs=5) | align_z0(0)"
    )


def shape_stick(a: float, b: float, c: float) -> str:
    """Rounded baton (fries, spears, ribs) — one unit; the composer arrays the count."""
    r = _safe_bevel(a, b, c, ratio=0.40)
    return f"box({a:.4f},{b:.4f},{c:.4f}) | bevel(all, {r:.4f}, segs=4) | align_z0(0)"


def shape_disc(d: float, t: float) -> str:
    """Thin disc (sauce puddle, dip pool, jam, chocolate base)."""
    return f"cyl({d / 2:.4f},{t:.4f}, segs=72) | bevel(top_rim,{_safe_bevel(t, ratio=0.44):.4f},segs=4) | align_z0(0)"


def shape_leaf(a: float, b: float, t: float) -> str:
    """Flattened garnish leaf / herb sprig."""
    return (
        f"sphere(1, segs=30, rings=16) | scale({a / 2:.4f},{b / 2:.4f},{max(t, 0.0010):.4f}) | align_z0(0)"
    )


def shape_wedge(a: float, b: float, c: float) -> str:
    """Triangular prism (pizza slice, cake slice, lime wedge)."""
    pts = f"[({-a / 2:.4f},{-b / 2:.4f}),({a / 2:.4f},{-b / 2:.4f}),(0,{b / 2:.4f})]"
    return f"extrude2d({pts}, 0, {c:.4f}) | bevel(top_rim,{_safe_bevel(c, ratio=0.40):.4f},segs=4) | align_z0(0)"


def shape_stack(d: float, h: float) -> str:
    """Rotationally-symmetric stacked silhouette (burger / sandwich bun stack)."""
    r = d / 2.0
    return _rev(
        [
            (0, 0),
            (r * 0.94, 0),
            (r, h * 0.04),
            (r, h * 0.18),
            (r * 1.04, h * 0.30),
            (r * 1.04, h * 0.42),
            (r * 0.96, h * 0.48),
            (r * 0.88, h * 0.66),
            (r * 0.58, h * 0.87),
            (r * 0.24, h),
            (0, h),
        ],
        80,
    )


def shape_cup(d: float, h: float) -> str:
    """Open cup / glass / ramekin (solid walls with a recessed interior)."""
    r = d / 2.0
    ri = r * 0.84
    t = h * 0.09
    return _rev(
        [(0, 0), (r, 0), (r, h), (ri, h), (ri, t), (0, t)],
        72,
    )


def shape_bowl_vessel(d: float, h: float) -> str:
    """Serving bowl — concave interior, footed base."""
    r = d / 2.0
    ri = r * 0.9
    return _rev(
        [
            (0, 0),
            (r * 0.55, 0),
            (r * 0.9, h * 0.32),
            (r, h * 0.82),
            (r, h),
            (ri, h),
            (ri, h * 0.78),
            (r * 0.84, h * 0.3),
            (r * 0.55, h * 0.1),
            (0, h * 0.1),
        ],
        80,
    )


def fluted_cup_expr(d: float, h: float, flutes: int = 18, segs: int = 72) -> str:
    """
    A *ribbed* ceramic cup — a smooth revolve body plus a ring of vertical ridges,
    matching the fluted stoneware mugs cafés actually serve in. Without the ribs a
    drink cup reads as a plain toy cylinder, so this is the detail that sells it.
    """
    r = d / 2.0
    body = shape_cup(d, h)
    rib_h = h * 0.60
    rib_w = max(0.0028, d * 0.040)
    rib_d = max(0.009, d * 0.120)
    rib = (
        f"box({rib_w:.4f},{rib_d:.4f},{rib_h:.4f}) "
        f"| bevel(all,{max(0.0010, d * 0.015):.4f},segs=3) "
        f"| move(0,0,{h * 0.22 + rib_h / 2.0:.4f})"
    )
    return (
        f"{body} | add({rib} | radial({flutes}, r={r * 0.962:.4f}) | align_z0(0)) "
        f"| align_z0(0)"
    )


def shape_dollop(d: float, h: float) -> str:
    """Soft cream dollop / whipped swirl — wide rounded base tapering to a small tip."""
    r = d / 2.0
    return _rev(
        [(0, 0), (r * 0.92, 0), (r, h * 0.16), (r * 0.82, h * 0.46), (r * 0.52, h * 0.74),
         (r * 0.26, h * 0.92), (r * 0.07, h), (0, h)],
        64,
    )


def shape_nut(a: float, b: float, c: float) -> str:
    """Small organic ovoid (nut, peanut, caper, cherry) — rounded all round."""
    return (
        f"sphere(1, segs=28, rings=16) | scale({a / 2:.4f},{b / 2:.4f},{c / 2:.4f}) | align_z0(0)"
    )


def shape_swirl(d: float, h: float) -> str:
    """Whipped-cream / soft-serve swirl — a stack of narrowing rounded rings."""
    r = d / 2.0
    return _rev(
        [(0, 0), (r, 0), (r, h * 0.10), (r * 0.74, h * 0.20), (r * 0.90, h * 0.30),
         (r * 0.62, h * 0.42), (r * 0.76, h * 0.54), (r * 0.46, h * 0.68), (r * 0.58, h * 0.80),
         (r * 0.30, h * 0.90), (r * 0.16, h * 0.96), (r * 0.04, h), (0, h)],
        72,
    )


def shape_shard(a: float, b: float, c: float) -> str:
    """Thin irregular flake / crisp / garnish shard (choco curl, chip, seed cluster)."""
    return (
        f"sphere(1, segs=24, rings=12) | scale({a / 2:.4f},{b / 2:.4f},{max(c, 0.0012):.4f}) "
        f"| align_z0(0)"
    )


# shape id -> (builder, param meaning)
SHAPE_BUILDERS = {
    "patty": shape_patty,          # (diameter, height)
    "dome": shape_dome,            # (diameter, height)
    "bowl_food": shape_bowl_food,  # (diameter, height)
    "blob": shape_blob,            # (x, y, z)
    "slab": shape_slab,            # (x, y, z)
    "stick": shape_stick,          # (x, y, z)
    "disc": shape_disc,            # (diameter, thickness)
    "leaf": shape_leaf,            # (x, y, thickness)
    "wedge": shape_wedge,          # (x, y, z)
    "stack": shape_stack,          # (diameter, height)
    "cup": shape_cup,              # (diameter, height)
    "bowl_vessel": shape_bowl_vessel,  # (diameter, height)
    "dollop": shape_dollop,        # (diameter, height)
    "nut": shape_nut,              # (x, y, z)
    "swirl": shape_swirl,          # (diameter, height)
    "shard": shape_shard,          # (x, y, thickness)
}


def build_shape(shape: str, size: Tuple[float, float, float]) -> str:
    builder = SHAPE_BUILDERS.get(shape, shape_blob)
    return builder(*size)


# type -> default shape when a food does not name one explicitly
TYPE_DEFAULT_SHAPE = {
    "meat": "slab",
    "seafood": "slab",
    "veg": "blob",
    "starch": "bowl_food",
    "rice": "dome",
    "noodle": "bowl_food",
    "bread": "slab",
    "dairy": "slab",
    "fruit": "blob",
    "dessert": "slab",
    "egg": "patty",
    "herb": "leaf",
    "sauce": "disc",
    "drink": "cup",
    "condiment": "disc",
    "unknown": "blob",
}


# ---------------------------------------------------------------------------
# Serving surfaces
# ---------------------------------------------------------------------------

SERVING_SURFACES: Dict[str, Dict[str, Any]] = {
    "plate": {
        "label": "Ceramic Plate",
        "kind": "round",
        "material": "porcelain",
        # Warm off-white (#ede8df) rather than pure #FFFFFF, with a satin (not mirror)
        # roughness so a glazed plate never blows out to a flat white disc in the viewer.
        "color": (0.929, 0.910, 0.875),
        "roughness": 0.37,
        "metallic": 0.0,
        "ior": 1.52,
        "radius": 0.128,       # usable basin radius (metres)
    },
    "bowl": {
        "label": "Deep Bowl",
        "kind": "round",
        "material": "stoneware",
        "color": (0.30, 0.32, 0.35),
        "roughness": 0.38,
        "metallic": 0.0,
        "radius": 0.105,
    },
    "board": {
        "label": "Wooden Board",
        "kind": "rect",
        "material": "oak",
        "color": (0.60, 0.40, 0.22),
        "roughness": 0.52,
        "metallic": 0.0,
        "half_x": 0.16,
        "half_y": 0.11,
    },
    "slate": {
        "label": "Slate Slab",
        "kind": "rect",
        "material": "slate",
        "color": (0.20, 0.21, 0.23),
        "roughness": 0.50,
        "metallic": 0.02,
        "half_x": 0.15,
        "half_y": 0.10,
    },
    "none": {
        "label": "No Surface",
        "kind": "none",
        "material": "none",
        "color": (0.5, 0.5, 0.5),
        "roughness": 0.6,
        "metallic": 0.0,
    },
}

DEFAULT_SERVING = "plate"


def serving_expr(key: str, color: Optional[Tuple[float, float, float]] = None) -> Tuple[str, float, str]:
    """
    Return ``(expression, top_z, footprint)`` for a serving surface.

    ``top_z`` is the height at which food should rest; ``footprint`` is a descriptor
    used by the layout engine ('round' + radius, or 'rect' + half extents).
    """
    spec = SERVING_SURFACES.get(key, SERVING_SURFACES[DEFAULT_SERVING])
    col = color or spec["color"]
    mat = (
        f'| mat("{spec["material"]}", color=({col[0]:.3f},{col[1]:.3f},{col[2]:.3f}), '
        f'roughness={spec["roughness"]}, metallic={spec["metallic"]}'
        + (f', ior={spec["ior"]}' if spec.get("ior") else "")
        + ")"
    )

    if spec["kind"] == "round" and key == "plate":
        # Wide "coupe" plate: a genuinely flat well (so a full serving rests on the
        # flat area instead of sinking into a raised rim), a low upturned lip and a
        # real foot underneath.  ``footprint`` reports both the usable well radius and
        # the outer radius, so the layout engine knows where food may sit and where
        # cutlery has to go so it does not intersect the plate.
        r = 0.165
        prof = [
            (0, 0.000),
            (r * 0.60, 0.000),
            (r * 0.72, 0.004),
            (r * 0.84, 0.012),
            (r * 0.94, 0.026),
            (r * 1.00, 0.044),
            (r * 0.97, 0.049),
            (r * 0.90, 0.036),
            (r * 0.80, 0.027),
            (r * 0.70, 0.025),
            (r * 0.55, 0.025),
            (0, 0.025),
        ]
        expr = _rev(prof, 96) + f" {mat}"
        return expr, 0.025, f"round:{r * 0.78:.3f}:{r:.3f}"

    if spec["kind"] == "round":  # bowl
        r = 0.125
        expr = shape_bowl_vessel(2 * r, 0.075) + f" {mat}"
        return expr, 0.062, f"round:{r * 0.80:.3f}:{r:.3f}"

    if spec["kind"] == "rect":  # board / slate
        hx, hy = spec["half_x"], spec["half_y"]
        thickness = 0.018 if key == "board" else 0.012
        r = _safe_bevel(hx, hy, thickness, ratio=0.30)
        expr = (
            f"box({2 * hx:.4f},{2 * hy:.4f},{thickness:.4f}) | bevel(all,{r:.4f},segs=4) "
            f"| align_z0(0) {mat}"
        )
        return expr, thickness, f"rect:{hx}:{hy}"

    return "", 0.0, "none"


# ---------------------------------------------------------------------------
# Food catalogue
# ---------------------------------------------------------------------------

def _f(label, type_, shape, size, color, roughness=0.6, metallic=0.0, keywords=()) -> Dict[str, Any]:
    return {
        "label": label,
        "type": type_,
        "shape": shape,
        "size": tuple(size),
        "color": tuple(color),
        "roughness": roughness,
        "metallic": metallic,
        "keywords": list(keywords),
    }


FOOD_ITEMS: Dict[str, Dict[str, Any]] = {
    # --- proteins ---
    "grilled_chicken": _f("Grilled Chicken", "meat", "slab", (0.10, 0.075, 0.028), (0.68, 0.40, 0.19), 0.55, keywords=["chicken", "grilled", "roast", "tandoori"]),
    "roast_beef": _f("Roast Beef", "meat", "slab", (0.105, 0.08, 0.030), (0.42, 0.20, 0.12), 0.5, keywords=["beef", "steak", "roast", "meat"]),
    "steak": _f("Steak", "meat", "slab", (0.12, 0.09, 0.030), (0.40, 0.18, 0.11), 0.48, keywords=["steak", "beef", "sirloin"]),
    "lamb_chop": _f("Lamb Chop", "meat", "slab", (0.11, 0.06, 0.028), (0.50, 0.28, 0.18), 0.55, keywords=["lamb", "chop", "mutton"]),
    "meatball": _f("Meatball", "meat", "blob", (0.045, 0.045, 0.042), (0.46, 0.25, 0.14), 0.55, keywords=["meatball", "kofta", "mince"]),
    "bacon": _f("Bacon", "meat", "slab", (0.10, 0.035, 0.010), (0.62, 0.26, 0.20), 0.5, keywords=["bacon", "crispy", "pork"]),
    "sausage": _f("Sausage", "meat", "stick", (0.030, 0.030, 0.095), (0.52, 0.28, 0.17), 0.55, keywords=["sausage", "frank", "wurst"]),
    "ham": _f("Ham", "meat", "slab", (0.09, 0.07, 0.008), (0.80, 0.44, 0.42), 0.5, keywords=["ham", "prosciutto"]),
    "burger_patty": _f("Burger Patty", "meat", "patty", (0.095, 0.022), (0.42, 0.24, 0.13), 0.5, keywords=["patty", "burger", "beef"]),
    "kebab": _f("Kebab Skewer", "meat", "stick", (0.028, 0.028, 0.11), (0.55, 0.30, 0.16), 0.55, keywords=["kebab", "skewer", "seekh", "tikka"]),
    # --- seafood ---
    "grilled_salmon": _f("Grilled Salmon", "seafood", "slab", (0.105, 0.07, 0.030), (0.86, 0.47, 0.33), 0.45, keywords=["salmon", "fish", "grilled"]),
    "fish_fillet": _f("Fish Fillet", "seafood", "slab", (0.105, 0.075, 0.026), (0.88, 0.80, 0.62), 0.45, keywords=["fish", "fillet", "cod", "basa"]),
    "fried_fish": _f("Fried Fish", "seafood", "slab", (0.11, 0.07, 0.028), (0.80, 0.60, 0.32), 0.55, keywords=["fish", "fried", "batter"]),
    "prawn": _f("Prawn", "seafood", "blob", (0.050, 0.030, 0.026), (0.90, 0.55, 0.42), 0.4, keywords=["prawn", "shrimp"]),
    "sushi": _f("Sushi Roll", "seafood", "patty", (0.045, 0.028), (0.92, 0.88, 0.80), 0.5, keywords=["sushi", "roll", "maki"]),
    "fish_cake": _f("Fish Cake", "seafood", "patty", (0.06, 0.02), (0.86, 0.70, 0.45), 0.55, keywords=["fishcake", "cake"]),
    # --- vegetables ---
    "tomato": _f("Tomato", "veg", "blob", (0.05, 0.05, 0.046), (0.82, 0.20, 0.16), 0.4, keywords=["tomato", "cherry"]),
    "broccoli": _f("Broccoli", "veg", "blob", (0.065, 0.06, 0.055), (0.28, 0.50, 0.22), 0.7, keywords=["broccoli", "greens"]),
    "carrot": _f("Carrot", "veg", "stick", (0.022, 0.022, 0.085), (0.90, 0.48, 0.14), 0.55, keywords=["carrot", "batons"]),
    "bell_pepper": _f("Bell Pepper", "veg", "blob", (0.06, 0.05, 0.035), (0.85, 0.24, 0.20), 0.45, keywords=["pepper", "capsicum", "bell"]),
    "cucumber": _f("Cucumber Slice", "veg", "patty", (0.05, 0.010), (0.62, 0.78, 0.42), 0.45, keywords=["cucumber", "slice"]),
    "onion_rings": _f("Onion Rings", "veg", "patty", (0.06, 0.016), (0.86, 0.68, 0.36), 0.5, keywords=["onion", "rings"]),
    "mushroom": _f("Mushrooms", "veg", "blob", (0.05, 0.05, 0.038), (0.55, 0.44, 0.33), 0.6, keywords=["mushroom", "button"]),
    "spinach": _f("Spinach", "veg", "leaf", (0.06, 0.045, 0.008), (0.22, 0.44, 0.20), 0.7, keywords=["spinach", "greens", "saag"]),
    "corn": _f("Sweet Corn", "veg", "patty", (0.055, 0.03), (0.94, 0.80, 0.30), 0.55, keywords=["corn", "maize"]),
    "avocado": _f("Avocado", "veg", "wedge", (0.06, 0.05, 0.03), (0.45, 0.62, 0.28), 0.5, keywords=["avocado"]),
    "olive": _f("Olives", "veg", "blob", (0.022, 0.022, 0.024), (0.26, 0.24, 0.18), 0.4, keywords=["olive"]),
    # --- starches ---
    "fries": _f("French Fries", "starch", "stick", (0.014, 0.014, 0.075), (0.92, 0.72, 0.32), 0.55, keywords=["fries", "chips", "french"]),
    "wedges": _f("Potato Wedges", "starch", "wedge", (0.05, 0.04, 0.03), (0.86, 0.62, 0.26), 0.55, keywords=["wedges", "potato"]),
    "mashed_potato": _f("Mashed Potato", "starch", "dome", (0.075, 0.038), (0.94, 0.92, 0.84), 0.75, keywords=["mash", "mashed", "potato"]),
    "jacket_potato": _f("Baked Potato", "starch", "blob", (0.10, 0.06, 0.05), (0.72, 0.55, 0.34), 0.75, keywords=["baked", "jacket", "potato"]),
    "garlic_bread": _f("Garlic Bread", "bread", "slab", (0.10, 0.06, 0.022), (0.86, 0.70, 0.42), 0.65, keywords=["garlic", "bread"]),
    "bread": _f("Bread", "bread", "slab", (0.09, 0.09, 0.020), (0.82, 0.62, 0.36), 0.7, keywords=["bread", "loaf", "bun"]),
    "burger": _f("Burger", "bread", "stack", (0.105, 0.085), (0.80, 0.58, 0.34), 0.6, keywords=["burger", "hamburger", "cheeseburger"]),
    "sandwich": _f("Sandwich", "bread", "wedge", (0.11, 0.09, 0.045), (0.84, 0.68, 0.44), 0.65, keywords=["sandwich", "toast", "club"]),
    "wrap": _f("Wrap", "bread", "stick", (0.045, 0.045, 0.10), (0.86, 0.72, 0.50), 0.65, keywords=["wrap", "roll", "burrito", "shawarma"]),
    "wrap_slice": _f("Wrap Slice", "bread", "patty", (0.055, 0.035), (0.88, 0.74, 0.52), 0.65, keywords=["wrap", "slice", "kathi"]),
    "croissant": _f("Croissant", "bread", "blob", (0.10, 0.055, 0.04), (0.84, 0.63, 0.34), 0.6, keywords=["croissant", "pastry"]),
    # --- rice / noodles ---
    "steamed_rice": _f("Steamed Rice", "rice", "dome", (0.09, 0.042), (0.96, 0.95, 0.90), 0.8, keywords=["rice", "steamed", "white"]),
    "fried_rice": _f("Fried Rice", "rice", "dome", (0.095, 0.045), (0.88, 0.78, 0.52), 0.8, keywords=["fried", "rice"]),
    "biryani": _f("Biryani", "rice", "bowl_food", (0.11, 0.06), (0.86, 0.62, 0.30), 0.82, keywords=["biryani", "pulao", "rice"]),
    "noodles": _f("Noodles", "noodle", "bowl_food", (0.10, 0.05), (0.90, 0.82, 0.58), 0.8, keywords=["noodles", "ramen", "hakka"]),
    "pasta": _f("Pasta", "noodle", "bowl_food", (0.10, 0.05), (0.90, 0.70, 0.42), 0.75, keywords=["pasta", "spaghetti", "penne"]),
    "soup": _f("Soup", "noodle", "bowl_food", (0.10, 0.035), (0.78, 0.48, 0.24), 0.4, keywords=["soup", "broth", "stew"]),
    "curry": _f("Curry", "condiment", "bowl_food", (0.10, 0.045), (0.80, 0.42, 0.16), 0.45, keywords=["curry", "gravy", "masala"]),
    # --- dairy ---
    "cheese_slice": _f("Cheese", "dairy", "slab", (0.075, 0.075, 0.006), (0.95, 0.78, 0.28), 0.4, keywords=["cheese", "slice"]),
    "cheese_wedge": _f("Cheese Wedge", "dairy", "wedge", (0.07, 0.06, 0.035), (0.92, 0.74, 0.30), 0.4, keywords=["cheese", "wedge"]),
    "butter": _f("Butter", "dairy", "slab", (0.05, 0.03, 0.015), (0.97, 0.90, 0.55), 0.35, keywords=["butter"]),
    "yogurt": _f("Yogurt", "dairy", "dome", (0.06, 0.03), (0.95, 0.94, 0.92), 0.45, keywords=["yogurt", "curd", "raita"]),
    # --- fruit ---
    "apple": _f("Apple", "fruit", "blob", (0.062, 0.062, 0.058), (0.74, 0.16, 0.14), 0.35, keywords=["apple"]),
    "orange": _f("Orange", "fruit", "blob", (0.060, 0.060, 0.058), (0.90, 0.52, 0.12), 0.4, keywords=["orange"]),
    "lemon": _f("Lemon Wedge", "fruit", "wedge", (0.05, 0.045, 0.025), (0.92, 0.86, 0.22), 0.4, keywords=["lemon", "lime", "wedge"]),
    "strawberry": _f("Strawberry", "fruit", "wedge", (0.035, 0.04, 0.032), (0.84, 0.16, 0.20), 0.35, keywords=["strawberry", "berry"]),
    "grapes": _f("Grapes", "fruit", "blob", (0.055, 0.045, 0.03), (0.42, 0.28, 0.52), 0.35, keywords=["grapes"]),
    "watermelon": _f("Watermelon", "fruit", "wedge", (0.07, 0.06, 0.028), (0.88, 0.22, 0.26), 0.35, keywords=["watermelon", "melon"]),
    # --- desserts ---
    "cake_slice": _f("Cake Slice", "dessert", "wedge", (0.075, 0.07, 0.05), (0.92, 0.72, 0.62), 0.6, keywords=["cake", "slice", "sponge", "victoria"]),
    # Layered chocolate cake slice (glossy ganache + cream + sponge) — a real patisserie
    # item, not a single-colour triangle.
    "chocolate_cake": _f("Chocolate Cake", "dessert", "wedge", (0.078, 0.074, 0.055), (0.30, 0.17, 0.11), 0.5, keywords=["chocolate cake", "layer cake", "ganache", "opera cake", "mud cake"]),
    "cheesecake": _f("Cheesecake", "dessert", "wedge", (0.075, 0.07, 0.045), (0.94, 0.88, 0.72), 0.5, keywords=["cheesecake", "new york", "baked cheesecake"]),
    # Small round coffee/banana-bread cake with a cream swirl and nuts on top.
    "coffee_cake": _f("Coffee Cake", "dessert", "dome", (0.075, 0.052), (0.34, 0.20, 0.13), 0.78, keywords=["coffee cake", "banana bread", "walnut cake", "loaf cake", "crumb cake", "tea cake"]),
    "banana_bread": _f("Banana Bread", "dessert", "slab", (0.10, 0.075, 0.045), (0.42, 0.26, 0.15), 0.75, keywords=["banana bread", "banana loaf", "walnut bread"]),
    "brownie": _f("Brownie", "dessert", "slab", (0.06, 0.06, 0.028), (0.34, 0.20, 0.14), 0.6, keywords=["brownie", "chocolate", "fudge"]),
    "cookie": _f("Cookie", "dessert", "patty", (0.06, 0.012), (0.78, 0.58, 0.34), 0.6, keywords=["cookie", "biscuit"]),
    "donut": _f("Donut", "dessert", "patty", (0.07, 0.032), (0.88, 0.66, 0.42), 0.5, keywords=["donut", "doughnut"]),
    "pie_slice": _f("Pie Slice", "dessert", "wedge", (0.075, 0.07, 0.04), (0.86, 0.64, 0.36), 0.6, keywords=["pie", "tart"]),
    "muffin": _f("Muffin", "dessert", "dome", (0.07, 0.055), (0.72, 0.50, 0.32), 0.6, keywords=["muffin", "cupcake"]),
    "pudding": _f("Pudding", "dessert", "bowl_food", (0.07, 0.045), (0.70, 0.46, 0.28), 0.55, keywords=["pudding", "custard", "flan"]),
    "ice_cream": _f("Ice Cream", "dessert", "blob", (0.055, 0.055, 0.055), (0.96, 0.90, 0.82), 0.35, keywords=["ice", "cream", "gelato", "scoop"]),
    # Layered desserts / drinks served in a glass — a goblet of cocoa + mascarpone +
    # biscuit layers is a real patisserie item, not a scoop of ice cream. Real glass
    # vessel geometry + multi-tone layers (see FOOD_RECIPES below).
    "layered_dessert": _f("Layered Dessert", "dessert", "bowl_food", (0.090, 0.062), (0.52, 0.40, 0.28), 0.5, keywords=["layered dessert", "parfait", "trifle", "panna cotta", "mousse", "verrine", "glass dessert", "layered cup"]),
    "tiramisu": _f("Tiramisu", "dessert", "bowl_food", (0.088, 0.060), (0.44, 0.31, 0.21), 0.5, keywords=["tiramisu", "tirimisu", "layered dessert", "mascarpone", "ladyfinger", "cocoa dessert"]),
    "layered_drink": _f("Layered Drink", "drink", "cup", (0.072, 0.112), (0.60, 0.46, 0.34), 0.2, keywords=["layered drink", "layered coffee", "layered latte", "macchiato", "layered milkshake", "glass drink"]),
    "waffle": _f("Waffle", "dessert", "slab", (0.08, 0.08, 0.014), (0.84, 0.62, 0.34), 0.55, keywords=["waffle", "pancake"]),
    # --- egg ---
    "fried_egg": _f("Fried Egg", "egg", "patty", (0.075, 0.012), (0.95, 0.93, 0.86), 0.4, keywords=["egg", "fried", "sunny"]),
    "boiled_egg": _f("Boiled Egg", "egg", "blob", (0.038, 0.038, 0.05), (0.96, 0.94, 0.88), 0.35, keywords=["egg", "boiled", "half"]),
    "omelette": _f("Omelette", "egg", "wedge", (0.085, 0.07, 0.018), (0.94, 0.86, 0.58), 0.45, keywords=["omelette", "eggs"]),
    # --- garnish / sauces ---
    "parsley": _f("Parsley", "herb", "leaf", (0.035, 0.028, 0.006), (0.24, 0.50, 0.22), 0.7, keywords=["parsley", "coriander", "cilantro", "herb"]),
    "basil": _f("Basil", "herb", "leaf", (0.030, 0.024, 0.006), (0.22, 0.46, 0.20), 0.7, keywords=["basil", "mint", "herb"]),
    "mint": _f("Mint Leaf", "herb", "leaf", (0.028, 0.024, 0.005), (0.32, 0.60, 0.28), 0.7, keywords=["mint", "herb"]),
    "spring_onion": _f("Spring Onion", "herb", "stick", (0.006, 0.006, 0.05), (0.40, 0.62, 0.28), 0.65, keywords=["spring", "onion", "scallion"]),
    "sesame": _f("Sesame Seeds", "condiment", "disc", (0.04, 0.003), (0.90, 0.84, 0.62), 0.6, keywords=["sesame", "seeds"]),
    "chili_flakes": _f("Chili Flakes", "condiment", "disc", (0.035, 0.003), (0.72, 0.20, 0.16), 0.6, keywords=["chili", "flakes", "spice"]),
    "ketchup": _f("Ketchup", "sauce", "disc", (0.05, 0.006), (0.72, 0.18, 0.14), 0.3, keywords=["ketchup", "tomato", "sauce"]),
    "mayo": _f("Mayonnaise", "sauce", "disc", (0.05, 0.006), (0.95, 0.93, 0.84), 0.35, keywords=["mayo", "mayonnaise", "garlic"]),
    "gravy": _f("Gravy", "sauce", "disc", (0.06, 0.007), (0.48, 0.30, 0.16), 0.35, keywords=["gravy", "jus", "sauce"]),
    "chutney": _f("Chutney", "sauce", "disc", (0.045, 0.006), (0.42, 0.52, 0.20), 0.4, keywords=["chutney", "dip", "mint"]),
    # --- salad / street food / snacks (added for the open-vocabulary detector) ---
    "salad": _f("Salad", "veg", "blob", (0.115, 0.10, 0.05), (0.40, 0.60, 0.28), 0.6, keywords=["salad", "greens", "garden", "caesar", "veggie"]),
    "dosa": _f("Dosa", "bread", "disc", (0.22, 0.006), (0.88, 0.68, 0.34), 0.55, keywords=["dosa", "dose", "crepe", "uttapam"]),
    "idli": _f("Idli", "bread", "patty", (0.055, 0.032), (0.96, 0.95, 0.92), 0.7, keywords=["idli", "steamed", "rice cake"]),
    "samosa": _f("Samosa", "bread", "wedge", (0.065, 0.06, 0.045), (0.80, 0.60, 0.30), 0.6, keywords=["samosa", "pastry", "fried"]),
    "paneer_tikka": _f("Paneer Tikka", "dairy", "blob", (0.046, 0.046, 0.046), (0.94, 0.86, 0.70), 0.5, keywords=["paneer", "tikka", "cottage cheese"]),
    "momos": _f("Momos", "bread", "blob", (0.046, 0.040, 0.038), (0.92, 0.90, 0.86), 0.6, keywords=["momos", "dumpling", "dim sum"]),
    "tacos": _f("Tacos", "bread", "wedge", (0.09, 0.055, 0.045), (0.88, 0.72, 0.40), 0.55, keywords=["taco", "tortilla", "mexican"]),
    "fried_chicken": _f("Fried Chicken", "meat", "blob", (0.075, 0.06, 0.05), (0.78, 0.52, 0.22), 0.6, keywords=["fried", "chicken", "crispy", "karaage"]),
    "pancakes": _f("Pancakes", "dessert", "patty", (0.115, 0.028), (0.86, 0.66, 0.36), 0.55, keywords=["pancake", "hotcake", "stack"]),
    "bagel": _f("Bagel", "bread", "patty", (0.085, 0.035), (0.82, 0.62, 0.36), 0.6, keywords=["bagel", "bread"]),
    "fruit_bowl": _f("Fruit Bowl", "fruit", "bowl_food", (0.11, 0.05), (0.84, 0.36, 0.30), 0.45, keywords=["fruit", "bowl", "mixed"]),
    "spring_roll": _f("Spring Roll", "starch", "stick", (0.028, 0.028, 0.09), (0.88, 0.72, 0.40), 0.55, keywords=["spring", "roll", "fried"]),
    "nachos": _f("Nachos", "starch", "wedge", (0.05, 0.045, 0.012), (0.92, 0.74, 0.36), 0.5, keywords=["nachos", "chips", "tortilla"]),
    # --- drinks ---
    # Coffee is split into its real variants: a cappuccino (frothy, milky, latte art,
    # usually on a saucer) and a black coffee (dark, no foam) are visually and
    # geometrically different drinks — one shared "coffee" key was why they came back
    # identical. ``coffee`` stays as the generic catch-all.
    "coffee": _f("Coffee", "drink", "cup", (0.075, 0.075), (0.34, 0.20, 0.12), 0.25, keywords=["coffee"]),
    "cappuccino": _f("Cappuccino", "drink", "cup", (0.084, 0.072), (0.62, 0.46, 0.32), 0.15, keywords=["cappuccino", "latte", "foam", "frothy", "milky coffee", "flat white", "macchiato"]),
    "black_coffee": _f("Black Coffee", "drink", "cup", (0.078, 0.084), (0.14, 0.09, 0.06), 0.2, keywords=["black coffee", "americano", "filter coffee", "long black", "ristretto", "espresso"]),
    "latte": _f("Latte", "drink", "cup", (0.080, 0.100), (0.70, 0.55, 0.40), 0.15, keywords=["latte", "flat white", "latte art", "milky coffee"]),
    "tea": _f("Tea", "drink", "cup", (0.072, 0.070), (0.60, 0.36, 0.14), 0.2, keywords=["tea", "chai"]),
    "juice": _f("Juice", "drink", "cup", (0.070, 0.095), (0.92, 0.60, 0.16), 0.15, keywords=["juice", "orange", "glass"]),
    "soda": _f("Soda", "drink", "cup", (0.070, 0.100), (0.36, 0.22, 0.14), 0.12, keywords=["soda", "cola", "drink"]),
    "smoothie": _f("Smoothie", "drink", "cup", (0.070, 0.105), (0.86, 0.36, 0.52), 0.2, keywords=["smoothie", "shake", "milkshake"]),
    "water": _f("Water", "drink", "cup", (0.070, 0.100), (0.90, 0.94, 0.97), 0.1, keywords=["water", "glass"]),
    "wine": _f("Wine", "drink", "cup", (0.060, 0.085), (0.58, 0.16, 0.22), 0.2, keywords=["wine", "red", "glass"]),
    "beer": _f("Beer", "drink", "cup", (0.066, 0.110), (0.86, 0.62, 0.20), 0.2, keywords=["beer", "lager", "pint"]),
}


# type -> ordered candidate keys used by the image classifier (color matching)
TYPE_CANDIDATES: Dict[str, List[str]] = {}
for _key, _meta in FOOD_ITEMS.items():
    TYPE_CANDIDATES.setdefault(_meta["type"], []).append(_key)


# ---------------------------------------------------------------------------
# Multi-part food recipes
# ---------------------------------------------------------------------------
# A "recipe" expands a single catalogue food into several material-accurate parts
# (bread + filling + lettuce + tomato for a sandwich, mug + saucer + liquid + handle
# for a coffee, ...) so the composed model reads as a real item instead of one bare
# primitive. Each part is positioned relative to the food's own origin: ``dz`` lifts
# it above the surface, ``dx`` / ``dy`` shift it sideways, ``rotz`` spins it.
#
# A part may also carry a raw Sculta-Pipe ``expr`` (a function of the scale) for
# shapes that are not a single named primitive (e.g. a mug handle, a rolled dosa);
# in that case ``shape`` / ``size`` still describe a box/sphere approximation used
# by the trimesh fallback so a model is always produced.


def _rp(shape, size, color, dz=0.0, dx=0.0, dy=0.0, roughness=0.6, metallic=0.0,
        material="food", rotz=0.0, expr=None, alpha=None, transmission=None, ior=None):
    return {
        "shape": shape,
        "size": tuple(size),
        "color": tuple(color),
        "dz": dz,
        "dx": dx,
        "dy": dy,
        "roughness": roughness,
        "metallic": metallic,
        "material": material,
        "rotz": rotz,
        "expr": expr,          # optional lambda(scale) -> raw Sculta-Pipe expression
        # Optional PBR extensions — used for real glass (drinks / tumbler): a drink
        # only reads as a drink when you can see *through* the vessel.
        "alpha": alpha,
        "transmission": transmission,
        "ior": ior,
    }


def _drink_recipe(liquid, glass=(0.90, 0.94, 0.97)):
    """A clear drinking glass with a tinted liquid inside — juice / soda / water."""
    return [
        _rp("cup", (0.066, 0.104), glass, 0.000, roughness=0.06, material="glassware",
            alpha=0.30, transmission=0.92, ior=1.45),
        _rp("cup", (0.056, 0.086), liquid, 0.008, roughness=0.10, material="liquid"),
    ]


FOOD_RECIPES: Dict[str, List[Dict[str, Any]]] = {
    "sandwich": [
        _rp("slab", (0.115, 0.092, 0.015), (0.78, 0.56, 0.32), 0.000, roughness=0.72, material="bread"),
        _rp("slab", (0.102, 0.082, 0.004), (0.95, 0.78, 0.30), 0.015, roughness=0.42, material="cheese"),
        _rp("slab", (0.104, 0.084, 0.011), (0.58, 0.36, 0.22), 0.019, roughness=0.55, material="meat_filling"),
        _rp("slab", (0.110, 0.090, 0.008), (0.36, 0.60, 0.24), 0.030, roughness=0.60, material="lettuce"),
        _rp("disc", (0.088, 0.007), (0.82, 0.20, 0.16), 0.038, roughness=0.42, material="tomato"),
        _rp("slab", (0.115, 0.092, 0.015), (0.80, 0.58, 0.34), 0.045, roughness=0.72, material="bread"),
    ],
    "burger": [
        _rp("dome", (0.105, 0.030), (0.76, 0.54, 0.30), 0.000, roughness=0.68, material="bun"),
        _rp("patty", (0.100, 0.022), (0.42, 0.24, 0.13), 0.028, roughness=0.50, material="meat"),
        _rp("slab", (0.100, 0.100, 0.004), (0.95, 0.72, 0.18), 0.050, roughness=0.40, material="cheese"),
        _rp("disc", (0.094, 0.006), (0.82, 0.20, 0.16), 0.054, roughness=0.42, material="tomato"),
        _rp("slab", (0.104, 0.098, 0.008), (0.36, 0.60, 0.24), 0.060, roughness=0.60, material="lettuce"),
        _rp("dome", (0.106, 0.040), (0.80, 0.58, 0.34), 0.068, roughness=0.68, material="bun"),
    ],
    "coffee": [
        _rp("disc", (0.108, 0.006), (0.95, 0.94, 0.90), 0.000, roughness=0.15,
            material="porcelain", ior=1.52),
        _rp("cup", (0.078, 0.080), (0.96, 0.95, 0.93), 0.007, roughness=0.13,
            material="porcelain", ior=1.52),
        _rp("disc", (0.062, 0.004), (0.30, 0.17, 0.09), 0.075, roughness=0.06,
            material="coffee", ior=1.33),
        _rp("disc", (0.050, 0.003), (0.74, 0.58, 0.42), 0.077, roughness=0.55, material="foam"),
        _rp("blob", (0.012, 0.012, 0.012), (0.96, 0.95, 0.93), 0.020, dx=0.050, roughness=0.13,
            material="porcelain", ior=1.52,
            expr=lambda s: f"torus({0.028 * s:.4f},{0.006 * s:.4f}, segs=24) | rot(90,0,0) | align_z0(0)"),
    ],
    "tea": [
        _rp("disc", (0.120, 0.007), (0.95, 0.94, 0.90), 0.000, roughness=0.15,
            material="porcelain", ior=1.52),
        _rp("cup", (0.076, 0.072), (0.94, 0.92, 0.86), 0.007, roughness=0.13,
            material="porcelain", ior=1.52),
        _rp("disc", (0.060, 0.004), (0.62, 0.36, 0.12), 0.067, roughness=0.06,
            material="tea", ior=1.33),
        _rp("blob", (0.012, 0.012, 0.012), (0.94, 0.92, 0.86), 0.020, dx=0.048, roughness=0.13,
            material="porcelain", ior=1.52,
            expr=lambda s: f"torus({0.026 * s:.4f},{0.006 * s:.4f}, segs=24) | rot(90,0,0) | align_z0(0)"),
    ],
    # Cappuccino: dark glazed cup + gold-rimmed saucer, milky-brown coffee surface and a
    # cream foam cap with latte art. Distinct from a black coffee by its colour + foam.
    "cappuccino": [
        _rp("disc", (0.122, 0.008), (0.17, 0.18, 0.17), 0.000, roughness=0.20,
            material="stoneware", ior=1.5),
        _rp("blob", (0.010, 0.010, 0.010), (0.74, 0.60, 0.30), 0.006, roughness=0.30, metallic=0.5,
            material="gold_rim",
            expr=lambda s: f"torus({0.056 * s:.4f},{0.0026 * s:.4f}, segs=40) | align_z0(0)"),
        _rp("cup", (0.088, 0.080), (0.15, 0.16, 0.15), 0.010, roughness=0.16,
            material="stoneware", ior=1.5,
            expr=lambda s: fluted_cup_expr(0.088 * s, 0.080 * s, flutes=20)),
        _rp("blob", (0.008, 0.008, 0.008), (0.74, 0.60, 0.30), 0.090, roughness=0.28, metallic=0.5,
            material="gold_rim",
            expr=lambda s: f"torus({0.0435 * s:.4f},{0.0018 * s:.4f}, segs=40) | align_z0(0)"),
        _rp("disc", (0.072, 0.004), (0.58, 0.40, 0.24), 0.086, roughness=0.08,
            material="coffee", ior=1.33),
        _rp("disc", (0.062, 0.0035), (0.84, 0.70, 0.54), 0.088, roughness=0.5, material="foam"),
        _rp("dollop", (0.038, 0.011), (0.95, 0.90, 0.82), 0.090, roughness=0.5, material="foam"),
        _rp("blob", (0.012, 0.012, 0.012), (0.15, 0.16, 0.15), 0.026, dx=0.056, roughness=0.16,
            material="stoneware", ior=1.5,
            expr=lambda s: f"torus({0.030 * s:.4f},{0.006 * s:.4f}, segs=24) | rot(90,0,0) | align_z0(0)"),
    ],
    # Black coffee: white ribbed mug on a terracotta saucer, a very dark unfoamed surface.
    "black_coffee": [
        _rp("disc", (0.116, 0.009), (0.72, 0.40, 0.26), 0.000, roughness=0.35, material="terracotta"),
        _rp("cup", (0.084, 0.090), (0.95, 0.94, 0.91), 0.010, roughness=0.13,
            material="porcelain", ior=1.52,
            expr=lambda s: fluted_cup_expr(0.084 * s, 0.090 * s, flutes=20)),
        _rp("disc", (0.068, 0.004), (0.08, 0.05, 0.04), 0.096, roughness=0.04,
            material="coffee", ior=1.33),
        _rp("blob", (0.012, 0.012, 0.012), (0.95, 0.94, 0.91), 0.028, dx=0.052, roughness=0.13,
            material="porcelain", ior=1.52,
            expr=lambda s: f"torus({0.028 * s:.4f},{0.006 * s:.4f}, segs=24) | rot(90,0,0) | align_z0(0)"),
    ],
    # Latte: a taller glass, dark espresso at the base with a milky layer + foam crest.
    "latte": [
        _rp("disc", (0.108, 0.006), (0.95, 0.94, 0.90), 0.000, roughness=0.15,
            material="porcelain", ior=1.52),
        _rp("cup", (0.080, 0.102), (0.95, 0.96, 0.97), 0.007, roughness=0.08,
            material="glassware", alpha=0.55, transmission=0.6, ior=1.45),
        _rp("disc", (0.066, 0.004), (0.36, 0.20, 0.12), 0.070, roughness=0.06,
            material="coffee", ior=1.33),
        _rp("disc", (0.064, 0.016), (0.72, 0.56, 0.40), 0.076, roughness=0.20, material="milk", ior=1.33),
        _rp("dollop", (0.042, 0.013), (0.94, 0.88, 0.78), 0.090, roughness=0.5, material="foam"),
        _rp("blob", (0.012, 0.012, 0.012), (0.95, 0.96, 0.97), 0.028, dx=0.052, roughness=0.08,
            material="glassware", alpha=0.55, transmission=0.6, ior=1.45,
            expr=lambda s: f"torus({0.028 * s:.4f},{0.006 * s:.4f}, segs=24) | rot(90,0,0) | align_z0(0)"),
    ],
    "juice": _drink_recipe((0.94, 0.62, 0.16)),
    "soda": _drink_recipe((0.38, 0.22, 0.14)),
    "water": _drink_recipe((0.86, 0.92, 0.96)),
    "smoothie": _drink_recipe((0.88, 0.40, 0.54)),
    "wine": [
        _rp("cup", (0.058, 0.090), (0.90, 0.94, 0.97), 0.000, roughness=0.06, material="glassware",
            alpha=0.30, transmission=0.92, ior=1.45),
        _rp("cup", (0.050, 0.070), (0.58, 0.16, 0.22), 0.008, roughness=0.08, material="liquid"),
    ],
    "beer": [
        _rp("cup", (0.066, 0.110), (0.90, 0.94, 0.97), 0.000, roughness=0.06, material="glassware",
            alpha=0.30, transmission=0.92, ior=1.45),
        _rp("cup", (0.058, 0.092), (0.86, 0.62, 0.20), 0.008, roughness=0.08, material="liquid"),
        _rp("cup", (0.058, 0.016), (0.98, 0.96, 0.90), 0.092, roughness=0.55, material="foam"),
    ],
    "dosa": [
        _rp("disc", (0.230, 0.006), (0.88, 0.68, 0.34), 0.000, roughness=0.55, material="crepe"),
        _rp("disc", (0.150, 0.004), (0.80, 0.52, 0.22), 0.006, dx=-0.030, roughness=0.60, material="filling"),
        _rp("blob", (0.056, 0.056, 0.056), (0.90, 0.72, 0.40), 0.006, dx=0.055, roughness=0.55,
            material="crepe",
            expr=lambda s: f"cyl({0.028 * s:.4f},{0.150 * s:.4f}, segs=28) | rot(90,0,0) | align_z0(0)"),
    ],
    "pizza": [
        _rp("disc", (0.170, 0.009), (0.84, 0.66, 0.38), 0.000, roughness=0.62, material="dough"),
        _rp("disc", (0.150, 0.004), (0.72, 0.20, 0.14), 0.009, roughness=0.42, material="sauce"),
        _rp("disc", (0.152, 0.006), (0.95, 0.80, 0.36), 0.013, roughness=0.35, material="cheese"),
        _rp("blob", (0.030, 0.030, 0.007), (0.74, 0.18, 0.14), 0.019, dx=0.045, dy=0.020, material="pepperoni"),
        _rp("blob", (0.030, 0.030, 0.007), (0.74, 0.18, 0.14), 0.019, dx=-0.040, dy=0.035, material="pepperoni"),
        _rp("blob", (0.030, 0.030, 0.007), (0.74, 0.18, 0.14), 0.019, dx=0.000, dy=-0.045, material="pepperoni"),
        _rp("blob", (0.030, 0.030, 0.007), (0.74, 0.18, 0.14), 0.019, dx=-0.035, dy=-0.030, material="pepperoni"),
    ],
    "fries": [
        _rp("cup", (0.076, 0.088), (0.72, 0.18, 0.16), 0.000, roughness=0.45, material="carton"),
        _rp("stick", (0.014, 0.014, 0.098), (0.92, 0.72, 0.32), 0.046, dx=-0.016, dy=0.012, rotz=7, material="potato"),
        _rp("stick", (0.014, 0.014, 0.104), (0.90, 0.70, 0.30), 0.046, dx=0.004, dy=0.006, rotz=-5, material="potato"),
        _rp("stick", (0.014, 0.014, 0.094), (0.93, 0.74, 0.34), 0.046, dx=0.018, dy=-0.006, rotz=10, material="potato"),
        _rp("stick", (0.014, 0.014, 0.086), (0.90, 0.70, 0.30), 0.046, dx=-0.006, dy=-0.018, rotz=-3, material="potato"),
        _rp("stick", (0.014, 0.014, 0.100), (0.92, 0.72, 0.32), 0.046, dx=0.010, dy=0.020, rotz=4, material="potato"),
    ],
    "salad": [
        _rp("bowl_vessel", (0.150, 0.055), (0.94, 0.94, 0.92), 0.000, roughness=0.35, material="bowl"),
        _rp("leaf", (0.088, 0.066, 0.014), (0.30, 0.58, 0.26), 0.050, dx=0.020, dy=0.010, roughness=0.6, material="lettuce"),
        _rp("blob", (0.042, 0.042, 0.028), (0.84, 0.20, 0.16), 0.048, dx=-0.032, dy=0.022, roughness=0.4, material="tomato"),
        _rp("blob", (0.036, 0.036, 0.032), (0.62, 0.78, 0.42), 0.050, dx=0.012, dy=-0.036, roughness=0.45, material="cucumber"),
        _rp("blob", (0.032, 0.032, 0.026), (0.90, 0.48, 0.14), 0.052, dx=0.036, dy=-0.014, roughness=0.5, material="carrot"),
    ],
    "wrap": [
        _rp("blob", (0.062, 0.062, 0.062), (0.86, 0.72, 0.50), 0.006, roughness=0.62,
            material="tortilla",
            expr=lambda s: f"cyl({0.034 * s:.4f},{0.150 * s:.4f}, segs=28) | rot(90,0,0) | align_z0(0)"),
        _rp("blob", (0.050, 0.050, 0.032), (0.40, 0.56, 0.24), 0.006, dx=0.060, roughness=0.6, material="filling"),
        _rp("blob", (0.040, 0.040, 0.026), (0.82, 0.20, 0.16), 0.006, dx=-0.060, roughness=0.4, material="tomato"),
    ],
    "pancakes": [
        _rp("patty", (0.115, 0.020), (0.86, 0.66, 0.36), 0.000, roughness=0.55, material="pancake"),
        _rp("patty", (0.112, 0.020), (0.84, 0.64, 0.34), 0.020, roughness=0.55, material="pancake"),
        _rp("patty", (0.108, 0.020), (0.82, 0.62, 0.32), 0.040, roughness=0.55, material="pancake"),
        _rp("disc", (0.070, 0.005), (0.72, 0.50, 0.16), 0.060, roughness=0.35, material="syrup"),
        _rp("blob", (0.026, 0.026, 0.020), (0.92, 0.86, 0.62), 0.062, dx=0.030, dy=0.020, roughness=0.4, material="butter"),
    ],
    # --- additional proteins / mains ---
    "grilled_chicken": [
        _rp("slab", (0.104, 0.078, 0.026), (0.62, 0.34, 0.15), 0.000, roughness=0.55, material="meat"),
        _rp("slab", (0.088, 0.062, 0.004), (0.44, 0.22, 0.10), 0.026, roughness=0.45, material="grill"),
        _rp("leaf", (0.038, 0.028, 0.006), (0.28, 0.54, 0.24), 0.030, dx=0.028, dy=-0.024, roughness=0.60, material="herb"),
        _rp("wedge", (0.030, 0.026, 0.014), (0.92, 0.86, 0.22), 0.030, dx=-0.030, dy=0.022, roughness=0.40, material="lemon"),
    ],
    "steak": [
        _rp("slab", (0.122, 0.090, 0.030), (0.36, 0.16, 0.10), 0.000, roughness=0.48, material="meat"),
        _rp("slab", (0.100, 0.070, 0.003), (0.26, 0.11, 0.07), 0.030, roughness=0.40, material="sear"),
        _rp("leaf", (0.036, 0.026, 0.006), (0.26, 0.50, 0.22), 0.033, dx=0.032, dy=0.022, roughness=0.60, material="herb"),
    ],
    "fried_chicken": [
        _rp("blob", (0.078, 0.062, 0.052), (0.76, 0.50, 0.21), 0.000, roughness=0.72, material="crust"),
        _rp("blob", (0.042, 0.036, 0.032), (0.82, 0.56, 0.25), 0.034, dx=0.034, dy=0.018, roughness=0.72, material="crust"),
        _rp("blob", (0.034, 0.030, 0.026), (0.76, 0.50, 0.22), 0.032, dx=-0.030, dy=-0.014, roughness=0.72, material="crust"),
    ],
    "grilled_salmon": [
        _rp("slab", (0.106, 0.072, 0.030), (0.88, 0.49, 0.34), 0.000, roughness=0.42, material="fish"),
        _rp("slab", (0.086, 0.050, 0.004), (0.78, 0.38, 0.26), 0.030, roughness=0.38, material="sear"),
        _rp("wedge", (0.030, 0.026, 0.014), (0.92, 0.86, 0.22), 0.032, dx=0.046, dy=0.022, roughness=0.40, material="lemon"),
    ],
    "sushi": [
        _rp("patty", (0.046, 0.026), (0.95, 0.94, 0.90), 0.000, roughness=0.55, material="rice"),
        _rp("slab", (0.044, 0.030, 0.012), (0.88, 0.42, 0.30), 0.026, roughness=0.40, material="fish"),
        _rp("slab", (0.050, 0.038, 0.004), (0.16, 0.24, 0.18), 0.014, roughness=0.50, material="nori"),
    ],
    "tacos": [
        _rp("wedge", (0.092, 0.056, 0.042), (0.90, 0.74, 0.42), 0.000, roughness=0.55, material="shell"),
        _rp("blob", (0.052, 0.036, 0.020), (0.48, 0.30, 0.16), 0.020, roughness=0.55, material="filling"),
        _rp("blob", (0.032, 0.026, 0.016), (0.36, 0.60, 0.24), 0.028, dx=0.014, roughness=0.60, material="lettuce"),
        _rp("blob", (0.028, 0.024, 0.014), (0.84, 0.22, 0.16), 0.030, dx=-0.014, roughness=0.45, material="tomato"),
    ],
    "idli": [
        _rp("patty", (0.058, 0.030), (0.96, 0.95, 0.92), 0.000, roughness=0.72, material="rice"),
        _rp("disc", (0.050, 0.004), (0.97, 0.96, 0.93), 0.030, roughness=0.72, material="rice"),
    ],
    "samosa": [
        _rp("wedge", (0.066, 0.062, 0.046), (0.82, 0.62, 0.30), 0.000, roughness=0.60, material="pastry"),
        _rp("blob", (0.034, 0.030, 0.024), (0.86, 0.70, 0.34), 0.030, dx=0.006, dy=-0.006, roughness=0.60, material="pastry"),
    ],
    "momos": [
        _rp("blob", (0.048, 0.042, 0.038), (0.93, 0.91, 0.87), 0.000, roughness=0.60, material="dough"),
        _rp("blob", (0.020, 0.018, 0.014), (0.90, 0.88, 0.84), 0.030, roughness=0.60, material="dough"),
    ],
    "paneer_tikka": [
        _rp("blob", (0.048, 0.048, 0.046), (0.95, 0.88, 0.72), 0.000, roughness=0.50, material="paneer"),
        _rp("blob", (0.036, 0.034, 0.030), (0.86, 0.32, 0.18), 0.026, dx=0.020, dy=0.016, roughness=0.50, material="marinade"),
    ],
    "spring_roll": [
        _rp("slab", (0.094, 0.030, 0.030), (0.90, 0.74, 0.42), 0.000, dy=-0.020, roughness=0.55, material="wrapper"),
        _rp("slab", (0.090, 0.030, 0.030), (0.88, 0.72, 0.40), 0.000, dy=0.020, roughness=0.55, material="wrapper"),
    ],
    "nachos": [
        _rp("wedge", (0.052, 0.046, 0.012), (0.92, 0.74, 0.36), 0.000, dx=-0.030, dy=0.020, rotz=15, roughness=0.50, material="chip"),
        _rp("wedge", (0.052, 0.046, 0.012), (0.90, 0.72, 0.34), 0.006, dx=0.028, dy=0.016, rotz=-12, roughness=0.50, material="chip"),
        _rp("blob", (0.040, 0.030, 0.012), (0.95, 0.76, 0.28), 0.014, roughness=0.35, material="cheese"),
        _rp("blob", (0.022, 0.020, 0.012), (0.72, 0.18, 0.14), 0.020, dx=0.012, dy=0.010, roughness=0.50, material="salsa"),
    ],
    # --- bowls ---
    "noodles": [
        _rp("bowl_vessel", (0.150, 0.058), (0.94, 0.94, 0.92), 0.000, roughness=0.40, material="bowl"),
        _rp("bowl_food", (0.110, 0.036), (0.92, 0.85, 0.62), 0.030, roughness=0.75, material="noodle"),
        _rp("disc", (0.040, 0.008), (0.95, 0.93, 0.90), 0.056, dx=0.028, dy=0.024, roughness=0.40, material="egg"),
        _rp("leaf", (0.036, 0.026, 0.006), (0.30, 0.56, 0.26), 0.058, dx=-0.026, dy=-0.020, roughness=0.60, material="herb"),
    ],
    "pasta": [
        _rp("bowl_vessel", (0.150, 0.055), (0.94, 0.94, 0.92), 0.000, roughness=0.40, material="bowl"),
        _rp("bowl_food", (0.112, 0.034), (0.90, 0.70, 0.42), 0.028, roughness=0.72, material="pasta"),
        _rp("disc", (0.070, 0.006), (0.74, 0.20, 0.14), 0.052, roughness=0.42, material="sauce"),
        _rp("leaf", (0.032, 0.024, 0.006), (0.24, 0.48, 0.22), 0.056, dx=0.020, roughness=0.60, material="basil"),
    ],
    "biryani": [
        _rp("bowl_vessel", (0.155, 0.060), (0.94, 0.94, 0.92), 0.000, roughness=0.40, material="bowl"),
        _rp("bowl_food", (0.118, 0.040), (0.88, 0.66, 0.34), 0.032, roughness=0.82, material="rice"),
        _rp("blob", (0.034, 0.030, 0.022), (0.72, 0.40, 0.22), 0.060, dx=0.026, dy=0.018, roughness=0.60, material="meat"),
        _rp("blob", (0.026, 0.024, 0.016), (0.90, 0.70, 0.30), 0.062, dx=-0.024, dy=-0.016, roughness=0.60, material="garnish"),
    ],
    "curry": [
        _rp("bowl_vessel", (0.150, 0.056), (0.94, 0.94, 0.92), 0.000, roughness=0.40, material="bowl"),
        _rp("bowl_food", (0.112, 0.030), (0.80, 0.42, 0.16), 0.028, roughness=0.40, material="curry"),
        _rp("blob", (0.030, 0.026, 0.018), (0.86, 0.52, 0.22), 0.048, dx=0.022, dy=0.014, roughness=0.50, material="chunks"),
    ],
    "soup": [
        _rp("bowl_vessel", (0.150, 0.058), (0.94, 0.94, 0.92), 0.000, roughness=0.35, material="bowl"),
        _rp("bowl_food", (0.112, 0.024), (0.78, 0.48, 0.24), 0.030, roughness=0.35, material="soup"),
        _rp("leaf", (0.030, 0.022, 0.005), (0.26, 0.50, 0.22), 0.050, dx=0.010, roughness=0.60, material="herb"),
    ],
    # --- egg / dairy / sides ---
    "omelette": [
        _rp("slab", (0.088, 0.072, 0.016), (0.94, 0.86, 0.58), 0.000, roughness=0.45, material="egg"),
        _rp("slab", (0.070, 0.056, 0.008), (0.88, 0.78, 0.46), 0.016, dx=0.006, roughness=0.45, material="fold"),
        _rp("leaf", (0.030, 0.022, 0.005), (0.26, 0.50, 0.22), 0.024, dx=-0.024, dy=0.018, roughness=0.60, material="herb"),
    ],
    "fried_egg": [
        _rp("patty", (0.080, 0.010), (0.95, 0.93, 0.86), 0.000, roughness=0.40, material="white"),
        _rp("blob", (0.036, 0.034, 0.018), (0.96, 0.74, 0.20), 0.010, roughness=0.35, material="yolk"),
    ],
    "yogurt": [
        _rp("bowl_vessel", (0.130, 0.048), (0.95, 0.95, 0.93), 0.000, roughness=0.35, material="bowl"),
        _rp("dome", (0.092, 0.026), (0.96, 0.95, 0.93), 0.028, roughness=0.42, material="yogurt"),
        _rp("blob", (0.024, 0.022, 0.012), (0.84, 0.20, 0.18), 0.048, dx=0.020, dy=0.016, roughness=0.40, material="berry"),
    ],
    "mashed_potato": [
        _rp("dome", (0.078, 0.040), (0.95, 0.93, 0.85), 0.000, roughness=0.78, material="mash"),
        _rp("disc", (0.030, 0.006), (0.97, 0.90, 0.55), 0.036, dx=0.012, dy=0.010, roughness=0.35, material="butter"),
        _rp("leaf", (0.024, 0.018, 0.005), (0.26, 0.50, 0.22), 0.038, dx=-0.020, roughness=0.60, material="herb"),
    ],
    "jacket_potato": [
        _rp("blob", (0.102, 0.062, 0.052), (0.72, 0.54, 0.33), 0.000, roughness=0.78, material="potato"),
        _rp("slab", (0.058, 0.020, 0.006), (0.97, 0.92, 0.62), 0.048, dx=0.012, dy=0.010, roughness=0.40, material="butter"),
    ],
    "garlic_bread": [
        _rp("slab", (0.102, 0.062, 0.020), (0.88, 0.72, 0.44), 0.000, roughness=0.68, material="bread"),
        _rp("slab", (0.092, 0.054, 0.006), (0.94, 0.86, 0.58), 0.020, roughness=0.55, material="butter"),
        _rp("leaf", (0.026, 0.020, 0.004), (0.30, 0.54, 0.26), 0.026, dx=0.020, dy=0.012, roughness=0.65, material="herb"),
    ],
    "croissant": [
        _rp("blob", (0.102, 0.058, 0.042), (0.86, 0.65, 0.35), 0.000, roughness=0.60, material="pastry"),
        _rp("blob", (0.052, 0.044, 0.034), (0.82, 0.60, 0.32), 0.010, dx=-0.052, roughness=0.60, material="pastry"),
        _rp("blob", (0.052, 0.044, 0.034), (0.82, 0.60, 0.32), 0.010, dx=0.052, roughness=0.60, material="pastry"),
    ],
    "bagel": [
        _rp("patty", (0.090, 0.036), (0.84, 0.64, 0.38), 0.000, roughness=0.62, material="bread"),
        _rp("disc", (0.030, 0.010), (0.94, 0.86, 0.62), 0.012, roughness=0.45, material="cream"),
    ],
    "donut": [
        _rp("patty", (0.076, 0.030), (0.88, 0.66, 0.42), 0.000, roughness=0.50, material="dough"),
        _rp("disc", (0.062, 0.008), (0.84, 0.30, 0.42), 0.028, roughness=0.40, material="glaze"),
        _rp("disc", (0.020, 0.006), (0.78, 0.20, 0.32), 0.034, dx=0.016, dy=0.012, roughness=0.40, material="glaze"),
    ],
    "cake_slice": [
        _rp("wedge", (0.078, 0.072, 0.034), (0.90, 0.70, 0.50), 0.000, roughness=0.62, material="sponge"),
        _rp("wedge", (0.080, 0.074, 0.010), (0.94, 0.82, 0.70), 0.034, roughness=0.50, material="cream"),
        _rp("blob", (0.020, 0.018, 0.014), (0.78, 0.20, 0.24), 0.044, dx=-0.012, dy=0.016, roughness=0.40, material="berry"),
    ],
    # Layered chocolate cake slice: sponge base, cream band, glossy ganache top + a
    # sliced strawberry wedge garnish (a flat cut face reads as fruit, never a red ball).
    "chocolate_cake": [
        _rp("wedge", (0.082, 0.078, 0.030), (0.34, 0.20, 0.12), 0.000, roughness=0.72, material="sponge"),
        _rp("wedge", (0.084, 0.080, 0.016), (0.93, 0.86, 0.72), 0.030, roughness=0.45, material="cream"),
        _rp("wedge", (0.086, 0.082, 0.014), (0.24, 0.13, 0.09), 0.046, roughness=0.18, material="ganache"),
        _rp("wedge", (0.032, 0.026, 0.020), (0.86, 0.19, 0.22), 0.060, dx=-0.008, dy=0.014,
            roughness=0.38, material="strawberry", rotz=-24),
    ],
    "cheesecake": [
        _rp("wedge", (0.078, 0.072, 0.014), (0.70, 0.50, 0.28), 0.000, roughness=0.75, material="biscuit"),
        _rp("wedge", (0.080, 0.074, 0.030), (0.95, 0.90, 0.74), 0.014, roughness=0.45, material="cheese"),
        _rp("wedge", (0.080, 0.074, 0.006), (0.86, 0.22, 0.28), 0.044, roughness=0.40, material="coulis"),
    ],
    # Coffee / banana-bread cake served in a small white bowl: brown sponge, a yellow
    # cream swirl and a scatter of nuts on top — three colours and four solids.
    "coffee_cake": [
        _rp("bowl_vessel", (0.088, 0.042), (0.95, 0.94, 0.90), 0.000, roughness=0.30, material="bowl"),
        _rp("blob", (0.058, 0.058, 0.042), (0.33, 0.19, 0.12), 0.012, roughness=0.82, material="sponge"),
        _rp("disc", (0.048, 0.006), (0.27, 0.15, 0.09), 0.052, roughness=0.80, material="sponge"),
        _rp("dollop", (0.044, 0.017), (0.94, 0.84, 0.34), 0.054, roughness=0.45, material="cream"),
        _rp("nut", (0.014, 0.012, 0.011), (0.60, 0.40, 0.22), 0.066, dx=0.009, dy=0.004, roughness=0.5, material="nut"),
        _rp("nut", (0.013, 0.011, 0.010), (0.66, 0.46, 0.26), 0.066, dx=-0.008, dy=0.006, roughness=0.5, material="nut"),
        _rp("nut", (0.012, 0.011, 0.010), (0.58, 0.38, 0.21), 0.064, dx=0.001, dy=-0.009, roughness=0.5, material="nut"),
    ],
    "banana_bread": [
        _rp("slab", (0.104, 0.078, 0.044), (0.44, 0.27, 0.15), 0.000, roughness=0.80, material="sponge"),
        _rp("slab", (0.096, 0.070, 0.010), (0.36, 0.21, 0.12), 0.044, roughness=0.78, material="crumb"),
        _rp("nut", (0.014, 0.012, 0.010), (0.62, 0.42, 0.24), 0.050, dx=0.024, dy=0.012, roughness=0.5, material="nut"),
        _rp("nut", (0.013, 0.011, 0.010), (0.58, 0.38, 0.22), 0.050, dx=-0.020, dy=-0.010, roughness=0.5, material="nut"),
    ],
    "ice_cream": [
        _rp("blob", (0.062, 0.058, 0.036), (0.96, 0.90, 0.82), 0.000, roughness=0.45, material="scoop"),
        _rp("blob", (0.042, 0.040, 0.026), (0.72, 0.44, 0.28), 0.034, dx=0.014, dy=0.010, roughness=0.45, material="scoop"),
    ],
    # Layered dessert / tiramisu in a *glass goblet*: a clear footed glass (foot + stem +
    # bowl) filled with real cocoa / mascarpone-cream / biscuit layers, a cream top and a
    # cocoa dusting. This is the goblet build that matches a tiramisu photo — multi-tone,
    # layered and translucent, never a flat single-colour scoop.
    "layered_dessert": [
        _rp("disc", (0.064, 0.010), (0.90, 0.94, 0.97), 0.000, roughness=0.06,
            material="glassware", alpha=0.32, transmission=0.90, ior=1.45),
        _rp("blob", (0.008, 0.008, 0.008), (0.90, 0.94, 0.97), 0.010, roughness=0.06,
            material="glassware", alpha=0.32, transmission=0.90, ior=1.45,
            expr=lambda s: f"cyl({0.0070 * s:.4f},{0.050 * s:.4f}, segs=24) | align_z0(0)"),
        _rp("cup", (0.092, 0.088), (0.90, 0.94, 0.97), 0.058, roughness=0.06,
            material="glassware", alpha=0.30, transmission=0.92, ior=1.45),
        _rp("disc", (0.072, 0.024), (0.30, 0.19, 0.12), 0.064, roughness=0.55, material="cocoa"),
        _rp("disc", (0.074, 0.028), (0.94, 0.90, 0.78), 0.088, roughness=0.45, material="cream"),
        _rp("disc", (0.072, 0.012), (0.66, 0.46, 0.27), 0.116, roughness=0.72, material="biscuit"),
        _rp("disc", (0.074, 0.014), (0.95, 0.92, 0.84), 0.128, roughness=0.45, material="cream"),
        _rp("disc", (0.066, 0.004), (0.33, 0.21, 0.13), 0.142, roughness=0.62, material="cocoa"),
        _rp("dollop", (0.034, 0.012), (0.96, 0.93, 0.86), 0.144, roughness=0.45, material="cream"),
    ],
    # A layered cold drink — dark coffee base, a milky band and a foam crest in a tall
    # clear glass, so a layered iced coffee is never read as a plain single-tone cup.
    "layered_drink": [
        _rp("cup", (0.070, 0.122), (0.90, 0.94, 0.97), 0.000, roughness=0.06,
            material="glassware", alpha=0.30, transmission=0.92, ior=1.45),
        _rp("disc", (0.056, 0.036), (0.30, 0.19, 0.12), 0.008, roughness=0.20,
            material="coffee", ior=1.33),
        _rp("disc", (0.056, 0.038), (0.74, 0.58, 0.42), 0.044, roughness=0.25,
            material="milk", ior=1.33),
        _rp("disc", (0.054, 0.034), (0.96, 0.93, 0.87), 0.082, roughness=0.45, material="foam"),
    ],
    "fruit_bowl": [
        _rp("bowl_vessel", (0.150, 0.056), (0.94, 0.94, 0.92), 0.000, roughness=0.35, material="bowl"),
        _rp("blob", (0.048, 0.046, 0.044), (0.84, 0.20, 0.16), 0.040, dx=0.026, dy=0.018, roughness=0.40, material="apple"),
        _rp("blob", (0.042, 0.040, 0.038), (0.88, 0.52, 0.14), 0.042, dx=-0.026, dy=0.020, roughness=0.40, material="orange"),
        _rp("blob", (0.036, 0.034, 0.032), (0.94, 0.86, 0.22), 0.046, dy=-0.030, roughness=0.40, material="lemon"),
    ],
}

# Specific named variants that share a base recipe's *geometry* while keeping their own
# catalogue name/label. Detecting "tiramisu" therefore renders the real layered glass
# goblet (with its own name) instead of collapsing to a generic single-shape bowl.
_RECIPE_ALIASES = {
    "tiramisu": "layered_dessert",
    "parfait": "layered_dessert",
    "trifle": "layered_dessert",
    "panna_cotta": "layered_dessert",
    "mousse": "layered_dessert",
    "verrine": "layered_dessert",
}
for _alias, _base in _RECIPE_ALIASES.items():
    FOOD_RECIPES.setdefault(_alias, FOOD_RECIPES.get(_base, []))


def recipe_parts(key: str, scale: float = 1.0) -> Optional[List[Dict[str, Any]]]:
    """Expand a catalogue food key into scaled, positioned recipe parts (or ``None``)."""
    recipe = FOOD_RECIPES.get(key)
    if not recipe:
        return None
    parts: List[Dict[str, Any]] = []
    for p in recipe:
        q = dict(p)
        q["size"] = tuple(v * scale for v in p.get("size", ()))
        q["dz"] = p.get("dz", 0.0) * scale
        q["dx"] = p.get("dx", 0.0) * scale
        q["dy"] = p.get("dy", 0.0) * scale
        parts.append(q)
    return parts


def recipe_extent(key: str, scale: float = 1.0) -> float:
    """Approximate horizontal half-extent (metres) of a recipe, for layout spacing."""
    parts = recipe_parts(key, scale)
    if not parts:
        return 0.05
    half = 0.02
    for p in parts:
        size = p.get("size") or (0.05, 0.05, 0.03)
        shape = p["shape"]
        if shape in ("slab", "blob", "stick", "leaf"):
            local = max(size[0], size[1]) / 2.0 if len(size) > 1 else size[0] / 2.0
        else:
            local = size[0] / 2.0
        local = abs(p.get("dx", 0.0)) + abs(p.get("dy", 0.0)) + local
        half = max(half, local)
    return half


# ---------------------------------------------------------------------------
# Serving colour palette (auto-detected colour + optional override)
# ---------------------------------------------------------------------------

SERVING_COLORS: List[Dict[str, Any]] = [
    {"key": "ivory", "label": "Ivory", "color": (0.949, 0.933, 0.898)},
    {"key": "white", "label": "White", "color": (0.980, 0.980, 0.980)},
    {"key": "bone", "label": "Bone", "color": (0.886, 0.863, 0.804)},
    {"key": "slate", "label": "Slate Grey", "color": (0.275, 0.290, 0.314)},
    {"key": "charcoal", "label": "Charcoal", "color": (0.149, 0.157, 0.173)},
    {"key": "terracotta", "label": "Terracotta", "color": (0.745, 0.431, 0.306)},
    {"key": "sage", "label": "Sage", "color": (0.588, 0.659, 0.557)},
    {"key": "sky", "label": "Sky Blue", "color": (0.627, 0.745, 0.839)},
    {"key": "rose", "label": "Rose", "color": (0.839, 0.651, 0.659)},
    {"key": "wood", "label": "Wood", "color": (0.600, 0.400, 0.220)},
]


def serving_palette_payload() -> List[Dict[str, Any]]:
    return [
        {"key": c["key"], "label": c["label"], "color": [round(v * 255) for v in c["color"]]}
        for c in SERVING_COLORS
    ]


# ---------------------------------------------------------------------------
# Tableware / extras (the "additional items" list in the UI)
# ---------------------------------------------------------------------------

def _u(key, label, category, default, max_count, material, color, roughness, metallic, keywords=(), icon="🍽"):
    return {
        "key": key,
        "label": label,
        "category": category,     # 'serving' | 'utensil' | 'accessory'
        "default": default,
        "max": max_count,
        "material": material,
        "color": tuple(color),
        "roughness": roughness,
        "metallic": metallic,
        "keywords": list(keywords),
        "icon": icon,
    }


ADDITIONAL_ITEMS: List[Dict[str, Any]] = [
    # Warm off-white porcelain (#ede8df) — never a blown-out pure #FFFFFF disc.
    _u("plate", "Plate", "serving", 1, 1, "porcelain", (0.929, 0.910, 0.875), 0.38, 0.0, ["plate", "porcelain", "dish"], "🍽️"),
    _u("bowl", "Bowl", "serving", 0, 1, "stoneware", (0.32, 0.34, 0.37), 0.38, 0.0, ["bowl", "basin"], "🥣"),
    _u("board", "Wooden Board", "serving", 0, 1, "oak", (0.60, 0.40, 0.22), 0.52, 0.0, ["board", "wood", "platter", "tray"], "🪵"),
    _u("slate", "Slate Slab", "serving", 0, 1, "slate", (0.20, 0.21, 0.23), 0.50, 0.02, ["slate", "stone", "rock"], "⬛"),
    # Real brushed/polished steel: bright silver base + high metallic so it catches
    # light like real cutlery (never black, never flat grey).
    _u("spoon", "Spoon", "utensil", 0, 6, "steel", (0.815, 0.835, 0.870), 0.27, 0.85, ["spoon", "cutlery", "silverware"], "🥄"),
    _u("fork", "Fork", "utensil", 0, 6, "steel", (0.815, 0.835, 0.870), 0.27, 0.85, ["fork", "cutlery"], "🍴"),
    _u("knife", "Knife", "utensil", 0, 4, "steel", (0.800, 0.822, 0.860), 0.24, 0.85, ["knife", "cutlery", "blade"], "🔪"),
    _u("chopsticks", "Chopsticks", "utensil", 0, 3, "bamboo", (0.72, 0.55, 0.32), 0.5, 0.0, ["chopsticks", "sticks"], "🥢"),
    _u("straw", "Straw", "utensil", 0, 4, "plastic", (0.90, 0.22, 0.22), 0.4, 0.0, ["straw", "tube"], "🥤"),
    # Muted natural linen (#f0ebe3) — warm off-white, never blown-out pure white.
    _u("napkin", "Napkin", "accessory", 0, 4, "linen", (0.941, 0.922, 0.890), 0.90, 0.0, ["napkin", "tissue", "serviette"], "🧻"),
    _u("glass", "Glass", "accessory", 0, 4, "glass", (0.86, 0.92, 0.96), 0.1, 0.0, ["glass", "cup", "tumbler"], "🥛"),
    _u("ramekin", "Condiment Cup", "accessory", 0, 4, "porcelain", (0.94, 0.93, 0.90), 0.3, 0.0, ["ramekin", "condiment", "dip", "sauce cup"], "🧂"),
    _u("saucer", "Saucer", "serving", 0, 4, "porcelain", (0.90, 0.88, 0.84), 0.25, 0.0, ["saucer", "coaster", "underplate", "tea plate", "sub plate", "subplate"], "⭕"),
    _u("tray", "Serving Tray", "serving", 0, 1, "copper", (0.72, 0.45, 0.26), 0.35, 0.6, ["tray", "metal", "platter"], "🟫"),
]

ADDITIONAL_BY_KEY = {item["key"]: item for item in ADDITIONAL_ITEMS}
SERVING_ITEM_KEYS = {"plate", "bowl", "board", "slate", "tray"}


def additional_items_payload() -> List[Dict[str, Any]]:
    """Serialisable list handed to the UI."""
    out = []
    for item in ADDITIONAL_ITEMS:
        out.append(
            {
                "key": item["key"],
                "label": item["label"],
                "category": item["category"],
                "default": item["default"],
                "max": item["max"],
                "icon": item["icon"],
                "color": [round(c * 255) for c in item["color"]],
            }
        )
    return out


def serving_surface_payload() -> List[Dict[str, Any]]:
    out = []
    for key, spec in SERVING_SURFACES.items():
        out.append(
            {
                "key": key,
                "label": spec["label"],
                "color": [round(c * 255) for c in spec["color"]],
            }
        )
    return out


# ---------------------------------------------------------------------------
# Auto-sizing wooden base (the board everything rests on)
# ---------------------------------------------------------------------------

# Warm oak, and the matching matte wood roughness. The base is deliberately a *matte*
# natural wood (not varnish) so it never reads as plastic.
BASE_WOOD_COLOR: Tuple[float, float, float] = (0.520, 0.352, 0.196)
BASE_WOOD_ROUGHNESS = 0.66


def wooden_base_expr(
    radius: Optional[float] = None,
    half_x: Optional[float] = None,
    half_y: Optional[float] = None,
    thickness: float = 0.032,
    color: Optional[Tuple[float, float, float]] = None,
) -> Tuple[str, float]:
    """
    Build a *medium-thickness* wooden base and return ``(expression, top_z)``.

    The caller sizes it from the measured footprint of every item in the scene, so it
    always fully supports the plate **and** everything placed around it — nothing hangs
    off in mid-air or gets clipped.

    Pass ``radius`` for a round base, or ``half_x``/``half_y`` for a rectangular board.
    """
    col = color or BASE_WOOD_COLOR
    t = max(0.012, float(thickness))
    mat = (
        f'| mat("oak", color=({col[0]:.3f},{col[1]:.3f},{col[2]:.3f}), '
        f"roughness={BASE_WOOD_ROUGHNESS}, metallic=0.0)"
    )

    if radius and radius > 0:
        r = float(radius)
        edge = min(t * 0.45, r * 0.06)
        prof = [
            (0.0, 0.000),
            (r - edge, 0.000),
            (r - edge * 0.35, edge * 0.5),
            (r, t * 0.42),
            (r, t * 0.72),
            (r - edge * 0.35, t - edge * 0.5),
            (r - edge, t),
            (0.0, t),
        ]
        return _rev(prof, 96) + f" {mat}", t

    hx = float(half_x or 0.20)
    hy = float(half_y or 0.14)
    bev = _safe_bevel(hx, hy, t, ratio=0.30)
    expr = (
        f"box({2 * hx:.4f},{2 * hy:.4f},{t:.4f}) | bevel(all,{bev:.4f},segs=4) "
        f"| align_z0(0) {mat}"
    )
    return expr, t



# ---------------------------------------------------------------------------
# Tableware builders (Sculta-Pipe)
# ---------------------------------------------------------------------------

# Bright "silverware" base colour with a high metallic factor (0.85) so cutlery catches
# light like real polished steel in modern viewers (model-viewer / AR both supply an
# environment map). The base colour is kept bright so it never reads black on the
# fallback studio render either.
UTENSIL_SILVER: Tuple[float, float, float] = (0.815, 0.835, 0.870)


def _steel(color, roughness=0.27, metallic=0.85) -> str:
    return (
        f'| mat("steel", color=({color[0]:.3f},{color[1]:.3f},{color[2]:.3f}), '
        f"metallic={metallic}, roughness={roughness})"
    )


def utensil_expr(key: str, scale: float = 1.0, color: Optional[Tuple[float, float, float]] = None) -> str:
    """Return a Sculta-Pipe expression for one tableware piece (base at z=0, XY centred)."""
    item = ADDITIONAL_BY_KEY.get(key)
    col = color or (item["color"] if item else UTENSIL_SILVER)
    s = max(0.5, min(scale, 1.6))
    mat = _steel(col)

    if key == "spoon":
        handle = f"box({0.082 * s:.4f},{0.010 * s:.4f},{0.0042 * s:.4f}) | bevel(all,{0.0022 * s:.4f},segs=3)"
        tip = f"sphere(1, segs=16, rings=8) | scale({0.007 * s:.4f},{0.005 * s:.4f},{0.0024 * s:.4f})"
        neck = f"box({0.020 * s:.4f},{0.0075 * s:.4f},{0.0034 * s:.4f})"
        bowl = f"sphere(1, segs=24, rings=12) | scale({0.023 * s:.4f},{0.017 * s:.4f},{0.0075 * s:.4f})"
        return (
            f"{handle} | add({neck}, at=[({0.050 * s:.4f},0,0.0006)]) "
            f"| add({bowl}, at=[({0.076 * s:.4f},0,0.0015)]) "
            f"| add({tip}, at=[({-0.040 * s:.4f},0,0.0022)]) "
            f"| align_z0(0) {mat}"
        )

    if key == "fork":
        handle = f"box({0.078 * s:.4f},{0.011 * s:.4f},{0.0040 * s:.4f}) | bevel(all,{0.0018 * s:.4f},segs=3)"
        neck = f"box({0.022 * s:.4f},{0.013 * s:.4f},{0.0032 * s:.4f})"
        head = f"box({0.030 * s:.4f},{0.016 * s:.4f},{0.0028 * s:.4f}) | bevel(all,{0.003 * s:.4f},segs=2)"
        tine = f"box({0.030 * s:.4f},{0.0026 * s:.4f},{0.0028 * s:.4f}) | bevel(all,{0.0012 * s:.4f},segs=2)"
        ats = (
            f"[({0.072 * s:.4f},{-0.0056 * s:.4f},0.0014),({0.072 * s:.4f},{-0.0019 * s:.4f},0.0014),"
            f"({0.072 * s:.4f},{0.0019 * s:.4f},0.0014),({0.072 * s:.4f},{0.0056 * s:.4f},0.0014)]"
        )
        return (
            f"{handle} | add({neck}, at=[({0.048 * s:.4f},0,0.0004)]) "
            f"| add({head}, at=[({0.063 * s:.4f},0,0.0006)]) "
            f"| add({tine}, at={ats}) | align_z0(0) {mat}"
        )

    if key == "knife":
        blade_pts = (
            f"[({-0.028 * s:.4f},{0.010 * s:.4f}),({0.030 * s:.4f},{0.006 * s:.4f}),"
            f"({0.052 * s:.4f},{0.0015 * s:.4f}),({0.056 * s:.4f},0),({0.052 * s:.4f},{-0.0015 * s:.4f}),"
            f"({0.030 * s:.4f},{-0.004 * s:.4f}),({-0.028 * s:.4f},{-0.006 * s:.4f})]"
        )
        blade = f"extrude2d({blade_pts}, {0.0022 * s:.4f}, {0.006 * s:.4f})"
        handle = f"box({0.052 * s:.4f},{0.015 * s:.4f},{0.011 * s:.4f}) | bevel(all,{0.004 * s:.4f},segs=3)"
        return (
            f"{blade} | add({handle}, at=[({-0.054 * s:.4f},0,{0.0055 * s:.4f})]) "
            f"| align_z0(0) {mat}"
        )

    if key == "chopsticks":
        stick = f"cyl({0.0032 * s:.4f},{0.20 * s:.4f}, segs=10)"
        ats = f"[(-0.006 * s:.4f,0,0),(0.006 * s:.4f,0,0)]"
        return (
            f"{stick} | rot(0,90,0) | add({stick} | rot(0,90,0), at={ats}) "
            f"| rot(0,4,0) | align_z0(0) "
            f'| mat("bamboo", color=({col[0]:.3f},{col[1]:.3f},{col[2]:.3f}), roughness=0.5)'
        )

    if key == "straw":
        return (
            f"pipe({0.0042 * s:.4f},{0.0032 * s:.4f},{0.135 * s:.4f}) | rot(0,74,0) | align_z0(0)"
            f'| mat("plastic", color=({col[0]:.3f},{col[1]:.3f},{col[2]:.3f}), roughness=0.4)'
        )

    if key == "napkin":
        # A real *bundle* of ~25 folded linen serviettes — a genuinely stacked packet of
        # sheets (≈2 cm folded height), never one flat white shape. Every sheet is a thin
        # linen pad carrying a small alternating rotation + sideways drift so the stack
        # reads as layered cloth, with the top sheet sitting slightly proud like the fold
        # of a served napkin.
        sheets = 25
        w = 0.092 * s
        tsheet = 0.00078 * s
        ths = [tsheet * (1.0 + 0.15 * ((i % 3) - 1)) for i in range(sheets)]
        # Sheet 0 is the base part (box is origin-centred); every later sheet is unioned on
        # with the exact centre height that keeps the stack seamless.
        z = ths[0] * 0.5
        body = f"box({w:.4f},{w:.4f},{ths[0]:.5f})"
        for i in range(1, sheets):
            top = i == sheets - 1
            ang = (4.5 if i % 2 else -4.0) + ((i % 4) - 1.5) * 0.7
            dx = 0.0009 * s * (((i * 7) % 5) - 2) / 2.0
            dy = 0.0007 * s * (((i * 5) % 5) - 2) / 2.0
            hh = w * (0.96 if top else 1.0)
            sheet = f"box({hh:.4f},{hh:.4f},{ths[i]:.5f}) | rot(0,0,{ang:.2f})"
            zc = z + ths[i] * 0.5
            body += f" | add({sheet}, at=[({dx:.5f},{dy:.5f},{zc:.5f})])"
            z += ths[i]
        return (
            f"{body} | align_z0(0) "
            f'| mat("linen", color=({col[0]:.3f},{col[1]:.3f},{col[2]:.3f}), roughness=0.90)'
        )

    if key == "glass":
        return (
            shape_cup(0.062 * s, 0.095 * s)
            + f'| mat("glassware", color=({col[0]:.3f},{col[1]:.3f},{col[2]:.3f}), alpha=0.35, roughness=0.08, transmission=0.9, ior=1.45)'
        )

    if key == "ramekin":
        return shape_cup(0.052 * s, 0.028 * s) + f'| mat("stoneware", color=({col[0]:.3f},{col[1]:.3f},{col[2]:.3f}), roughness=0.3)'

    if key == "saucer":
        # A real shallow dish: flat well, low upturned lip and a small foot — this is the
        # "sub-plate" a cup of coffee sits on, not a second dinner plate.
        r = 0.058 * s
        prof = [
            (0, 0.000), (r * 0.30, 0.000), (r * 0.62, 0.003), (r * 0.86, 0.010),
            (r * 1.00, 0.022), (r * 0.94, 0.021), (r * 0.72, 0.011), (r * 0.40, 0.009),
            (0, 0.009),
        ]
        return (
            _rev(prof, 48) + " | align_z0(0) "
            f'| mat("porcelain", color=({col[0]:.3f},{col[1]:.3f},{col[2]:.3f}), roughness=0.2, ior=1.52)'
        )

    if key == "tray":
        return (
            f"box({0.30 * s:.4f},{0.20 * s:.4f},{0.014 * s:.4f}) | bevel(all,{0.05 * s:.4f},segs=4) "
            f"| bevel(top_rim,{0.006 * s:.4f},segs=2) | align_z0(0) "
            f'| mat("copper", color=({col[0]:.3f},{col[1]:.3f},{col[2]:.3f}), metallic=0.6, roughness=0.35)'
        )

    if key in ("plate", "bowl", "board", "slate"):
        expr, _top, _fp = serving_expr(key, col)
        return expr

    # Unknown extra -> a small neutral block so nothing is ever dropped silently
    return f"box(0.04,0.04,0.012) | bevel(all,0.004,segs=2) | align_z0(0) {mat}"


# ---------------------------------------------------------------------------
# Search + lookup
# ---------------------------------------------------------------------------

def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


def _score(query: str, name: str, keywords: List[str], label: str) -> float:
    q = _norm(query)
    if not q:
        return 0.0
    name_n = _norm(name.replace("_", " "))
    label_n = _norm(label)
    if q == name_n or q == label_n:
        return 1.0
    best = max(difflib.SequenceMatcher(None, q, label_n).ratio(), difflib.SequenceMatcher(None, q, name_n).ratio())
    if q in label_n or label_n.startswith(q):
        best = max(best, 0.9)
    for kw in keywords:
        k = _norm(kw)
        if not k:
            continue
        if q == k:
            best = max(best, 0.98)
        elif q in k or k in q:
            best = max(best, 0.85)
        else:
            best = max(best, difflib.SequenceMatcher(None, q, k).ratio() * 0.9)
    return best


def get_all_library_entries() -> List[Dict[str, Any]]:
    entries: List[Dict[str, Any]] = []
    for key, meta in FOOD_ITEMS.items():
        entries.append(
            {
                "key": key,
                "label": meta["label"],
                "kind": "food",
                "type": meta["type"],
                "shape": meta["shape"],
                "color": [round(c * 255) for c in meta["color"]],
                "keywords": meta["keywords"],
            }
        )
    for item in ADDITIONAL_ITEMS:
        entries.append(
            {
                "key": item["key"],
                "label": item["label"],
                "kind": "extra",
                "type": item["category"],
                "shape": None,
                "color": [round(c * 255) for c in item["color"]],
                "keywords": item["keywords"],
            }
        )
    return entries


_LIBRARY_CACHE: Optional[List[Dict[str, Any]]] = None


def search_library(query: str, limit: int = 12) -> List[Dict[str, Any]]:
    """Fuzzy-search the catalogue (foods + tableware) and return ranked matches."""
    global _LIBRARY_CACHE
    if _LIBRARY_CACHE is None:
        _LIBRARY_CACHE = get_all_library_entries()

    q = (query or "").strip()
    if not q:
        return _LIBRARY_CACHE[:limit]

    scored = []
    for entry in _LIBRARY_CACHE:
        score = _score(q, entry["key"], entry["keywords"], entry["label"])
        if score >= 0.55:
            scored.append((score, entry))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [dict(entry, score=round(score, 3)) for score, entry in scored[:limit]]


def resolve_food(name: str) -> Optional[Tuple[str, Dict[str, Any]]]:
    """Best catalogue match for a free-text food name, or ``None``."""
    if not name:
        return None
    matches = [m for m in search_library(name, limit=6) if m.get("kind") == "food"]
    if not matches:
        return None
    best = matches[0]
    if best.get("score", 0) < 0.55:
        return None
    return best["key"], FOOD_ITEMS[best["key"]]


def classify_component(type_key: str, rgb: Tuple[int, int, int]) -> Tuple[str, Dict[str, Any], float]:
    """
    Pick the closest catalogue food for a detected pixel region given its coarse
    type (from the segmentation) and mean colour.
    """
    type_key = type_key if type_key in TYPE_CANDIDATES else "unknown"
    candidates = TYPE_CANDIDATES.get(type_key) or TYPE_CANDIDATES.get("unknown") or []
    if not candidates:
        candidates = list(FOOD_ITEMS.keys())

    target = [c / 255.0 for c in rgb]
    best_key = candidates[0]
    best_dist = 1e9
    for key in candidates:
        ref = FOOD_ITEMS[key]["color"]
        dist = sum((ref[i] - target[i]) ** 2 for i in range(3))
        if dist < best_dist:
            best_dist = dist
            best_key = key
    # map a small colour distance to a friendly confidence
    conf = max(0.45, min(0.97, 1.0 - (best_dist ** 0.5) * 0.85))
    return best_key, FOOD_ITEMS[best_key], round(conf, 3)
