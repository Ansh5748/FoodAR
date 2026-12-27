"""Procedural prop library for DishLook v2 parametric 3D venues.

Every prop is a lightweight, JSON-serialisable *recipe* (a short list of primitive
`parts`) that the browser renderer expands into real geometry. Nothing here is a
bare box/sphere: props are composite (a chair has a seat, four legs and a back; a
string-light has a cable, bulbs and posts) so scenes read as real hospitality
spaces rather than CAD placeholders.

The frontend `PropLibrary` / `SceneViewer` components consume these recipes 1:1,
so keep the schema stable:

    shape   : box | cylinder | sphere | cone | torus | capsule | plane
    size    : [x, y, z]  (for cylinder: [radius_top, radius_bottom, height])
    pos/rot : [x, y, z]  (metres / radians)
    color   : hex string
    rough   : 0..1 PBR roughness
    metal   : 0..1 PBR metalness
    opacity : 0..1 (transparent when < 1)
    emissive: hex string or null (glow)

All 100% free/open-source; no external asset files.
"""

from typing import Any, Dict, List, Optional

# ---- palette --------------------------------------------------------------------
OFF_WHITE = "#ede8df"   # warm ceramic (never pure #FFFFFF)
ESPRESSO = "#1a100c"    # dark wood / metal trim
WOOD = "#8b5e34"
WOOD_LIGHT = "#b98a56"
BLACK_METAL = "#20242b"
BRASS = "#c9a227"
GREY = "#9aa1ab"
STONE = "#6b7280"
LEAF = "#2f7d32"
LEAF_DARK = "#1f5b24"
LEAF_LIGHT = "#5aa84f"
BARK = "#6b4a2b"
GLASS = "#bcd7e6"
FABRIC = "#c06a4a"
FABRIC_2 = "#3f5a7a"
CUSHION = "#d9c7a3"
NEON_PINK = "#ff3d81"
NEON_CYAN = "#22d3ee"
BULB = "#ffd88a"
CARPET = "#7a4a3a"
MARBLE = "#d9d4cc"


def _p(
    shape: str,
    size: List[float],
    pos: Optional[List[float]] = None,
    color: str = GREY,
    rough: float = 0.7,
    metal: float = 0.05,
    rot: Optional[List[float]] = None,
    opacity: float = 1.0,
    emissive: Optional[str] = None,
) -> Dict[str, Any]:
    return {
        "shape": shape,
        "size": [float(s) for s in size],
        "pos": [float(v) for v in (pos or [0, 0, 0])],
        "rot": [float(v) for v in (rot or [0, 0, 0])],
        "color": color,
        "rough": float(rough),
        "metal": float(metal),
        "opacity": float(opacity),
        "emissive": emissive,
    }


def _prop(
    pid: str,
    name: str,
    category: str,
    footprint: List[float],
    parts: List[Dict[str, Any]],
    *,
    tags: Optional[List[str]] = None,
    seats: int = 0,
) -> Dict[str, Any]:
    return {
        "id": pid,
        "name": name,
        "category": category,
        "tags": tags or [],
        "footprint": {"w": footprint[0], "d": footprint[1], "h": footprint[2]},
        "seats": seats,
        "parts": parts,
    }


# ---- reusable part clusters -----------------------------------------------------
def _chair_parts(seat_color: str = CUSHION, frame: str = WOOD) -> List[Dict[str, Any]]:
    return [
        _p("box", [0.44, 0.06, 0.44], [0, 0.45, 0], seat_color, 0.75),
        _p("box", [0.44, 0.5, 0.06], [0, 0.72, -0.19], seat_color, 0.75),
        _p("box", [0.04, 0.45, 0.04], [0.19, 0.22, 0.19], frame, 0.6),
        _p("box", [0.04, 0.45, 0.04], [-0.19, 0.22, 0.19], frame, 0.6),
        _p("box", [0.04, 0.45, 0.04], [0.19, 0.22, -0.19], frame, 0.6),
        _p("box", [0.04, 0.45, 0.04], [-0.19, 0.22, -0.19], frame, 0.6),
    ]


def _table_parts(top: str = OFF_WHITE, legs: str = WOOD, radius: float = 0.6) -> List[Dict[str, Any]]:
    return [
        _p("cylinder", [radius, radius, 0.06], [0, 0.74, 0], top, 0.45, 0.05),
        _p("cylinder", [0.06, 0.07, 0.7], [0, 0.36, 0], legs, 0.6),
        _p("cylinder", [radius * 0.45, radius * 0.5, 0.05], [0, 0.02, 0], legs, 0.6),
    ]


def _plant_parts(pot: str = "#b98a56", foliage: str = LEAF, height: float = 1.2) -> List[Dict[str, Any]]:
    parts = [
        _p("cylinder", [0.22, 0.18, 0.34], [0, 0.17, 0], pot, 0.7),
        _p("cylinder", [0.24, 0.24, 0.04], [0, 0.35, 0], "#3a2a1a", 0.9),
    ]
    blobs = [(0.0, 0.9, 0.0), (0.18, 0.78, 0.1), (-0.16, 0.82, -0.12), (0.1, 1.02, -0.14)]
    for i, (x, y, z) in enumerate(blobs):
        parts.append(_p("sphere", [0.26, 0.26, 0.26], [x, height * y, z], foliage if i % 2 == 0 else LEAF_DARK, 0.85))
    return parts


def _string_lights(x_span: float = 4.0) -> List[Dict[str, Any]]:
    parts = [
        _p("box", [x_span, 0.03, 0.03], [0, 2.6, 0], ESPRESSO, 0.5),
        _p("cylinder", [0.04, 0.04, 2.6], [-x_span / 2, 1.3, 0], BLACK_METAL, 0.4, 0.6),
        _p("cylinder", [0.04, 0.04, 2.6], [x_span / 2, 1.3, 0], BLACK_METAL, 0.4, 0.6),
    ]
    for i in range(7):
        x = -x_span / 2 + (i + 0.5) * (x_span / 7)
        parts.append(_p("sphere", [0.07, 0.07, 0.07], [x, 2.5, 0], BULB, 0.3, 0.0, emissive=BULB))
    return parts


def _umbrella_parts(canopy: str = "#e8dcc8", pole: str = BLACK_METAL) -> List[Dict[str, Any]]:
    return [
        _p("cylinder", [0.05, 0.05, 2.4], [0, 1.2, 0], pole, 0.4, 0.5),
        _p("cone", [1.5, 1.5, 0.5], [0, 2.5, 0], canopy, 0.85),
        _p("cylinder", [0.02, 0.02, 2.4], [0, 1.2, 0], pole, 0.4, 0.5),
        _p("cylinder", [0.35, 0.4, 0.08], [0, 0.04, 0], STONE, 0.9),
    ]


def _sofa_parts(color: str = FABRIC_2, seats: int = 2) -> List[Dict[str, Any]]:
    width = 0.6 * seats
    return [
        _p("box", [width, 0.16, 0.85], [0, 0.42, 0], color, 0.85),
        _p("box", [width, 0.5, 0.18], [0, 0.62, -0.33], color, 0.85),
        _p("box", [0.16, 0.4, 0.85], [-width / 2 + 0.08, 0.5, 0], color, 0.85),
        _p("box", [0.16, 0.4, 0.85], [width / 2 - 0.08, 0.5, 0], color, 0.85),
        _p("box", [width - 0.2, 0.06, 0.7], [0, 0.53, 0.02], CUSHION, 0.8),
        _p("box", [0.06, 0.34, 0.06], [width / 2 - 0.1, 0.17, 0.36], ESPRESSO, 0.5),
        _p("box", [0.06, 0.34, 0.06], [-width / 2 + 0.1, 0.17, 0.36], ESPRESSO, 0.5),
    ]


def _stool_parts(seat: str = WOOD, leg: str = BLACK_METAL) -> List[Dict[str, Any]]:
    parts = [_p("cylinder", [0.18, 0.18, 0.06], [0, 0.78, 0], seat, 0.6)]
    for a, x, z in [(0, 0.13, 0.13), (1, -0.13, 0.13), (2, 0.13, -0.13), (3, -0.13, -0.13)]:
        parts.append(_p("cylinder", [0.02, 0.02, 0.78], [x, 0.39, z], leg, 0.35, 0.6))
    parts.append(_p("torus", [0.14, 0.02], [0, 0.24, 0], leg, 0.35, 0.6, rot=[1.5708, 0, 0]))
    return parts


def _npc_parts(shirt: str = "#334155", skin: str = "#e8b28a", pants: str = "#1f2937") -> List[Dict[str, Any]]:
    """Simple but human-readable standing figure (head, torso, arms, legs)."""
    return [
        _p("capsule", [0.15, 0.34], [0, 0.95, 0], shirt, 0.7),
        _p("sphere", [0.14, 0.14, 0.14], [0, 1.32, 0], skin, 0.55),
        _p("box", [0.08, 0.34, 0.08], [0.19, 1.0, 0], shirt, 0.7),
        _p("box", [0.08, 0.34, 0.08], [-0.19, 1.0, 0], shirt, 0.7),
        _p("box", [0.11, 0.62, 0.12], [0.08, 0.31, 0], pants, 0.7),
        _p("box", [0.11, 0.62, 0.12], [-0.08, 0.31, 0], pants, 0.7),
    ]


def _seated_npc_parts(shirt: str = "#475569", skin: str = "#e8b28a") -> List[Dict[str, Any]]:
    return [
        _p("capsule", [0.15, 0.3], [0, 0.86, 0], shirt, 0.7),
        _p("sphere", [0.14, 0.14, 0.14], [0, 1.2, 0], skin, 0.55),
        _p("box", [0.11, 0.5, 0.4], [0.09, 0.55, 0.16], "#1f2937", 0.7),
        _p("box", [0.11, 0.5, 0.4], [-0.09, 0.55, 0.16], "#1f2937", 0.7),
        _p("box", [0.08, 0.3, 0.08], [0.18, 0.85, 0.1], shirt, 0.7),
        _p("box", [0.08, 0.3, 0.08], [-0.18, 0.85, 0.1], shirt, 0.7),
    ]


# ---- catalog --------------------------------------------------------------------
PROP_CATALOG: List[Dict[str, Any]] = [
    # ---- seating (12) -----------------------------------------------------------
    _prop("dining_chair", "Dining Chair", "seating", [0.45, 0.5, 0.9], _chair_parts(), tags=["indoor", "dining"], seats=1),
    _prop("armchair", "Armchair", "seating", [0.7, 0.75, 0.85], _chair_parts(CUSHION, WOOD_LIGHT) + [_p("box", [0.12, 0.4, 0.85], [0.3, 0.55, 0], WOOD_LIGHT, 0.6), _p("box", [0.12, 0.4, 0.85], [-0.3, 0.55, 0], WOOD_LIGHT, 0.6)], seats=1),
    _prop("lounge_chair", "Lounge Chair", "seating", [0.7, 0.8, 0.9], _chair_parts("#2f3a4a", BLACK_METAL) + [_p("cylinder", [0.3, 0.3, 0.1], [0, 0.3, 0.05], CUSHION, 0.8)], seats=1),
    _prop("barstool", "Bar Stool", "seating", [0.4, 0.4, 1.0], _stool_parts(), tags=["bar"], seats=1),
    _prop("sofa_2seat", "Two-Seat Sofa", "seating", [1.5, 0.95, 0.85], _sofa_parts(FABRIC_2, 2), seats=2),
    _prop("sofa_3seat", "Three-Seat Sofa", "seating", [2.1, 0.95, 0.85], _sofa_parts(FABRIC_2, 3), seats=3),
    _prop("bench", "Wooden Bench", "seating", [1.6, 0.45, 0.5], [_p("box", [1.6, 0.08, 0.5], [0, 0.45, 0], WOOD, 0.65), _p("box", [0.1, 0.45, 0.44], [0.7, 0.22, 0], WOOD, 0.65), _p("box", [0.1, 0.45, 0.44], [-0.7, 0.22, 0], WOOD, 0.65)], seats=2),
    _prop("rattan_chair", "Rattan Chair", "seating", [0.5, 0.55, 0.9], _chair_parts("#d8b384", "#a97c50"), seats=1),
    _prop("folding_chair", "Folding Chair", "seating", [0.45, 0.5, 0.85], _chair_parts(OFF_WHITE, "#c2c7cf"), seats=1),
    _prop("high_chair", "Child High Chair", "seating", [0.42, 0.42, 1.0], [_p("box", [0.42, 0.05, 0.42], [0, 0.6, 0], OFF_WHITE, 0.8), _p("box", [0.42, 0.3, 0.05], [0, 0.78, -0.19], OFF_WHITE, 0.8), _p("box", [0.05, 0.6, 0.05], [0.18, 0.3, 0.18], OFF_WHITE, 0.8), _p("box", [0.05, 0.6, 0.05], [-0.18, 0.3, 0.18], OFF_WHITE, 0.8)], tags=["accessibility", "kids"], seats=1),
    _prop("ottoman", "Ottoman", "seating", [0.5, 0.5, 0.4], [_p("cylinder", [0.25, 0.25, 0.4], [0, 0.2, 0], FABRIC, 0.9), _p("cylinder", [0.26, 0.26, 0.05], [0, 0.4, 0], CUSHION, 0.9)], seats=1),
    _prop("booth_sofa", "Booth Sofa", "seating", [1.6, 0.85, 1.2], _sofa_parts("#7c3f34", 2) + [_p("box", [1.6, 1.2, 0.16], [0, 0.6, 0.5], WOOD, 0.7)], tags=["booth"], seats=4),

    # ---- tables (10) ------------------------------------------------------------
    _prop("round_table_2", "Round Table (2)", "tables", [1.2, 1.2, 0.75], _table_parts(OFF_WHITE, WOOD, 0.5), seats=2),
    _prop("round_table_4", "Round Table (4)", "tables", [1.2, 1.2, 0.75], _table_parts(OFF_WHITE, WOOD, 0.6), seats=4),
    _prop("square_table_4", "Square Table (4)", "tables", [1.2, 1.2, 0.75], [_p("box", [1.1, 0.06, 1.1], [0, 0.74, 0], OFF_WHITE, 0.45)] + [_p("box", [0.06, 0.7, 0.06], [x, 0.37, z], WOOD, 0.6) for x, z in [(0.48, 0.48), (-0.48, 0.48), (0.48, -0.48), (-0.48, -0.48)]], seats=4),
    _prop("rect_table_6", "Long Table (6)", "tables", [1.9, 1.0, 0.75], [_p("box", [1.9, 0.06, 1.0], [0, 0.74, 0], OFF_WHITE, 0.45)] + [_p("box", [0.07, 0.7, 0.07], [x, 0.37, 0.42], WOOD, 0.6) for x in (-0.85, 0, 0.85)] + [_p("box", [0.07, 0.7, 0.07], [x, 0.37, -0.42], WOOD, 0.6) for x in (-0.85, 0, 0.85)], seats=6),
    _prop("rect_table_8", "Banquet Table (8)", "tables", [2.6, 1.1, 0.75], [_p("box", [2.6, 0.06, 1.1], [0, 0.74, 0], OFF_WHITE, 0.45)] + [_p("box", [0.08, 0.7, 0.08], [x, 0.37, 0.47], WOOD, 0.6) for x in (-1.1, -0.37, 0.37, 1.1)] + [_p("box", [0.08, 0.7, 0.08], [x, 0.37, -0.47], WOOD, 0.6) for x in (-1.1, -0.37, 0.37, 1.1)], seats=8),
    _prop("coffee_table", "Coffee Table", "tables", [0.9, 0.6, 0.42], [_p("box", [0.9, 0.06, 0.6], [0, 0.42, 0], MARBLE, 0.4), _p("box", [0.06, 0.4, 0.06], [0.4, 0.21, 0.24], BLACK_METAL, 0.4, 0.5), _p("box", [0.06, 0.4, 0.06], [-0.4, 0.21, 0.24], BLACK_METAL, 0.4, 0.5), _p("box", [0.06, 0.4, 0.06], [0.4, 0.21, -0.24], BLACK_METAL, 0.4, 0.5), _p("box", [0.06, 0.4, 0.06], [-0.4, 0.21, -0.24], BLACK_METAL, 0.4, 0.5)]),
    _prop("bar_table", "High Bar Table", "tables", [0.7, 0.7, 1.05], [_p("cylinder", [0.35, 0.35, 0.06], [0, 1.05, 0], WOOD, 0.55), _p("cylinder", [0.05, 0.06, 1.0], [0, 0.52, 0], BLACK_METAL, 0.4, 0.6), _p("cylinder", [0.3, 0.35, 0.05], [0, 0.02, 0], BLACK_METAL, 0.4, 0.6)], tags=["bar"], seats=2),
    _prop("picnic_table", "Picnic Table", "tables", [1.8, 1.5, 0.75], [_p("box", [1.8, 0.08, 0.9], [0, 0.75, 0], WOOD_LIGHT, 0.7)] + [_p("box", [1.8, 0.08, 0.3], [0, 0.45, 0.75], WOOD, 0.7), _p("box", [1.8, 0.08, 0.3], [0, 0.45, -0.75], WOOD, 0.7)] + [_p("box", [0.1, 0.75, 0.1], [x, 0.37, 0.4], WOOD, 0.7) for x in (-0.8, 0.8)], tags=["outdoor"], seats=6),
    _prop("side_table", "Side Table", "tables", [0.45, 0.45, 0.55], [_p("cylinder", [0.22, 0.22, 0.05], [0, 0.55, 0], WOOD_LIGHT, 0.5), _p("cylinder", [0.03, 0.03, 0.52], [0, 0.27, 0], BLACK_METAL, 0.4, 0.6)]),
    _prop("communal_table", "Communal Table", "tables", [3.2, 1.2, 0.78], [_p("box", [3.2, 0.08, 1.2], [0, 0.78, 0], WOOD_LIGHT, 0.6)] + [_p("box", [0.12, 0.74, 1.1], [x, 0.37, 0], ESPRESSO, 0.6) for x in (-1.4, 1.4)], seats=10),

    # ---- structure (14) ---------------------------------------------------------
    _prop("entry_gate", "Entry Gate", "structure", [2.4, 0.4, 2.6], [_p("box", [0.25, 2.6, 0.25], [-1.1, 1.3, 0], ESPRESSO, 0.6), _p("box", [0.25, 2.6, 0.25], [1.1, 1.3, 0], ESPRESSO, 0.6), _p("box", [2.45, 0.25, 0.3], [0, 2.5, 0], ESPRESSO, 0.6), _p("box", [1.9, 0.5, 0.12], [0, 2.75, 0], BRASS, 0.4, 0.6), _p("box", [0.06, 2.0, 0.9], [-0.55, 1.0, 0.5], GLASS, 0.1, 0.0, opacity=0.35), _p("box", [0.06, 2.0, 0.9], [0.55, 1.0, 0.5], GLASS, 0.1, 0.0, opacity=0.35)], tags=["entrance"]),
    _prop("arch", "Decorative Arch", "structure", [2.0, 0.4, 3.0], [_p("box", [0.28, 2.6, 0.3], [-0.9, 1.3, 0], STONE, 0.85), _p("box", [0.28, 2.6, 0.3], [0.9, 1.3, 0], STONE, 0.85), _p("torus", [0.95, 0.14], [0, 2.6, 0], STONE, 0.85, rot=[0, 1.5708, 0])]),
    _prop("glass_wall", "Glass Curtain Wall", "structure", [4.0, 0.15, 3.0], [_p("box", [4.0, 3.0, 0.06], [0, 1.5, 0], GLASS, 0.08, 0.0, opacity=0.28), _p("box", [4.0, 0.08, 0.1], [0, 3.0, 0], BLACK_METAL, 0.4, 0.6), _p("box", [0.06, 3.0, 0.1], [-2.0, 1.5, 0], BLACK_METAL, 0.4, 0.6), _p("box", [0.06, 3.0, 0.1], [2.0, 1.5, 0], BLACK_METAL, 0.4, 0.6)]),
    _prop("partition_wall", "Wood Partition", "structure", [2.4, 0.2, 2.2], [_p("box", [2.4, 2.2, 0.16], [0, 1.1, 0], WOOD, 0.7), _p("box", [2.5, 0.12, 0.2], [0, 2.2, 0], ESPRESSO, 0.6)]),
    _prop("pergola", "Pergola", "structure", [3.2, 3.2, 2.8], [_p("box", [0.18, 2.8, 0.18], [-1.5, 1.4, -1.5], ESPRESSO, 0.6), _p("box", [0.18, 2.8, 0.18], [1.5, 1.4, -1.5], ESPRESSO, 0.6), _p("box", [0.18, 2.8, 0.18], [-1.5, 1.4, 1.5], ESPRESSO, 0.6), _p("box", [0.18, 2.8, 0.18], [1.5, 1.4, 1.5], ESPRESSO, 0.6)] + [_p("box", [3.2, 0.08, 0.1], [0, 2.8, z], WOOD, 0.6) for z in (-1.2, -0.6, 0, 0.6, 1.2)], tags=["outdoor"]),
    _prop("canopy", "Shade Canopy", "structure", [2.6, 2.6, 2.6], [_p("box", [2.6, 0.08, 2.6], [0, 2.5, 0], "#efe7d8", 0.85), _p("cylinder", [0.06, 0.06, 2.5], [-1.2, 1.25, -1.2], BLACK_METAL, 0.4, 0.5), _p("cylinder", [0.06, 0.06, 2.5], [1.2, 1.25, -1.2], BLACK_METAL, 0.4, 0.5), _p("cylinder", [0.06, 0.06, 2.5], [1.2, 1.25, 1.2], BLACK_METAL, 0.4, 0.5), _p("cylinder", [0.06, 0.06, 2.5], [-1.2, 1.25, 1.2], BLACK_METAL, 0.4, 0.5)], tags=["outdoor"]),
    _prop("umbrella", "Patio Umbrella", "structure", [3.0, 3.0, 2.7], _umbrella_parts(), tags=["outdoor"]),
    _prop("curtain", "Drapery Curtain", "structure", [1.6, 0.2, 2.8], [_p("cylinder", [0.03, 0.03, 1.7], [0, 2.8, 0], BLACK_METAL, 0.4, 0.6, rot=[0, 0, 1.5708]), _p("box", [0.5, 2.7, 0.06], [-0.5, 1.35, 0], "#7c2d3a", 0.9), _p("box", [0.5, 2.7, 0.06], [0, 1.35, 0], "#8c3a48", 0.9), _p("box", [0.5, 2.7, 0.06], [0.5, 1.35, 0], "#7c2d3a", 0.9)]),
    _prop("railing", "Glass Railing", "structure", [2.4, 0.1, 1.1], [_p("box", [2.4, 1.05, 0.04], [0, 0.55, 0], GLASS, 0.1, 0.0, opacity=0.3), _p("box", [2.4, 0.06, 0.1], [0, 1.08, 0], BLACK_METAL, 0.4, 0.6), _p("box", [0.06, 1.05, 0.1], [-1.15, 0.55, 0], BLACK_METAL, 0.4, 0.6), _p("box", [0.06, 1.05, 0.1], [0, 0.55, 0], BLACK_METAL, 0.4, 0.6), _p("box", [0.06, 1.05, 0.1], [1.15, 0.55, 0], BLACK_METAL, 0.4, 0.6)]),
    _prop("staircase", "Staircase", "structure", [1.4, 3.0, 2.4], [_p("box", [1.4, 0.14, 0.5], [0, 0.14 + i * 0.22, -1.2 + i * 0.45], STONE, 0.8) for i in range(6)] + [_p("box", [0.06, 1.0, 3.0], [0.7, 1.4, 0], BLACK_METAL, 0.4, 0.6, rot=[0.45, 0, 0])]),
    _prop("planter_box", "Rectangular Planter", "structure", [1.4, 0.5, 0.6], [_p("box", [1.4, 0.5, 0.5], [0, 0.25, 0], "#2b2b2b", 0.8), _p("box", [1.34, 0.06, 0.44], [0, 0.51, 0], "#3a2a1a", 0.9)] + [_p("sphere", [0.22, 0.22, 0.22], [-0.45 + i * 0.3, 0.72, 0], LEAF if i % 2 else LEAF_DARK, 0.85) for i in range(5)]),
    _prop("column_pillar", "Column Pillar", "structure", [0.6, 0.6, 3.0], [_p("cylinder", [0.3, 0.32, 3.0], [0, 1.5, 0], MARBLE, 0.7), _p("box", [0.7, 0.12, 0.7], [0, 3.0, 0], MARBLE, 0.7), _p("box", [0.75, 0.12, 0.75], [0, 0.06, 0], MARBLE, 0.7)]),
    _prop("mezzanine", "Mezzanine Floor", "structure", [5.0, 3.0, 3.2], [_p("box", [5.0, 0.2, 3.0], [0, 3.0, 0], WOOD, 0.7), _p("box", [5.0, 1.0, 0.06], [0, 3.6, -1.5], GLASS, 0.1, 0.0, opacity=0.3)] + [_p("cylinder", [0.1, 0.1, 3.0], [x, 1.5, 1.4], BLACK_METAL, 0.4, 0.6) for x in (-2.2, 0, 2.2)]),
    _prop("awning", "Storefront Awning", "structure", [3.0, 1.2, 1.0], [_p("box", [3.0, 0.06, 1.2], [0, 2.6, 0.6], "#8c3a48", 0.85, rot=[0.3, 0, 0]), _p("box", [3.0, 0.3, 0.06], [0, 2.45, 0.05], ESPRESSO, 0.6)], tags=["outdoor"]),

    # ---- bar (12) ---------------------------------------------------------------
    _prop("bar_counter", "Bar Counter", "bar", [4.0, 0.9, 1.15], [_p("box", [4.0, 0.12, 0.9], [0, 1.1, 0], WOOD_LIGHT, 0.35), _p("box", [3.9, 1.05, 0.8], [0, 0.55, -0.03], ESPRESSO, 0.6), _p("box", [4.0, 0.06, 0.1], [0, 1.16, 0.44], BRASS, 0.3, 0.7), _p("box", [0.08, 0.9, 0.06], [-1.2, 0.55, 0.4], BRASS, 0.3, 0.7, rot=[0, 0, 0])], tags=["bar"]),
    _prop("back_bar_shelf", "Back Bar Shelving", "bar", [3.6, 0.4, 2.2], [_p("box", [3.6, 2.2, 0.3], [0, 1.4, 0], ESPRESSO, 0.6)] + [_p("box", [3.4, 0.06, 0.34], [0, y, 0.02], WOOD_LIGHT, 0.6) for y in (0.5, 1.0, 1.5, 2.0)] + [_p("box", [0.08, 1.6, 0.06], [x, 1.2, 0.18], NEON_CYAN, 0.3, 0.0, emissive=NEON_CYAN) for x in (-1.6, 1.6)], tags=["bar"]),
    _prop("bottle_shelf", "Bottle Display", "bar", [1.2, 0.3, 1.6], [_p("box", [1.2, 1.6, 0.25], [0, 1.0, 0], ESPRESSO, 0.6)] + [_p("cylinder", [0.045, 0.045, 0.28], [-0.4 + i * 0.16, 1.4, 0.14], "#3f6b3a" if i % 2 else "#6b3a3a", 0.2, 0.0) for i in range(6)] + [_p("cylinder", [0.045, 0.045, 0.32], [-0.4 + i * 0.16, 0.78, 0.14], "#3a3f6b" if i % 2 else "#6b5a3a", 0.2, 0.0) for i in range(6)], tags=["bar"]),
    _prop("beer_tap", "Beer Tap Tower", "bar", [0.4, 0.4, 1.0], [_p("cylinder", [0.16, 0.2, 0.1], [0, 1.0, 0], BRASS, 0.3, 0.8)] + [_p("cylinder", [0.02, 0.02, 0.35], [-0.08 + i * 0.08, 1.2, 0.05], "#cfd4da", 0.2, 0.9) for i in range(3)] + [_p("box", [0.04, 0.06, 0.12], [-0.08 + i * 0.08, 1.02, 0.16], ESPRESSO, 0.4) for i in range(3)] + [_p("box", [0.7, 0.5, 0.4], [0, 0.25, 0], BLACK_METAL, 0.5), _p("cylinder", [0.18, 0.18, 0.75], [0, 0.7, 0], "#cfd4da", 0.15, 0.95)], tags=["bar"]),
    _prop("cocktail_station", "Cocktail Station", "bar", [1.0, 0.6, 1.1], [_p("box", [1.0, 0.09, 0.6], [0, 1.05, 0], MARBLE, 0.35), _p("box", [0.9, 1.05, 0.5], [0, 0.55, 0], ESPRESSO, 0.6), _p("cylinder", [0.05, 0.05, 0.3], [0.2, 1.28, 0], "#bcd7e6", 0.15, 0.0), _p("cylinder", [0.05, 0.05, 0.3], [-0.05, 1.28, 0.05], "#e6b8c7", 0.15, 0.0)], tags=["bar"]),
    _prop("underbar_fridge", "Under-Bar Fridge", "bar", [0.7, 0.6, 0.9], [_p("box", [0.7, 0.9, 0.6], [0, 0.45, 0], "#2a2f36", 0.4, 0.5), _p("box", [0.66, 0.06, 0.56], [0, 0.9, 0], "#cfd4da", 0.2, 0.8), _p("cylinder", [0.02, 0.02, 0.3], [0.24, 0.6, 0.31], BRASS, 0.3, 0.8, rot=[1.5708, 0, 0])], tags=["bar"]),
    _prop("dj_booth", "DJ Booth", "bar", [2.6, 1.2, 2.0], [_p("box", [2.6, 1.0, 1.2], [0, 0.5, 0], BLACK_METAL, 0.5), _p("box", [2.6, 0.08, 1.2], [0, 1.04, 0], "#3a3f4a", 0.4, 0.6), _p("box", [1.6, 0.06, 0.5], [0, 1.12, -0.1], "#111827", 0.3, 0.3, emissive="#2244ff")] + [_p("box", [0.3, 0.3, 0.3], [1.0, 0.7, 0.5], "#111827", 0.4) for _ in range(1)], tags=["bar"]),
    _prop("dance_floor", "Dance Floor", "bar", [5.0, 5.0, 0.1], [_p("box", [5.0, 0.1, 5.0], [0, 0.05, 0], "#1b1f2a", 0.3, 0.4)] + [_p("box", [0.9, 0.12, 0.9], [-2.0 + (i % 5) * 1.0, 0.06, -2.0 + (i // 5) * 1.0], [NEON_PINK, NEON_CYAN, "#a855f7", "#f59e0b", "#22c55e"][i % 5], 0.2, 0.0, emissive=[NEON_PINK, NEON_CYAN, "#a855f7", "#f59e0b", "#22c55e"][i % 5]) for i in range(25)], tags=["bar", "club"]),
    _prop("vip_booth", "VIP Booth", "bar", [2.8, 2.6, 1.4], [_p("box", [2.8, 0.12, 2.4], [0, 0.12, 0], CARPET, 0.95), _p("box", [2.8, 0.5, 0.5], [0, 0.5, -1.0], "#3a2f4a", 0.85), _p("box", [0.4, 0.6, 2.2], [-1.3, 0.6, 0], "#3a2f4a", 0.85), _p("box", [0.4, 0.6, 2.2], [1.3, 0.6, 0], "#3a2f4a", 0.85), _p("cylinder", [0.4, 0.4, 0.35], [0, 0.3, 0.5], MARBLE, 0.4)], tags=["bar", "vip"], seats=6),
    _prop("bar_backdrop", "Bar Backdrop Panel", "bar", [3.0, 0.2, 2.6], [_p("box", [3.0, 2.6, 0.12], [0, 1.3, 0], "#141821", 0.6), _p("torus", [0.5, 0.06], [0, 1.5, 0.1], NEON_PINK, 0.2, 0.0, emissive=NEON_PINK), _p("box", [1.2, 0.06, 0.06], [0, 1.5, 0.1], NEON_CYAN, 0.2, 0.0, emissive=NEON_CYAN)], tags=["bar"]),
    _prop("glass_rack", "Hanging Glass Rack", "bar", [1.2, 0.4, 0.5], [_p("box", [1.2, 0.05, 0.4], [0, 1.6, 0], BLACK_METAL, 0.4, 0.6)] + [_p("cylinder", [0.04, 0.03, 0.16], [-0.4 + i * 0.14, 1.48, 0], "#cfd4da", 0.1, 0.0) for i in range(7)] + [_p("cylinder", [0.02, 0.02, 0.6], [0, 1.9, 0], BLACK_METAL, 0.4, 0.6)], tags=["bar"]),

    # ---- lighting (10) ----------------------------------------------------------
    _prop("string_lights", "Festoon String Lights", "lighting", [4.2, 0.2, 2.7], _string_lights(4.0), tags=["outdoor", "ambient"]),
    _prop("neon_sign", "Neon Sign", "lighting", [1.4, 0.15, 1.0], [_p("box", [1.4, 0.9, 0.06], [0, 1.8, 0], "#101319", 0.6), _p("torus", [0.32, 0.04], [0, 1.85, 0.06], NEON_PINK, 0.2, 0.0, emissive=NEON_PINK), _p("box", [0.7, 0.05, 0.05], [-0.1, 1.6, 0.06], NEON_CYAN, 0.2, 0.0, emissive=NEON_CYAN)]),
    _prop("pendant_lamp", "Pendant Lamp", "lighting", [0.4, 0.4, 2.2], [_p("cylinder", [0.02, 0.02, 1.5], [0, 2.0, 0], BLACK_METAL, 0.4, 0.6), _p("cone", [0.22, 0.22, 0.28], [0, 1.2, 0], "#1f2937", 0.5, 0.3), _p("sphere", [0.12, 0.12, 0.12], [0, 1.1, 0], BULB, 0.2, 0.0, emissive=BULB)]),
    _prop("floor_lamp", "Floor Lamp", "lighting", [0.5, 0.5, 1.7], [_p("cylinder", [0.18, 0.2, 0.05], [0, 0.02, 0], BLACK_METAL, 0.4, 0.6), _p("cylinder", [0.03, 0.03, 1.6], [0, 0.8, 0], BLACK_METAL, 0.4, 0.6), _p("cylinder", [0.22, 0.26, 0.3], [0, 1.6, 0], "#efe7d8", 0.8, opacity=0.9), _p("sphere", [0.1, 0.1, 0.1], [0, 1.58, 0], BULB, 0.2, 0.0, emissive=BULB)]),
    _prop("table_lantern", "Table Lantern", "lighting", [0.2, 0.2, 0.32], [_p("box", [0.16, 0.24, 0.16], [0, 0.12, 0], BRASS, 0.3, 0.7), _p("box", [0.12, 0.18, 0.12], [0, 0.12, 0], BULB, 0.2, 0.0, emissive=BULB, opacity=0.6)]),
    _prop("chandelier", "Chandelier", "lighting", [1.0, 1.0, 2.4], [_p("cylinder", [0.02, 0.02, 1.8], [0, 2.1, 0], BRASS, 0.3, 0.7), _p("torus", [0.5, 0.05], [0, 1.2, 0], BRASS, 0.3, 0.7, rot=[1.5708, 0, 0])] + [_p("sphere", [0.07, 0.07, 0.07], [0.5 * __import__("math").cos(i / 6 * 6.28), 1.1, 0.5 * __import__("math").sin(i / 6 * 6.28)], BULB, 0.2, 0.0, emissive=BULB) for i in range(6)]),
    _prop("wall_sconce", "Wall Sconce", "lighting", [0.2, 0.15, 0.3], [_p("box", [0.16, 0.05, 0.1], [0, 2.0, 0], BLACK_METAL, 0.4, 0.6), _p("box", [0.1, 0.22, 0.1], [0, 1.9, 0.06], "#efe7d8", 0.7, opacity=0.85), _p("sphere", [0.05, 0.05, 0.05], [0, 1.9, 0.06], BULB, 0.2, 0.0, emissive=BULB)]),
    _prop("spot_light", "Spot Light", "lighting", [0.25, 0.25, 3.0], [_p("cylinder", [0.02, 0.02, 3.0], [0, 1.5, 0], BLACK_METAL, 0.4, 0.6), _p("cone", [0.12, 0.05, 0.16], [0, 0.05, 0], BLACK_METAL, 0.4, 0.6)]),
    _prop("candle", "Table Candle", "lighting", [0.12, 0.12, 0.28], [_p("cylinder", [0.05, 0.06, 0.06], [0, 0.03, 0], BRASS, 0.3, 0.7), _p("cylinder", [0.03, 0.03, 0.16], [0, 0.13, 0], "#efe7d8", 0.6), _p("cone", [0.02, 0.02, 0.05], [0, 0.23, 0], "#ffb347", 0.2, 0.0, emissive="#ffb347")], tags=["celebration"]),

    # ---- nature (12) ------------------------------------------------------------
    _prop("potted_plant", "Potted Plant", "nature", [0.5, 0.5, 1.2], _plant_parts(), tags=["outdoor", "indoor"]),
    _prop("monstera", "Monstera Plant", "nature", [0.7, 0.7, 1.4], _plant_parts("#b98a56", LEAF_LIGHT, 1.3) + [_p("plane", [0.5, 0.5, 1], [0.3, 1.1, 0.2], LEAF, 0.8, rot=[0.4, 0.6, 0])], tags=["indoor"]),
    _prop("ficus_tree", "Ficus Tree", "nature", [1.0, 1.0, 2.4], [_p("cylinder", [0.16, 0.2, 0.5], [0, 0.25, 0], "#6b4a2b", 0.9), _p("cylinder", [0.1, 0.12, 1.6], [0, 1.3, 0], BARK, 0.9)] + [_p("sphere", [0.55, 0.55, 0.55], [x, 2.3 + y, z], LEAF_DARK if i % 2 else LEAF, 0.85) for i, (x, y, z) in enumerate([(0, 0, 0), (0.4, -0.2, 0.2), (-0.4, -0.1, -0.2), (0.1, 0.35, -0.2)])], tags=["indoor", "outdoor"]),
    _prop("palm_tree", "Palm Tree", "nature", [1.4, 1.4, 3.4], [_p("cylinder", [0.14, 0.22, 3.0], [0, 1.5, 0], "#8a6a45", 0.9)] + [_p("cone", [0.5, 0.5, 1.8], [0.6, 3.2, 0], LEAF, 0.8, rot=[0, 0, -1.0]), _p("cone", [0.5, 0.5, 1.8], [-0.6, 3.2, 0], LEAF_DARK, 0.8, rot=[0, 0, 1.0]), _p("cone", [0.5, 0.5, 1.8], [0, 3.2, 0.6], LEAF, 0.8, rot=[1.0, 0, 0]), _p("cone", [0.5, 0.5, 1.8], [0, 3.2, -0.6], LEAF_DARK, 0.8, rot=[-1.0, 0, 0])], tags=["outdoor", "tropical"]),
    _prop("hedge", "Hedge Row", "nature", [2.0, 0.5, 0.9], [_p("box", [2.0, 0.8, 0.5], [0, 0.4, 0], LEAF_DARK, 0.95)] + [_p("sphere", [0.22, 0.22, 0.22], [-0.7 + i * 0.35, 0.85, 0.05], LEAF, 0.9) for i in range(6)], tags=["outdoor"]),
    _prop("grass_patch", "Grass Patch", "nature", [2.0, 2.0, 0.06], [_p("box", [2.0, 0.06, 2.0], [0, 0.03, 0], "#4b8b3b", 1.0)] + [_p("cone", [0.05, 0.02, 0.16], [-0.8 + (i % 7) * 0.27, 0.1, -0.8 + (i // 7) * 0.27], "#5aa84f", 1.0) for i in range(49)], tags=["outdoor"]),
    _prop("flower_bed", "Flower Bed", "nature", [1.6, 0.8, 0.5], [_p("box", [1.6, 0.4, 0.7], [0, 0.2, 0], "#4b3a2a", 0.95)] + [_p("sphere", [0.1, 0.1, 0.1], [-0.6 + (i % 5) * 0.3, 0.45, -0.2 + (i // 5) * 0.4], ["#e56b8a", "#f4b942", "#c084fc", "#f87171"][i % 4], 0.7) for i in range(10)]),
    _prop("hanging_plant", "Hanging Planter", "nature", [0.4, 0.4, 2.4], [_p("cylinder", [0.02, 0.02, 0.8], [0, 2.1, 0], "#6b4a2b", 0.8), _p("cylinder", [0.22, 0.16, 0.22], [0, 1.6, 0], "#b98a56", 0.8)] + [_p("sphere", [0.16, 0.16, 0.16], [-0.1 + i * 0.1, 1.4 - (i % 2) * 0.1, 0], LEAF_LIGHT, 0.85) for i in range(4)]),
    _prop("bamboo", "Bamboo Cluster", "nature", [0.5, 0.5, 2.6], [_p("cylinder", [0.05, 0.06, 2.6], [-0.1 + i * 0.12, 1.3, (i % 2) * 0.1], "#8fae5a", 0.7) for i in range(4)] + [_p("sphere", [0.2, 0.2, 0.2], [-0.06 + i * 0.12, 2.3, 0], LEAF, 0.85) for i in range(3)], tags=["indoor"]),
    _prop("cactus", "Cactus Plant", "nature", [0.4, 0.4, 0.9], [_p("cylinder", [0.1, 0.12, 0.6], [0, 0.4, 0], "#4b8b5a", 0.8), _p("cylinder", [0.06, 0.06, 0.3], [0.14, 0.55, 0], "#4b8b5a", 0.8, rot=[0, 0, 0.8]), _p("cylinder", [0.14, 0.16, 0.14], [0, 0.07, 0], "#b98a56", 0.8)]),
    _prop("fountain", "Water Fountain", "nature", [1.6, 1.6, 1.0], [_p("cylinder", [0.8, 0.9, 0.3], [0, 0.15, 0], MARBLE, 0.7), _p("cylinder", [0.75, 0.75, 0.06], [0, 0.32, 0], "#4aa3c7", 0.1, 0.0, opacity=0.7), _p("cylinder", [0.14, 0.18, 0.6], [0, 0.6, 0], MARBLE, 0.7), _p("sphere", [0.18, 0.18, 0.18], [0, 0.95, 0], "#7fc6e0", 0.1, 0.0, opacity=0.7)]),
    _prop("bonsai", "Bonsai Tree", "nature", [0.5, 0.5, 0.7], [_p("box", [0.4, 0.14, 0.3], [0, 0.07, 0], "#5a3a24", 0.9), _p("cylinder", [0.05, 0.07, 0.3], [0.02, 0.28, 0], BARK, 0.9, rot=[0, 0, 0.2]), _p("sphere", [0.22, 0.16, 0.22], [0, 0.5, 0], LEAF_DARK, 0.85), _p("sphere", [0.16, 0.12, 0.16], [0.18, 0.42, 0.05], LEAF, 0.85)], tags=["indoor"]),

    # ---- decor (14) -------------------------------------------------------------
    _prop("rug", "Area Rug", "decor", [2.6, 1.8, 0.03], [_p("box", [2.6, 0.02, 1.8], [0, 0.01, 0], CARPET, 1.0), _p("box", [2.3, 0.005, 1.5], [0, 0.025, 0], "#a56b52", 1.0)]),
    _prop("wall_art", "Framed Wall Art", "decor", [0.9, 0.06, 0.7], [_p("box", [0.9, 0.7, 0.05], [0, 1.7, 0], ESPRESSO, 0.6), _p("box", [0.78, 0.58, 0.02], [0, 1.7, 0.04], "#7d9aa8", 0.7)]),
    _prop("mirror", "Arched Mirror", "decor", [0.6, 0.08, 1.6], [_p("box", [0.6, 1.0, 0.05], [0, 1.2, 0], BRASS, 0.3, 0.8), _p("cylinder", [0.3, 0.3, 0.05], [0, 1.7, 0], BRASS, 0.3, 0.8, rot=[1.5708, 0, 0]), _p("box", [0.5, 0.9, 0.02], [0, 1.2, 0.03], "#cfd8de", 0.05, 0.9)]),
    _prop("bookshelf", "Bookshelf", "decor", [1.2, 0.35, 1.8], [_p("box", [1.2, 1.8, 0.3], [0, 0.9, 0], WOOD, 0.7)] + [_p("box", [1.1, 0.05, 0.32], [0, y, 0.02], WOOD_LIGHT, 0.7) for y in (0.4, 0.8, 1.2, 1.6)] + [_p("box", [0.1, 0.26, 0.2], [-0.4 + i * 0.13, 0.55 + (i % 3) * 0.4, 0.05], ["#a33", "#36a", "#3a6", "#a63"][i % 4], 0.8) for i in range(8)]),
    _prop("vase", "Floor Vase", "decor", [0.35, 0.35, 1.2], [_p("cylinder", [0.14, 0.18, 0.7], [0, 0.35, 0], "#d8c7c4", 0.5), _p("cylinder", [0.1, 0.14, 0.2], [0, 0.78, 0], "#d8c7c4", 0.5)] + [_p("cone", [0.1, 0.02, 0.4], [i * 0.05 - 0.1, 1.05, 0], "#5aa84f", 0.8) for i in range(4)]),
    _prop("centerpiece_flowers", "Flower Centerpiece", "decor", [0.3, 0.3, 0.3], [_p("cylinder", [0.06, 0.08, 0.14], [0, 0.07, 0], GLASS, 0.1, 0.0, opacity=0.6), _p("sphere", [0.1, 0.1, 0.1], [0, 0.24, 0], "#e56b8a", 0.7), _p("sphere", [0.08, 0.08, 0.08], [0.08, 0.2, 0.05], "#f4b942", 0.7), _p("sphere", [0.08, 0.08, 0.08], [-0.07, 0.21, -0.04], "#c084fc", 0.7)], tags=["celebration"]),
    _prop("sculpture", "Abstract Sculpture", "decor", [0.5, 0.5, 1.4], [_p("cylinder", [0.25, 0.3, 0.1], [0, 0.05, 0], STONE, 0.8), _p("torus", [0.22, 0.06], [0, 0.7, 0], BRASS, 0.3, 0.8), _p("sphere", [0.12, 0.12, 0.12], [0, 1.1, 0], MARBLE, 0.6)]),
    _prop("divider_screen", "Room Divider", "decor", [1.8, 0.2, 1.9], [_p("box", [0.06, 1.8, 1.6], [-0.6, 0.9, 0], WOOD, 0.7, rot=[0, 0.35, 0]), _p("box", [0.06, 1.8, 1.6], [0, 0.9, 0], WOOD, 0.7), _p("box", [0.06, 1.8, 1.6], [0.6, 0.9, 0], WOOD, 0.7, rot=[0, -0.35, 0])]),
    _prop("chalkboard_menu", "Chalkboard Menu", "decor", [0.7, 0.1, 1.5], [_p("box", [0.7, 1.4, 0.06], [0, 1.0, 0], ESPRESSO, 0.7), _p("box", [0.6, 1.2, 0.02], [0, 1.0, 0.04], "#1f2a24", 0.9), _p("cylinder", [0.02, 0.02, 0.7], [0, 0.35, 0.0], WOOD, 0.7)]),
    _prop("plant_stand", "Plant Stand", "decor", [0.4, 0.4, 0.8], [_p("cylinder", [0.16, 0.16, 0.04], [0, 0.8, 0], WOOD, 0.6), _p("cylinder", [0.04, 0.04, 0.8], [0, 0.4, 0], BLACK_METAL, 0.4, 0.6), _p("cylinder", [0.2, 0.22, 0.04], [0, 0.02, 0], BLACK_METAL, 0.4, 0.6)]),
    _prop("coat_rack", "Coat Rack", "decor", [0.4, 0.4, 1.8], [_p("cylinder", [0.03, 0.03, 1.8], [0, 0.9, 0], WOOD, 0.6), _p("cylinder", [0.22, 0.24, 0.05], [0, 0.02, 0], WOOD, 0.6)] + [_p("cylinder", [0.02, 0.02, 0.18], [0.14, 1.7, 0], WOOD, 0.6, rot=[0, 0, 0.7]) for _ in range(1)]),
    _prop("umbrella_stand", "Umbrella Stand", "decor", [0.35, 0.35, 0.6], [_p("cylinder", [0.16, 0.18, 0.5], [0, 0.25, 0], BLACK_METAL, 0.5, 0.5), _p("cylinder", [0.02, 0.02, 0.7], [0.05, 0.6, 0.02], "#555", 0.4, 0.5, rot=[0.1, 0, 0.05])]),
    _prop("welcome_board", "Welcome Board", "decor", [1.2, 0.15, 1.6], [_p("box", [1.2, 0.9, 0.06], [0, 1.3, 0], "#141821", 0.6), _p("box", [0.06, 0.9, 0.06], [0, 0.45, 0], BLACK_METAL, 0.4, 0.6), _p("box", [0.8, 0.06, 0.06], [0, 1.4, 0.05], BULB, 0.2, 0.0, emissive=BULB)]),
    _prop("signboard", "Hanging Signboard", "decor", [1.0, 0.1, 0.8], [_p("box", [1.0, 0.5, 0.06], [0, 2.2, 0], ESPRESSO, 0.6), _p("box", [0.9, 0.4, 0.02], [0, 2.2, 0.04], "#c9a227", 0.4, 0.6), _p("cylinder", [0.01, 0.01, 0.3], [-0.3, 2.55, 0], BLACK_METAL, 0.4, 0.6), _p("cylinder", [0.01, 0.01, 0.3], [0.3, 2.55, 0], BLACK_METAL, 0.4, 0.6)]),

    # ---- wayfinding (6) ---------------------------------------------------------
    _prop("a_frame_sign", "A-Frame Sign", "wayfinding", [0.7, 0.6, 1.1], [_p("box", [0.7, 0.9, 0.05], [0, 0.55, 0.15], "#1f2a24", 0.8, rot=[0.2, 0, 0]), _p("box", [0.7, 0.9, 0.05], [0, 0.55, -0.15], "#1f2a24", 0.8, rot=[-0.2, 0, 0])]),
    _prop("directional_sign", "Directional Sign", "wayfinding", [0.6, 0.05, 2.2], [_p("cylinder", [0.03, 0.03, 2.2], [0, 1.1, 0], BLACK_METAL, 0.4, 0.6), _p("box", [0.6, 0.16, 0.05], [0.3, 2.0, 0], "#141821", 0.6), _p("box", [0.5, 0.14, 0.05], [-0.25, 1.75, 0], "#141821", 0.6)]),
    _prop("table_number_stand", "Table Number Stand", "wayfinding", [0.12, 0.12, 0.3], [_p("cylinder", [0.06, 0.07, 0.02], [0, 0.01, 0], BRASS, 0.3, 0.7), _p("cylinder", [0.015, 0.015, 0.2], [0, 0.12, 0], BRASS, 0.3, 0.7), _p("box", [0.12, 0.12, 0.02], [0, 0.26, 0], OFF_WHITE, 0.7)]),
    _prop("host_podium", "Host Podium", "wayfinding", [0.9, 0.6, 1.2], [_p("box", [0.9, 1.1, 0.45], [0, 0.55, 0], ESPRESSO, 0.6), _p("box", [0.95, 0.08, 0.55], [0, 1.15, 0.02], WOOD_LIGHT, 0.4, rot=[-0.15, 0, 0]), _p("box", [0.5, 0.3, 0.03], [0, 1.1, 0.25], BULB, 0.2, 0.0, emissive=BULB)]),
    _prop("reception_desk", "Reception Desk", "wayfinding", [2.6, 0.9, 1.15], [_p("box", [2.6, 1.05, 0.8], [0, 0.52, 0], WOOD, 0.6), _p("box", [2.7, 0.1, 0.9], [0, 1.1, 0], MARBLE, 0.4), _p("box", [2.7, 0.05, 0.06], [0, 1.16, 0.44], BRASS, 0.3, 0.7), _p("box", [0.6, 0.4, 0.05], [0.7, 1.5, -0.35], "#101319", 0.5, emissive="#22d3ee")]),
    _prop("waitlist_station", "Waitlist Pager Station", "wayfinding", [0.5, 0.4, 1.1], [_p("box", [0.5, 0.08, 0.4], [0, 1.05, 0], BLACK_METAL, 0.4, 0.6), _p("cylinder", [0.03, 0.03, 1.0], [0, 0.5, 0], BLACK_METAL, 0.4, 0.6), _p("box", [0.4, 0.4, 0.04], [0, 1.35, 0], "#101319", 0.5, emissive="#22c55e")]),

    # ---- tech (6) ---------------------------------------------------------------
    _prop("pos_terminal", "POS Terminal", "tech", [0.4, 0.4, 0.5], [_p("box", [0.34, 0.28, 0.24], [0, 0.9, 0.05], "#1f2937", 0.5), _p("box", [0.28, 0.18, 0.02], [0, 0.95, 0.18], "#22d3ee", 0.3, 0.0, emissive="#22d3ee"), _p("box", [0.3, 0.08, 0.22], [0, 0.8, 0.05], "#374151", 0.5)]),
    _prop("kds_screen", "KDS Screen", "tech", [1.2, 0.1, 0.8], [_p("box", [1.2, 0.7, 0.06], [0, 1.6, 0], "#111827", 0.5), _p("box", [1.1, 0.6, 0.02], [0, 1.6, 0.04], "#0f766e", 0.3, 0.0, emissive="#0f766e"), _p("cylinder", [0.03, 0.03, 0.9], [0, 0.9, 0], BLACK_METAL, 0.4, 0.6)]),
    _prop("speaker", "Wall Speaker", "tech", [0.3, 0.25, 0.3], [_p("box", [0.3, 0.35, 0.2], [0, 2.4, 0], "#1f2937", 0.6), _p("cylinder", [0.1, 0.1, 0.05], [0, 2.4, 0.11], "#0b0e13", 0.5), _p("cylinder", [0.05, 0.05, 0.05], [0, 2.28, 0.11], "#0b0e13", 0.5)]),
    _prop("projector", "Ceiling Projector", "tech", [0.35, 0.3, 0.35], [_p("cylinder", [0.02, 0.02, 0.6], [0, 3.0, 0], BLACK_METAL, 0.4, 0.6), _p("box", [0.35, 0.18, 0.4], [0, 2.6, 0], "#cfd4da", 0.5), _p("sphere", [0.06, 0.06, 0.06], [0, 2.56, 0.22], "#a8d5e8", 0.1, 0.0, emissive="#a8d5e8")]),
    _prop("ceiling_fan", "Ceiling Fan", "tech", [1.4, 1.4, 0.5], [_p("cylinder", [0.02, 0.02, 0.4], [0, 3.1, 0], BLACK_METAL, 0.4, 0.6), _p("cylinder", [0.12, 0.12, 0.2], [0, 2.8, 0], "#3a3f4a", 0.5)] + [_p("box", [0.6, 0.03, 0.16], [0.4 * __import__("math").cos(i * 1.57), 2.78, 0.4 * __import__("math").sin(i * 1.57)], "#4b5563", 0.5, rot=[0, i * 1.57, 0]) for i in range(4)]),
    _prop("ac_unit", "Split AC Unit", "tech", [0.9, 0.25, 0.3], [_p("box", [0.9, 0.28, 0.22], [0, 2.5, 0], OFF_WHITE, 0.6), _p("box", [0.8, 0.06, 0.08], [0, 2.4, 0.1], "#374151", 0.5)]),

    # ---- tableware (10) ---------------------------------------------------------
    _prop("plate_stack", "Plate Setting", "tableware", [0.28, 0.28, 0.05], [_p("cylinder", [0.14, 0.14, 0.02], [0, 0.79, 0], OFF_WHITE, 0.4), _p("cylinder", [0.1, 0.1, 0.015], [0, 0.8, 0], OFF_WHITE, 0.4)]),
    _prop("cutlery_set", "Cutlery Set", "tableware", [0.2, 0.06, 0.03], [_p("box", [0.16, 0.012, 0.02], [0, 0.8, 0.18], "#c8ccd2", 0.3, 0.8), _p("box", [0.16, 0.012, 0.02], [0, 0.8, -0.18], "#c8ccd2", 0.3, 0.8)]),
    _prop("glass_set", "Water Glasses", "tableware", [0.2, 0.2, 0.14], [_p("cylinder", [0.035, 0.03, 0.12], [-0.06, 0.86, 0], GLASS, 0.1, 0.0, opacity=0.5), _p("cylinder", [0.035, 0.03, 0.12], [0.06, 0.86, 0], GLASS, 0.1, 0.0, opacity=0.5)]),
    _prop("wine_glass", "Wine Glasses", "tableware", [0.2, 0.2, 0.2], [_p("sphere", [0.05, 0.05, 0.05], [-0.05, 0.92, 0], "#e6b8c7", 0.1, 0.0, opacity=0.5), _p("cylinder", [0.008, 0.008, 0.08], [-0.05, 0.85, 0], GLASS, 0.1, 0.0, opacity=0.6), _p("sphere", [0.05, 0.05, 0.05], [0.07, 0.92, 0], "#e6b8c7", 0.1, 0.0, opacity=0.5), _p("cylinder", [0.008, 0.008, 0.08], [0.07, 0.85, 0], GLASS, 0.1, 0.0, opacity=0.6)], tags=["bar"]),
    _prop("coffee_cup", "Coffee Cup", "tableware", [0.12, 0.12, 0.1], [_p("cylinder", [0.04, 0.035, 0.07], [0, 0.83, 0], OFF_WHITE, 0.4), _p("torus", [0.025, 0.008], [0.045, 0.84, 0], OFF_WHITE, 0.4, rot=[1.5708, 0, 0])]),
    _prop("serving_tray", "Serving Tray", "tableware", [0.5, 0.35, 0.04], [_p("box", [0.5, 0.03, 0.35], [0, 1.0, 0], WOOD, 0.5)]),
    _prop("napkin_holder", "Napkin Holder", "tableware", [0.15, 0.12, 0.14], [_p("box", [0.14, 0.12, 0.1], [0, 0.85, 0], OFF_WHITE, 0.5), _p("box", [0.11, 0.1, 0.02], [0, 0.86, 0.06], "#f4f1ea", 0.9)]),
    _prop("condiment_set", "Condiment Set", "tableware", [0.25, 0.12, 0.14], [_p("cylinder", [0.035, 0.035, 0.12], [-0.06, 0.86, 0], OFF_WHITE, 0.4), _p("cylinder", [0.035, 0.035, 0.12], [0.06, 0.86, 0], OFF_WHITE, 0.4), _p("sphere", [0.025, 0.025, 0.025], [-0.06, 0.94, 0], "#b91c1c", 0.5), _p("sphere", [0.025, 0.025, 0.025], [0.06, 0.94, 0], "#a16207", 0.5)]),
    _prop("ice_bucket", "Ice Bucket", "tableware", [0.25, 0.25, 0.3], [_p("cylinder", [0.1, 0.08, 0.22], [0, 0.11, 0], "#cfd4da", 0.2, 0.9), _p("torus", [0.09, 0.012], [0, 0.22, 0], "#cfd4da", 0.2, 0.9, rot=[1.5708, 0, 0])], tags=["bar"]),
    _prop("bread_basket", "Bread Basket", "tableware", [0.28, 0.2, 0.12], [_p("cylinder", [0.13, 0.1, 0.1], [0, 0.85, 0], WOOD_LIGHT, 0.7), _p("sphere", [0.05, 0.04, 0.05], [0, 0.92, 0], "#c9a06a", 0.8)]),

    # ---- NPC (10) ---------------------------------------------------------------
    _prop("npc_receptionist", "Receptionist NPC", "npc", [0.5, 0.5, 1.5], _npc_parts("#7c3aed", "#e8b28a"), tags=["npc"], seats=0),
    _prop("npc_bartender", "Bartender NPC", "npc", [0.5, 0.5, 1.5], _npc_parts("#111827", "#d9a878"), tags=["npc"], seats=0),
    _prop("npc_waiter", "Waiter NPC", "npc", [0.5, 0.5, 1.5], _npc_parts("#1f2937", "#e8b28a") + [_p("cylinder", [0.18, 0.18, 0.03], [0.24, 0.95, 0.1], OFF_WHITE, 0.5)], tags=["npc"], seats=0),
    _prop("npc_host", "Host / Emcee NPC", "npc", [0.5, 0.5, 1.5], _npc_parts("#b45309", "#e8b28a"), tags=["npc"], seats=0),
    _prop("npc_dj", "DJ NPC", "npc", [0.5, 0.5, 1.5], _npc_parts("#0ea5e9", "#d9a878"), tags=["npc"], seats=0),
    _prop("npc_guest_seated", "Seated Guest", "npc", [0.5, 0.5, 1.2], _seated_npc_parts("#475569"), tags=["npc"], seats=0),
    _prop("npc_guest_standing", "Standing Guest", "npc", [0.5, 0.5, 1.5], _npc_parts("#7f1d1d"), tags=["npc"], seats=0),
    _prop("npc_chef", "Chef NPC", "npc", [0.5, 0.5, 1.5], _npc_parts("#f8fafc", "#e8b28a") + [_p("cone", [0.14, 0.14, 0.18], [0, 1.5, 0], OFF_WHITE, 0.7)], tags=["npc"], seats=0),
    _prop("npc_security", "Security NPC", "npc", [0.55, 0.55, 1.55], _npc_parts("#0f172a", "#c99a6a"), tags=["npc"], seats=0),
    _prop("npc_cleaner", "Cleaner NPC", "npc", [0.5, 0.5, 1.5], _npc_parts("#166534", "#e8b28a"), tags=["npc"], seats=0),
]


# =================================================================================
# Rich variant expansions
# ---------------------------------------------------------------------------------
# Deliverable: 100+ distinct catalog items with 20+ *style x material/finish*
# variants for every major category (Seating, Sofas & Sectionals, Tables &
# Counters, Curtains/Shades/Canopies and Architecture & Shells).
#
# Nothing here ships an asset file. We keep the same lightweight JSON recipe
# schema (a list of primitive `parts`) but lean on richer profiles: `lathe`
# (turned/curved solids - vases, cushions, posts) and `extrude` (bevelled
# slabs, cushions, tufted panels) which the browser expands with Three.js
# LatheGeometry / ExtrudeGeometry. A handful of shapes render identically to
# older clients thanks to the renderer's safe fallback.
# =================================================================================

import math as _math

TEAK = "#7a5230"
RATTAN = "#c8a566"
CONCRETE = "#9b9b96"
CORTEN = "#8a4b2a"
STEEL = "#6b7280"
LINEN = "#d8cdbb"
SAIL = "#efe7d8"
VELVET_GREEN = "#1f5b45"
VELVET_BLUE = "#27395e"
VELVET_RED = "#7c2233"
VELVET_OCHRE = "#8a6a1f"
NEON_GREEN = "#39ff14"

# Material/finish presets shared by the generators below. Every preset carries
# the same keys (`main`, `trim`, `seat`, `accent`) so one builder can render any
# finish - the "20 visual variants" come from style x finish, not from shape.
_FINISHES: Dict[str, List[Dict[str, str]]] = {
    "wood": [
        {"key": "oak", "label": "Natural Oak", "main": WOOD_LIGHT, "trim": ESPRESSO, "seat": CUSHION, "accent": BRASS},
        {"key": "walnut", "label": "Walnut", "main": "#5a3a24", "trim": "#2a1a12", "seat": "#c9b48f", "accent": BRASS},
        {"key": "teak", "label": "Weathered Teak", "main": TEAK, "trim": "#3a2a1a", "seat": LINEN, "accent": STEEL},
        {"key": "black", "label": "Matte Black", "main": "#20242b", "trim": "#0d1013", "seat": "#8a8f98", "accent": BLACK_METAL},
    ],
    "upholstery": [
        {"key": "velvet_green", "label": "Velvet Green", "main": VELVET_GREEN, "trim": "#0f2f24", "seat": "#12463a", "accent": BRASS},
        {"key": "velvet_blue", "label": "Velvet Blue", "main": VELVET_BLUE, "trim": "#16233c", "seat": "#2f4670", "accent": STEEL},
        {"key": "velvet_red", "label": "Velvet Rouge", "main": VELVET_RED, "trim": "#4a1420", "seat": "#9a2f42", "accent": BRASS},
        {"key": "ochre", "label": "Ochre Leather", "main": VELVET_OCHRE, "trim": "#4a3810", "seat": "#b08b2e", "accent": BRASS},
    ],
    "rattan": [
        {"key": "natural", "label": "Natural Rattan", "main": RATTAN, "trim": "#8a6a3a", "seat": LINEN, "accent": BRASS},
        {"key": "charcoal", "label": "Charcoal Weave", "main": "#4a4a4e", "trim": "#232326", "seat": "#9aa1ab", "accent": STEEL},
        {"key": "honey", "label": "Honey Cane", "main": "#d3a35a", "trim": "#8a6a3a", "seat": SAIL, "accent": BRASS},
        {"key": "sage", "label": "Sage Weave", "main": "#7d8a6a", "trim": "#3f4a35", "seat": LINEN, "accent": BRASS},
    ],
    "stone": [
        {"key": "marble", "label": "Carrara Marble", "main": MARBLE, "trim": BLACK_METAL, "seat": OFF_WHITE, "accent": BRASS},
        {"key": "concrete", "label": "Polished Concrete", "main": CONCRETE, "trim": STEEL, "seat": "#c9c2b4", "accent": STEEL},
        {"key": "brass", "label": "Brass Edge", "main": BRASS, "trim": ESPRESSO, "seat": OFF_WHITE, "accent": BRASS},
        {"key": "basalt", "label": "Basalt Black", "main": "#2a2c30", "trim": BLACK_METAL, "seat": "#6b7280", "accent": STEEL},
    ],
    "canvas": [
        {"key": "sail", "label": "Sail Cream", "main": SAIL, "trim": BLACK_METAL, "seat": "#e2d8c8", "accent": BRASS},
        {"key": "charcoal", "label": "Charcoal Weave", "main": "#3a3d42", "trim": "#1b1d20", "seat": "#54585e", "accent": STEEL},
        {"key": "terracotta", "label": "Terracotta", "main": "#b5613a", "trim": "#5c2f1c", "seat": "#d08a63", "accent": BRASS},
        {"key": "olive", "label": "Olive Canvas", "main": "#6b6f4a", "trim": "#33361f", "seat": "#8f9367", "accent": STEEL},
    ],
    "shell": [
        {"key": "corten", "label": "Corten Steel", "main": CORTEN, "trim": "#4a2a18", "seat": STEEL, "accent": "#d97a3a"},
        {"key": "charcoal", "label": "Charcoal Steel", "main": "#23262b", "trim": "#121417", "seat": STEEL, "accent": NEON_CYAN},
        {"key": "concrete", "label": "Raw Concrete", "main": CONCRETE, "trim": "#6b6b66", "seat": "#b8b8b2", "accent": STEEL},
        {"key": "timber", "label": "Timber Frame", "main": TEAK, "trim": ESPRESSO, "seat": WOOD_LIGHT, "accent": BRASS},
    ],
}


def _gen(prefix: str, name: str, category: str, footprint: List[float], builder, finish_key: str, *, seats: int = 0, tags: Optional[List[str]] = None) -> List[Dict[str, Any]]:
    """One prop per finish preset for a given style builder -> the variants."""
    out: List[Dict[str, Any]] = []
    for f in _FINISHES[finish_key]:
        out.append(
            _prop(
                f"{prefix}_{f['key']}",
                f"{name} · {f['label']}",
                category,
                footprint,
                builder(f),
                tags=tags or [],
                seats=seats,
            )
        )
    return out


# ---- seating builders -----------------------------------------------------------
def _bistro_chair_parts(f: Dict[str, str]) -> List[Dict[str, Any]]:
    return [
        _p("extrude", [0.46, 0.06, 0.46], [0, 0.45, 0], f["seat"], 0.7, 0.05),
        _p("extrude", [0.46, 0.42, 0.5], [0, 0.72, -0.18], f["main"], 0.6, 0.1),  # curved back
        _p("cylinder", [0.02, 0.02, 0.45], [0.18, 0.22, 0.18], f["trim"], 0.35, 0.7),
        _p("cylinder", [0.02, 0.02, 0.45], [-0.18, 0.22, 0.18], f["trim"], 0.35, 0.7),
        _p("cylinder", [0.02, 0.02, 0.45], [0.18, 0.22, -0.18], f["trim"], 0.35, 0.7),
        _p("cylinder", [0.02, 0.02, 0.45], [-0.18, 0.22, -0.18], f["trim"], 0.35, 0.7),
    ]


def _wishbone_parts(f: Dict[str, str]) -> List[Dict[str, Any]]:
    return [
        _p("extrude", [0.46, 0.06, 0.44], [0, 0.45, 0], f["seat"], 0.75, 0.05),
        _p("torus", [0.19, 0.03], [0, 0.78, -0.18], f["main"], 0.6, 0.05, rot=[1.3, 0, 0]),
        _p("box", [0.05, 0.42, 0.05], [0, 0.66, -0.2], f["main"], 0.6),
        _p("box", [0.04, 0.44, 0.04], [0.17, 0.22, 0.16], f["main"], 0.6, rot=[0, 0, 0.06]),
        _p("box", [0.04, 0.44, 0.04], [-0.17, 0.22, 0.16], f["main"], 0.6, rot=[0, 0, -0.06]),
        _p("box", [0.04, 0.44, 0.04], [0.17, 0.22, -0.16], f["trim"], 0.6),
        _p("box", [0.04, 0.44, 0.04], [-0.17, 0.22, -0.16], f["trim"], 0.6),
    ]


def _tufted_armchair_parts(f: Dict[str, str]) -> List[Dict[str, Any]]:
    parts = [
        _p("extrude", [0.72, 0.16, 0.72], [0, 0.44, 0], f["seat"], 0.9, 0.0),
        _p("extrude", [0.72, 0.62, 0.18], [0, 0.74, -0.3], f["main"], 0.9, 0.0),  # tufted back
        _p("extrude", [0.14, 0.38, 0.72], [0.34, 0.58, 0], f["main"], 0.9, 0.0),  # arm L
        _p("extrude", [0.14, 0.38, 0.72], [-0.34, 0.58, 0], f["main"], 0.9, 0.0),  # arm R
        _p("cylinder", [0.03, 0.03, 0.34], [0.3, 0.17, 0.3], f["trim"], 0.5, 0.2),
        _p("cylinder", [0.03, 0.03, 0.34], [-0.3, 0.17, 0.3], f["trim"], 0.5, 0.2),
        _p("cylinder", [0.03, 0.03, 0.34], [0.3, 0.17, -0.3], f["trim"], 0.5, 0.2),
        _p("cylinder", [0.03, 0.03, 0.34], [-0.3, 0.17, -0.3], f["trim"], 0.5, 0.2),
    ]
    # Button tufting on the backrest.
    for i, x in enumerate((-0.2, 0, 0.2)):
        parts.append(_p("sphere", [0.03, 0.03, 0.03], [x, 0.86, -0.21], f["trim"], 0.4, 0.3))
    return parts


def _folding_patio_parts(f: Dict[str, str]) -> List[Dict[str, Any]]:
    parts = [
        _p("extrude", [0.46, 0.05, 0.46], [0, 0.45, 0], f["seat"], 0.7, 0.1),
        _p("box", [0.05, 0.42, 0.05], [0.17, 0.22, 0.16], f["main"], 0.5, 0.3, rot=[0, 0, 0.08]),
        _p("box", [0.05, 0.42, 0.05], [-0.17, 0.22, 0.16], f["main"], 0.5, 0.3, rot=[0, 0, -0.08]),
        _p("box", [0.05, 0.42, 0.05], [0.17, 0.22, -0.16], f["main"], 0.5, 0.3, rot=[0, 0, -0.08]),
        _p("box", [0.05, 0.42, 0.05], [-0.17, 0.22, -0.16], f["main"], 0.5, 0.3, rot=[0, 0, 0.08]),
    ]
    for i in range(4):
        parts.append(_p("box", [0.4, 0.04, 0.03], [0, 0.6 + i * 0.09, -0.19], f["main"], 0.5, 0.3))
    return parts


def _banquette_parts(f: Dict[str, str]) -> List[Dict[str, Any]]:
    return [
        _p("extrude", [2.1, 0.45, 0.85], [0, 0.3, 0.06], f["main"], 0.9, 0.0),
        _p("extrude", [2.1, 0.7, 0.4], [0, 0.62, -0.6], f["main"], 0.9, 0.0),  # curved back
        _p("extrude", [2.0, 0.14, 0.7], [0, 0.55, 0.05], f["seat"], 0.85, 0.0),
        _p("box", [0.14, 0.55, 0.9], [1.03, 0.28, 0.05], f["trim"], 0.6, 0.2),
        _p("box", [0.14, 0.55, 0.9], [-1.03, 0.28, 0.05], f["trim"], 0.6, 0.2),
    ]


# ---- sofa / sectional builders --------------------------------------------------
def _module_sofa_parts(f: Dict[str, str]) -> List[Dict[str, Any]]:
    parts = [
        _p("extrude", [1.9, 0.2, 0.9], [0, 0.42, 0], f["main"], 0.9, 0.0),
        _p("extrude", [0.9, 0.5, 0.9], [-0.5, 0.42, 0.9], f["main"], 0.9, 0.0),  # L-return
        _p("extrude", [0.9, 0.5, 0.9], [-0.5, 0.6, 0.9], f["seat"], 0.85, 0.0),
        _p("extrude", [1.9, 0.55, 0.2], [0, 0.62, -0.35], f["seat"], 0.85, 0.0),
        _p("box", [0.18, 0.42, 0.9], [0.86, 0.5, 0], f["main"], 0.9, 0.0),
        _p("box", [0.06, 0.3, 0.06], [0.8, 0.14, 0.36], f["trim"], 0.5, 0.3),
        _p("box", [0.06, 0.3, 0.06], [-0.8, 0.14, 0.36], f["trim"], 0.5, 0.3),
    ]
    return parts


def _chesterfield_parts(f: Dict[str, str]) -> List[Dict[str, Any]]:
    parts = [
        _p("extrude", [2.2, 0.3, 0.95], [0, 0.4, 0], f["main"], 0.85, 0.0),
        _p("extrude", [2.2, 0.75, 0.3], [0, 0.75, -0.4], f["main"], 0.85, 0.0),
        _p("cylinder", [0.16, 0.16, 2.0], [0, 1.1, -0.42], f["main"], 0.85, 0.0, rot=[0, 0, 1.5708]),
        _p("box", [0.24, 0.5, 0.95], [1.0, 0.6, 0], f["main"], 0.85, 0.0),
        _p("box", [0.24, 0.5, 0.95], [-1.0, 0.6, 0], f["main"], 0.85, 0.0),
        _p("extrude", [2.0, 0.14, 0.72], [0, 0.57, 0.04], f["seat"], 0.8, 0.0),
    ]
    for x in (-0.5, 0, 0.5):
        parts.append(_p("sphere", [0.03, 0.03, 0.03], [x, 0.95, -0.26], f["trim"], 0.4, 0.3))
    return parts


def _low_lounge_parts(f: Dict[str, str]) -> List[Dict[str, Any]]:
    return [
        _p("extrude", [2.4, 0.22, 1.0], [0, 0.3, 0], f["main"], 0.85, 0.0),
        _p("extrude", [2.4, 0.42, 0.22], [0, 0.5, -0.4], f["main"], 0.85, 0.0),
        _p("extrude", [2.2, 0.12, 0.8], [0, 0.43, 0.06], f["seat"], 0.8, 0.0),
        _p("box", [0.06, 0.28, 0.06], [1.1, 0.14, 0.4], f["trim"], 0.5, 0.3),
        _p("box", [0.06, 0.28, 0.06], [-1.1, 0.14, 0.4], f["trim"], 0.5, 0.3),
        _p("box", [0.06, 0.28, 0.06], [1.1, 0.14, -0.4], f["trim"], 0.5, 0.3),
        _p("box", [0.06, 0.28, 0.06], [-1.1, 0.14, -0.4], f["trim"], 0.5, 0.3),
    ]


def _daybed_parts(f: Dict[str, str]) -> List[Dict[str, Any]]:
    return [
        _p("extrude", [1.4, 0.4, 2.0], [0, 0.35, 0], f["main"], 0.9, 0.0),
        _p("extrude", [1.4, 0.14, 1.8], [0, 0.6, 0.05], f["seat"], 0.85, 0.0),
        _p("extrude", [0.16, 0.6, 2.0], [-0.68, 0.7, 0], f["main"], 0.9, 0.0),
        _p("cylinder", [0.22, 0.22, 0.4], [0, 1.3, -0.7], f["trim"], 0.8, 0.0, rot=[0, 0, 1.5708]),
        _p("box", [1.1, 0.06, 0.5], [0, 0.66, 0.6], f["accent"], 0.8, 0.0),
    ]


def _rattan_sofa_parts(f: Dict[str, str]) -> List[Dict[str, Any]]:
    parts = [
        _p("extrude", [1.9, 0.2, 0.85], [0, 0.4, 0], f["main"], 0.85, 0.0),
        _p("extrude", [1.9, 0.5, 0.18], [0, 0.66, -0.34], f["main"], 0.85, 0.0),
        _p("box", [0.16, 0.42, 0.85], [0.87, 0.52, 0], f["main"], 0.8, 0.0),
        _p("box", [0.16, 0.42, 0.85], [-0.87, 0.52, 0], f["main"], 0.8, 0.0),
        _p("extrude", [1.7, 0.14, 0.7], [0, 0.54, 0.02], f["seat"], 0.85, 0.0),
    ]
    for y in (0.2, 0.9, 1.5):
        parts.append(_p("cylinder", [0.04, 0.04, 1.8], [0, y, -0.42], f["trim"], 0.6, 0.1, rot=[0, 0, 1.5708]))
    return parts


# ---- table & counter builders ---------------------------------------------------
def _marble_bistro_parts(f: Dict[str, str]) -> List[Dict[str, Any]]:
    return [
        _p("lathe", [0.55, 0.07], [0, 0.75, 0], f["main"], 0.35, 0.05),
        _p("lathe", [0.07, 0.72], [0, 0.37, 0], f["trim"], 0.5, 0.3),
        _p("lathe", [0.4, 0.05], [0, 0.03, 0], f["trim"], 0.5, 0.3),
    ]


def _live_edge_parts(f: Dict[str, str]) -> List[Dict[str, Any]]:
    parts = [
        _p("extrude", [2.6, 0.08, 1.1], [0, 0.76, 0], f["main"], 0.6, 0.05),
        _p("box", [0.12, 0.72, 1.0], [-1.0, 0.36, 0], f["trim"], 0.6, 0.1),
        _p("box", [0.12, 0.72, 1.0], [1.0, 0.36, 0], f["trim"], 0.6, 0.1),
        _p("box", [2.2, 0.06, 0.1], [0, 0.2, 0], f["trim"], 0.6, 0.1),
    ]
    return parts


def _high_top_parts(f: Dict[str, str]) -> List[Dict[str, Any]]:
    return [
        _p("lathe", [0.4, 0.07], [0, 1.05, 0], f["main"], 0.4, 0.1),
        _p("cylinder", [0.05, 0.06, 1.0], [0, 0.52, 0], f["trim"], 0.4, 0.6),
        _p("lathe", [0.34, 0.06], [0, 0.03, 0], f["trim"], 0.4, 0.6),
    ]


def _booth_table_parts(f: Dict[str, str]) -> List[Dict[str, Any]]:
    return [
        _p("extrude", [1.1, 0.07, 0.7], [0, 0.74, 0], f["main"], 0.4, 0.05),
        _p("box", [0.08, 0.7, 0.08], [0.4, 0.37, 0.25], f["trim"], 0.5, 0.4),
        _p("box", [0.08, 0.7, 0.08], [-0.4, 0.37, 0.25], f["trim"], 0.5, 0.4),
        _p("box", [0.08, 0.7, 0.08], [0.4, 0.37, -0.25], f["trim"], 0.5, 0.4),
        _p("box", [0.08, 0.7, 0.08], [-0.4, 0.37, -0.25], f["trim"], 0.5, 0.4),
    ]


def _pass_counter_parts(f: Dict[str, str]) -> List[Dict[str, Any]]:
    return [
        _p("extrude", [3.2, 0.1, 0.9], [0, 1.08, 0], f["main"], 0.4, 0.1),
        _p("box", [3.0, 1.0, 0.75], [0, 0.52, 0], f["trim"], 0.6, 0.2),
        _p("box", [3.3, 0.06, 0.1], [0, 1.14, 0.45], f["accent"], 0.3, 0.6),
        _p("box", [1.0, 0.5, 0.05], [0, 1.7, -0.4], f["accent"], 0.4, 0.2, None, 1.0, f["accent"]),
    ]


# ---- curtain / shade / canopy builders ------------------------------------------
def _sail_parts(f: Dict[str, str]) -> List[Dict[str, Any]]:
    parts = [
        _p("box", [0.16, 3.0, 0.16], [-1.5, 1.5, -1.5], f["trim"], 0.6, 0.3),
        _p("box", [0.16, 3.0, 0.16], [1.5, 1.5, -1.5], f["trim"], 0.6, 0.3),
        _p("box", [0.16, 3.0, 0.16], [-1.5, 1.5, 1.5], f["trim"], 0.6, 0.3),
        _p("box", [0.16, 3.0, 0.16], [1.5, 1.5, 1.5], f["trim"], 0.6, 0.3),
    ]
    for i, off in enumerate((-0.5, 0.0, 0.5)):
        parts.append(_p("extrude", [3.2, 0.05, 3.2], [0, 3.0 + off * 0.35, off * 0.6], f["main"], 0.85, 0.0, rot=[off * 0.12, 0, 0]))
    for z in (-1.2, 0, 1.2):
        parts.append(_p("box", [3.2, 0.06, 0.08], [0, 3.0, z], f["trim"], 0.6, 0.2))
    return parts


def _drape_parts(f: Dict[str, str]) -> List[Dict[str, Any]]:
    parts = [_p("cylinder", [0.03, 0.03, 1.8], [0, 2.9, 0], f["trim"], 0.4, 0.5, rot=[0, 0, 1.5708])]
    for i, off in enumerate((-0.6, -0.2, 0.2, 0.6)):
        parts.append(_p("extrude", [0.4, 2.8, 0.07], [off, 1.4, (i % 2) * 0.06], f["main"], 0.9, 0.0))
    parts.append(_p("torus", [0.12, 0.03], [-0.6, 1.7, 0.05], f["accent"], 0.5, 0.2, rot=[1.5708, 0, 0]))
    return parts


def _sheer_divider_parts(f: Dict[str, str]) -> List[Dict[str, Any]]:
    parts = []
    for i, off in enumerate((-0.75, -0.25, 0.25, 0.75)):
        parts.append(_p("plane", [0.5, 2.6], [off, 1.4, 0], f["main"], 0.9, 0.0, None, 0.4))
    parts.append(_p("box", [1.8, 0.06, 0.06], [0, 2.7, 0], f["trim"], 0.4, 0.5))
    parts.append(_p("box", [0.06, 2.7, 0.06], [-0.9, 1.35, 0], f["trim"], 0.4, 0.5))
    parts.append(_p("box", [0.06, 2.7, 0.06], [0.9, 1.35, 0], f["trim"], 0.4, 0.5))
    return parts


def _cantilever_umbrella_parts(f: Dict[str, str]) -> List[Dict[str, Any]]:
    return [
        _p("lathe", [0.34, 0.12], [0, 0.06, 0], f["trim"], 0.7, 0.3),
        _p("cylinder", [0.07, 0.07, 2.9], [0, 1.45, 0], f["trim"], 0.4, 0.5),
        _p("box", [1.6, 0.08, 0.08], [0.8, 2.85, 0], f["trim"], 0.4, 0.5),
        _p("cone", [1.6, 1.6, 0.5], [1.5, 2.6, 0], f["main"], 0.85, 0.0),
        _p("lathe", [0.96, 0.14], [1.5, 2.42, 0], f["trim"], 0.7, 0.3),
    ]


def _retractable_awning_parts(f: Dict[str, str]) -> List[Dict[str, Any]]:
    parts = [
        _p("box", [3.0, 0.35, 0.2], [0, 2.7, 0], f["trim"], 0.5, 0.4),
        _p("box", [3.0, 0.5, 0.06], [0, 2.45, 0.06], f["trim"], 0.5, 0.4),
    ]
    for i, off in enumerate((0.3, 0.7, 1.1)):
        parts.append(_p("extrude", [3.0, 0.06, 0.5], [0, 2.5 - off * 0.25, off], f["main"], 0.85, 0.0))
    parts.append(_p("box", [3.0, 0.12, 0.08], [0, 2.2, 1.35], f["accent"], 0.5, 0.4))
    return parts


def _slat_screen_parts(f: Dict[str, str]) -> List[Dict[str, Any]]:
    parts = [
        _p("box", [0.08, 2.6, 0.08], [-0.95, 1.3, 0], f["trim"], 0.5, 0.4),
        _p("box", [0.08, 2.6, 0.08], [0.95, 1.3, 0], f["trim"], 0.5, 0.4),
    ]
    for i in range(9):
        parts.append(_p("box", [1.9, 0.16, 0.04], [0, 0.3 + i * 0.26, 0], f["main"], 0.7, 0.1))
    return parts


# ---- architecture & shell builders ----------------------------------------------
def _container_module_parts(f: Dict[str, str]) -> List[Dict[str, Any]]:
    parts = [
        _p("box", [4.0, 0.12, 2.6], [0, 0.06, 0], f["trim"], 0.7, 0.3),
        _p("box", [4.0, 0.12, 2.6], [0, 2.74, 0], f["trim"], 0.7, 0.3),
        _p("box", [0.12, 2.8, 2.6], [-1.94, 1.4, 0], f["main"], 0.55, 0.35),
        _p("box", [0.12, 2.8, 2.6], [1.94, 1.4, 0], f["main"], 0.55, 0.35),
        _p("box", [4.0, 2.8, 0.12], [0, 1.4, -1.24], f["main"], 0.55, 0.35),
    ]
    for i in range(9):
        parts.append(_p("box", [0.07, 2.6, 0.07], [-1.7 + i * 0.42, 1.4, -1.32], f["trim"], 0.5, 0.4))
    parts += [
        _p("box", [0.9, 2.05, 0.1], [-1.2, 1.02, 1.28], f["trim"], 0.5, 0.4),
        _p("box", [2.0, 1.3, 0.08], [0.9, 1.5, 1.28], GLASS, 0.1, 0.0, None, 0.35),
        _p("box", [2.05, 0.1, 0.12], [0.9, 0.83, 1.3], f["trim"], 0.5, 0.4),
        _p("box", [2.2, 0.4, 0.09], [0, 2.32, 1.3], f["accent"], 0.4, 0.2),
    ]
    return parts


def _arch_gate_parts(f: Dict[str, str]) -> List[Dict[str, Any]]:
    return [
        _p("box", [0.3, 2.8, 0.35], [-1.1, 1.4, 0], f["main"], 0.85, 0.05),
        _p("box", [1.4, 0.35, 0.4], [0, 2.62, 0], f["main"], 0.85, 0.05),
        _p("torus", [0.72, 0.18], [0, 2.4, 0], f["main"], 0.85, 0.05, rot=[0, 1.5708, 0]),
        _p("box", [0.3, 2.8, 0.35], [1.1, 1.4, 0], f["main"], 0.85, 0.05),
        _p("box", [2.4, 0.16, 0.5], [0, 2.95, 0], f["accent"], 0.4, 0.4),
    ]


def _staircase_parts(f: Dict[str, str]) -> List[Dict[str, Any]]:
    parts = [
        _p("box", [1.4, 0.14, 0.5], [0, 0.14 + i * 0.24, -1.2 + i * 0.45], f["main"], 0.8, 0.1)
        for i in range(6)
    ]
    parts.append(_p("box", [0.06, 1.1, 3.2], [0.68, 1.5, 0], f["trim"], 0.4, 0.5, rot=[0.45, 0, 0]))
    parts.append(_p("box", [0.06, 1.1, 3.2], [-0.68, 1.5, 0], f["trim"], 0.4, 0.5, rot=[0.45, 0, 0]))
    return parts


def _skylight_parts(f: Dict[str, str]) -> List[Dict[str, Any]]:
    parts = [
        _p("box", [3.2, 0.1, 0.1], [0, 3.0, -1.5], f["trim"], 0.5, 0.4),
        _p("box", [3.2, 0.1, 0.1], [0, 3.0, 1.5], f["trim"], 0.5, 0.4),
        _p("box", [0.1, 0.1, 3.1], [-1.55, 3.0, 0], f["trim"], 0.5, 0.4),
        _p("box", [0.1, 0.1, 3.1], [1.55, 3.0, 0], f["trim"], 0.5, 0.4),
        _p("plane", [3.1, 3.1], [0, 2.99, 0], GLASS, 0.08, 0.0, [-1.5708, 0, 0], 0.22),
    ]
    for i in range(4):
        parts.append(_p("box", [0.06, 0.06, 3.1], [-1.2 + i * 0.8, 3.02, 0], f["trim"], 0.5, 0.4))
    return parts


def _upper_wall_parts(f: Dict[str, str]) -> List[Dict[str, Any]]:
    parts = [
        _p("box", [6.0, 0.2, 3.0], [0, 3.1, 0], f["main"], 0.8, 0.1),
        _p("box", [6.0, 2.4, 0.16], [0, 4.4, -1.5], f["main"], 0.85, 0.05),
        _p("box", [6.0, 0.16, 3.0], [0, 5.6, 0], f["trim"], 0.6, 0.3),
        _p("box", [6.0, 0.9, 0.06], [0, 3.6, 1.5], GLASS, 0.1, 0.0, None, 0.3),
    ]
    for x in (-2.8, -1.4, 0, 1.4, 2.8):
        parts.append(_p("box", [0.1, 2.4, 0.1], [x, 4.4, -1.58], f["trim"], 0.5, 0.4))
    return parts


def _glass_dome_parts(f: Dict[str, str]) -> List[Dict[str, Any]]:
    """A round hall capped by a steel-and-glass lattice dome (reference 3)."""
    parts = [
        _p("cylinder", [3.6, 3.7, 0.5], [0, 3.35, 0], f["trim"], 0.6, 0.25),  # cornice ring
        _p("sphere", [3.3, 24, 14], [0, 3.6, 0], GLASS, 0.06, 0.0, None, 0.16),  # glazed shell
    ]
    # Concentric meridian "mullion" rings of decreasing radius (the dome lattice).
    for i, r in enumerate((3.28, 2.7, 1.95, 1.0)):
        parts.append(_p("torus", [r, 0.05], [0, 3.6 + i * 0.82, 0], f["main"], 0.5, 0.45, rot=[1.5708, 0, 0]))
    # Radial ribs from the cornice to the apex hub.
    for k in range(12):
        ang = k / 12 * 6.2831853
        parts.append(
            _p(
                "box",
                [0.06, 3.3, 0.06],
                [round(_math.cos(ang) * 1.7, 3), 5.2, round(_math.sin(ang) * 1.7, 3)],
                f["main"],
                0.5,
                0.45,
                rot=[0.78, -ang, 0.0],
            )
        )
    parts.append(_p("sphere", [0.22, 12, 10], [0, 6.95, 0], f["accent"], 0.4, 0.6))  # apex hub
    parts.append(_p("cylinder", [3.7, 3.8, 0.2], [0, 0.1, 0], CONCRETE, 0.9, 0.05))  # plinth
    return parts


# ---- generated variant catalog --------------------------------------------------
_EXTRA_PROPS: List[Dict[str, Any]] = []
_EXTRA_PROPS += _gen("bistro_chair", "Bistro Chair", "seating", [0.46, 0.48, 0.9], _bistro_chair_parts, "wood", seats=1, tags=["indoor", "bistro"])
_EXTRA_PROPS += _gen("wishbone_chair", "Wishbone Chair", "seating", [0.5, 0.5, 0.85], _wishbone_parts, "wood", seats=1, tags=["indoor", "dining"])
_EXTRA_PROPS += _gen("tufted_armchair", "Tufted Armchair", "seating", [0.8, 0.78, 0.85], _tufted_armchair_parts, "upholstery", seats=1, tags=["indoor", "lounge"])
_EXTRA_PROPS += _gen("folding_patio_chair", "Folding Patio Chair", "seating", [0.5, 0.55, 0.88], _folding_patio_parts, "wood", seats=1, tags=["outdoor", "patio"])
_EXTRA_PROPS += _gen("curved_banquette", "Curved Banquette", "seating", [2.2, 1.0, 0.95], _banquette_parts, "upholstery", seats=4, tags=["booth", "indoor"])

_EXTRA_PROPS += _gen("modular_sofa_l", "Modular L Sofa", "sofa", [2.0, 1.9, 0.85], _module_sofa_parts, "upholstery", seats=5, tags=["modular"])
_EXTRA_PROPS += _gen("chesterfield_sofa", "Chesterfield Sofa", "sofa", [2.4, 1.0, 1.0], _chesterfield_parts, "upholstery", seats=3, tags=["classic"])
_EXTRA_PROPS += _gen("low_lounge_sofa", "Low-Profile Lounge Sofa", "sofa", [2.5, 1.05, 0.6], _low_lounge_parts, "upholstery", seats=3, tags=["modern"])
_EXTRA_PROPS += _gen("cabana_daybed", "Cabana Daybed", "sofa", [1.5, 2.1, 0.8], _daybed_parts, "canvas", seats=2, tags=["outdoor", "resort"])
_EXTRA_PROPS += _gen("rattan_sofa", "Outdoor Rattan Sofa", "sofa", [2.0, 1.0, 0.9], _rattan_sofa_parts, "rattan", seats=3, tags=["outdoor", "patio"])

_EXTRA_PROPS += _gen("marble_bistro_table", "Round Marble Bistro Table", "tables", [1.2, 1.2, 0.8], _marble_bistro_parts, "stone", seats=2, tags=["bistro", "marble"])
_EXTRA_PROPS += _gen("live_edge_table", "Live-Edge Communal Table", "tables", [2.7, 1.2, 0.8], _live_edge_parts, "wood", seats=8, tags=["communal", "wood"])
_EXTRA_PROPS += _gen("high_top_table", "High-Top Bar Table", "tables", [0.85, 0.85, 1.1], _high_top_parts, "stone", seats=2, tags=["bar", "high-top"])
_EXTRA_PROPS += _gen("booth_table", "Booth Table", "tables", [1.15, 0.75, 0.78], _booth_table_parts, "stone", seats=4, tags=["booth"])
_EXTRA_PROPS += _gen("pass_counter", "Pass-Through Counter", "tables", [3.3, 1.0, 1.15], _pass_counter_parts, "stone", seats=0, tags=["counter", "service"])

_EXTRA_PROPS += _gen("sail_canopy", "Pergola Fabric Sail", "canopy", [3.3, 3.3, 3.1], _sail_parts, "canvas", tags=["pergola", "outdoor", "shade"])
_EXTRA_PROPS += _gen("drape_curtain", "Draped Curtain & Tie-Back", "canopy", [1.4, 0.3, 3.0], _drape_parts, "canvas", tags=["curtain", "indoor"])
_EXTRA_PROPS += _gen("sheer_divider", "Sheer Room Divider", "canopy", [1.9, 0.2, 2.8], _sheer_divider_parts, "canvas", tags=["divider", "sheer"])
_EXTRA_PROPS += _gen("cantilever_umbrella", "Cantilever Umbrella", "canopy", [3.3, 2.0, 2.9], _cantilever_umbrella_parts, "canvas", tags=["outdoor", "umbrella", "shade"])
_EXTRA_PROPS += _gen("retractable_awning", "Retractable Awning", "canopy", [3.0, 1.5, 0.7], _retractable_awning_parts, "canvas", tags=["outdoor", "shade"])
_EXTRA_PROPS += _gen("slat_screen", "Beaded Slat Screen", "canopy", [2.0, 0.15, 2.7], _slat_screen_parts, "wood", tags=["screen", "outdoor"])

_EXTRA_PROPS += _gen("container_module", "Steel Container Module", "architecture", [4.0, 2.6, 2.9], _container_module_parts, "shell", tags=["container", "facade", "shell"])
_EXTRA_PROPS += _gen("arched_gate", "Arched Entry Gate", "architecture", [2.4, 0.4, 3.0], _arch_gate_parts, "shell", tags=["entrance", "arch"])
_EXTRA_PROPS += _gen("grand_staircase", "Grand Staircase", "architecture", [1.5, 3.0, 2.8], _staircase_parts, "shell", tags=["stairs", "multi-floor"])
_EXTRA_PROPS += _gen("roof_skylight", "Roof Skylight", "architecture", [3.3, 3.2, 0.15], _skylight_parts, "shell", tags=["skylight", "roof"])
_EXTRA_PROPS += _gen("upper_wall_slab", "Upper Wall & Slab", "architecture", [6.0, 3.0, 5.6], _upper_wall_parts, "shell", tags=["multi-floor", "structure"])
_EXTRA_PROPS += _gen("glass_dome", "Lattice Glass Dome", "architecture", [7.6, 7.6, 7.1], _glass_dome_parts, "shell", tags=["dome", "glass", "landmark"])

PROP_CATALOG += _EXTRA_PROPS

# ---- Luxury Indian Metro / Dubai Skyline hero props (inspired by user refs) ----
def _perforated_planter_parts(color: str = "#1a1d22", glow: str = "#ffd27a") -> List[Dict[str, Any]]:
    parts = [
        _p("box", [1.6, 0.72, 0.52], [0, 0.36, 0], color, 0.45, 0.65),
        _p("box", [1.54, 0.06, 0.46], [0, 0.73, 0], "#2b1f14", 0.95),
        _p("box", [1.46, 0.06, 0.04], [0, 0.1, 0.27], glow, 0.2, 0.0, emissive=glow),
    ]
    # Glowing perforated light dots across front & back (ref 3).
    for row in range(3):
        for col in range(8):
            x = -0.62 + col * 0.18
            y = 0.22 + row * 0.14
            parts.append(_p("sphere", [0.025, 0.025, 0.025], [x, y, 0.265], glow, 0.2, 0.0, emissive=glow))
            parts.append(_p("sphere", [0.025, 0.025, 0.025], [x, y, -0.265], glow, 0.2, 0.0, emissive=glow))
    for i in range(6):
        parts.append(_p("sphere", [0.22, 0.24, 0.22], [-0.55 + i * 0.22, 0.92 + (i % 2) * 0.06, 0], LEAF if i % 2 == 0 else LEAF_LIGHT, 0.8))
    return parts


def _jaali_screen_parts(frame: str = BLACK_METAL, inlay: str = BRASS) -> List[Dict[str, Any]]:
    parts = [
        _p("box", [0.08, 2.6, 0.1], [-1.0, 1.3, 0], frame, 0.35, 0.75),
        _p("box", [0.08, 2.6, 0.1], [1.0, 1.3, 0], frame, 0.35, 0.75),
        _p("box", [2.08, 0.08, 0.1], [0, 2.6, 0], frame, 0.35, 0.75),
        _p("box", [2.08, 0.08, 0.1], [0, 0.04, 0], frame, 0.35, 0.75),
    ]
    for i in range(5):
        parts.append(_p("torus", [0.22, 0.02], [-0.65 + (i % 3) * 0.65, 0.7 + (i // 3) * 1.1, 0], inlay, 0.25, 0.85))
    for x in (-0.5, 0, 0.5):
        parts.append(_p("box", [0.025, 2.5, 0.03], [x, 1.3, 0], inlay, 0.25, 0.85))
    for y in (0.65, 1.3, 1.95):
        parts.append(_p("box", [1.96, 0.025, 0.03], [0, y, 0], inlay, 0.25, 0.85))
    return parts


def _luxury_reception_parts(marble: str = "#ece7de", trim: str = BRASS, base: str = "#1a1f28") -> List[Dict[str, Any]]:
    parts = [
        _p("extrude", [2.8, 1.05, 0.82], [0, 0.525, 0], base, 0.35, 0.35),
        _p("extrude", [2.9, 0.12, 0.94], [0, 1.1, 0], marble, 0.22, 0.08),
        _p("box", [2.84, 0.05, 0.05], [0, 1.0, 0.43], trim, 0.25, 0.9),
        _p("box", [2.6, 0.04, 0.04], [0, 0.08, 0.43], "#ffd27a", 0.2, 0.0, emissive="#ffd27a"),
        _p("box", [0.55, 0.36, 0.05], [0.72, 1.36, -0.25], "#0f172a", 0.4, 0.4, emissive="#22d3ee"),
        _p("cylinder", [0.06, 0.08, 0.28], [-0.9, 1.3, 0.12], trim, 0.25, 0.9),
        _p("sphere", [0.1, 0.1, 0.1], [-0.9, 1.48, 0.12], "#fff7ed", 0.2, 0.0, emissive="#ffe4a0"),
    ]
    for i in range(11):
        parts.append(_p("cylinder", [0.035, 0.035, 0.88], [-1.1 + i * 0.22, 0.52, 0.42], trim if i % 2 == 0 else "#2a303c", 0.35, 0.65))
    return parts


def _onyx_bar_parts() -> List[Dict[str, Any]]:
    parts = [
        _p("extrude", [4.2, 1.05, 0.95], [0, 0.52, 0], "#f2c98a", 0.25, 0.1, emissive="#f59e0b"),
        _p("extrude", [4.35, 0.1, 1.1], [0, 1.1, 0], "#181c24", 0.18, 0.4),
        _p("box", [4.25, 0.05, 0.06], [0, 1.15, 0.54], BRASS, 0.2, 0.9),
        _p("cylinder", [0.025, 0.025, 3.8], [0, 0.22, 0.56], BRASS, 0.2, 0.9, rot=[0, 0, 1.5708]),
    ]
    for x in (-1.9, -1.0, 0, 1.0, 1.9):
        parts.append(_p("box", [0.05, 1.0, 0.04], [x, 0.52, 0.5], BLACK_METAL, 0.3, 0.8))
    return parts


def _champagne_tower_parts() -> List[Dict[str, Any]]:
    parts = [
        _p("cylinder", [0.55, 0.58, 0.85], [0, 0.42, 0], "#1a1f28", 0.25, 0.5),
        _p("cylinder", [0.58, 0.58, 0.06], [0, 0.87, 0], BRASS, 0.2, 0.9),
        _p("cylinder", [0.5, 0.5, 0.04], [0, 0.91, 0], "#fff4d6", 0.1, 0.0, emissive="#ffe4a0"),
    ]
    layers = [(3, 0.98), (2, 1.14), (1, 1.3)]
    for n, y in layers:
        off = (n - 1) * 0.12
        for ix in range(n):
            for iz in range(n):
                parts.append(_p("cone", [0.055, 0.055, 0.14], [ix * 0.24 - off, y, iz * 0.24 - off], "#f9f1df", 0.08, 0.0, rot=[3.1416, 0, 0], opacity=0.65))
    return parts


def _boucle_curved_sofa_parts(color: str = "#ece5d8") -> List[Dict[str, Any]]:
    parts = []
    for i in range(7):
        ang = -1.05 + i * 0.35
        r = 1.45
        x = _math.sin(ang) * r
        z = -_math.cos(ang) * r + 1.0
        parts.append(_p("extrude", [0.64, 0.36, 0.82], [x, 0.26, z], color, 0.95, 0.0, rot=[0, ang, 0]))
        parts.append(_p("extrude", [0.64, 0.48, 0.22], [x - _math.sin(ang) * 0.3, 0.62, z + _math.cos(ang) * 0.3], color, 0.95, 0.0, rot=[0, ang, 0]))
    parts.append(_p("cylinder", [0.55, 0.55, 0.34], [0, 0.17, 0.0], "#1e222a", 0.3, 0.4))
    parts.append(_p("cylinder", [0.57, 0.57, 0.05], [0, 0.36, 0.0], BRASS, 0.25, 0.9))
    return parts


def _infinity_pool_parts() -> List[Dict[str, Any]]:
    return [
        _p("box", [5.2, 0.22, 2.8], [0, 0.11, 0], "#1d222b", 0.35, 0.2),
        _p("box", [4.9, 0.08, 2.5], [0, 0.21, 0], "#1890b8", 0.05, 0.15, opacity=0.82),
        _p("box", [4.92, 0.03, 0.04], [0, 0.2, 1.26], "#38bdf8", 0.2, 0.0, emissive="#38bdf8"),
        _p("box", [4.92, 0.03, 0.04], [0, 0.2, -1.26], "#38bdf8", 0.2, 0.0, emissive="#38bdf8"),
        _p("box", [0.04, 0.03, 2.52], [-2.46, 0.2, 0], "#38bdf8", 0.2, 0.0, emissive="#38bdf8"),
        _p("box", [0.04, 0.03, 2.52], [2.46, 0.2, 0], "#38bdf8", 0.2, 0.0, emissive="#38bdf8"),
    ]


def _louver_pergola_parts() -> List[Dict[str, Any]]:
    parts = [
        _p("box", [0.16, 3.2, 0.16], [-1.9, 1.6, -1.9], BLACK_METAL, 0.3, 0.8),
        _p("box", [0.16, 3.2, 0.16], [1.9, 1.6, -1.9], BLACK_METAL, 0.3, 0.8),
        _p("box", [0.16, 3.2, 0.16], [-1.9, 1.6, 1.9], BLACK_METAL, 0.3, 0.8),
        _p("box", [0.16, 3.2, 0.16], [1.9, 1.6, 1.9], BLACK_METAL, 0.3, 0.8),
        _p("box", [3.96, 0.18, 0.18], [0, 3.2, -1.9], BLACK_METAL, 0.3, 0.8),
        _p("box", [3.96, 0.18, 0.18], [0, 3.2, 1.9], BLACK_METAL, 0.3, 0.8),
        _p("box", [0.18, 0.18, 3.96], [-1.9, 3.2, 0], BLACK_METAL, 0.3, 0.8),
        _p("box", [0.18, 0.18, 3.96], [1.9, 3.2, 0], BLACK_METAL, 0.3, 0.8),
        _p("box", [3.7, 0.03, 0.04], [0, 3.1, -1.78], "#ffd27a", 0.2, 0.0, emissive="#ffd27a"),
        _p("box", [3.7, 0.03, 0.04], [0, 3.1, 1.78], "#ffd27a", 0.2, 0.0, emissive="#ffd27a"),
    ]
    for i in range(11):
        parts.append(_p("box", [3.75, 0.04, 0.22], [0, 3.22, -1.6 + i * 0.32], "#2b303a", 0.35, 0.7, rot=[0.28, 0, 0]))
    return parts


def _glass_elevator_parts() -> List[Dict[str, Any]]:
    parts = [
        _p("box", [2.0, 8.2, 0.08], [0, 4.1, -1.0], GLASS, 0.06, 0.05, opacity=0.25),
        _p("box", [0.08, 8.2, 2.0], [-1.0, 4.1, 0], GLASS, 0.06, 0.05, opacity=0.25),
        _p("box", [0.08, 8.2, 2.0], [1.0, 4.1, 0], GLASS, 0.06, 0.05, opacity=0.25),
        _p("box", [2.1, 0.14, 2.1], [0, 8.2, 0], BLACK_METAL, 0.3, 0.85),
    ]
    for x, z in [(-1.0, -1.0), (1.0, -1.0), (-1.0, 1.0), (1.0, 1.0)]:
        parts.append(_p("box", [0.1, 8.2, 0.1], [x, 4.1, z], BRASS, 0.25, 0.9))
    parts.append(_p("box", [1.76, 0.12, 1.76], [0, 1.2, 0], "#1e222a", 0.3, 0.6))
    parts.append(_p("box", [1.76, 0.08, 1.76], [0, 3.5, 0], "#ffe4a0", 0.2, 0.0, emissive="#ffd27a"))
    return parts


_LUXURY_PROPS: List[Dict[str, Any]] = [
    _prop("perforated_planter_gold", "Glowing Perforated Planter", "nature", [1.6, 0.55, 1.15], _perforated_planter_parts(), tags=["luxury", "outdoor", "glow"]),
    _prop("perforated_planter_cyan", "Neon Perforated Planter", "nature", [1.6, 0.55, 1.15], _perforated_planter_parts("#141923", "#22d3ee"), tags=["luxury", "nightlife", "glow"]),
    _prop("jaali_screen_brass", "Laser-Cut Jaali Screen", "canopy", [2.1, 0.12, 2.65], _jaali_screen_parts(), tags=["luxury", "privacy", "indian-modern"]),
    _prop("luxury_reception_desk", "Sculpted Fluted Reception Desk", "wayfinding", [2.9, 0.95, 1.5], _luxury_reception_parts(), tags=["reception", "luxury"]),
    _prop("onyx_bar_counter", "Illuminated Curved Onyx Bar", "bar", [4.35, 1.1, 1.2], _onyx_bar_parts(), tags=["bar", "luxury", "glow"]),
    _prop("champagne_tower", "Illuminated Champagne Tower", "bar", [1.2, 1.2, 1.45], _champagne_tower_parts(), tags=["vip", "celebration", "luxury"]),
    _prop("boucle_curved_sofa", "Curved Bouclé Sectional", "sofa", [3.2, 2.2, 0.9], _boucle_curved_sofa_parts(), tags=["luxury", "lounge"], seats=6),
    _prop("boucle_curved_sofa_emerald", "Curved Velvet Sectional · Emerald", "sofa", [3.2, 2.2, 0.9], _boucle_curved_sofa_parts("#1c4f41"), tags=["luxury", "lounge"], seats=6),
    _prop("infinity_pool_edge", "Reflecting Infinity Pool", "nature", [5.2, 2.8, 0.25], _infinity_pool_parts(), tags=["outdoor", "water", "luxury"]),
    _prop("louver_pergola", "Bioclimatic Louver Pergola", "canopy", [4.0, 4.0, 3.3], _louver_pergola_parts(), tags=["outdoor", "rooftop", "luxury"]),
    _prop("glass_elevator", "Glass Elevator Shaft", "architecture", [2.1, 2.1, 8.2], _glass_elevator_parts(), tags=["multi-floor", "luxury", "elevator"]),
    _prop("led_cocktail_table", "Illuminated Cocktail Table", "tables", [0.85, 0.85, 1.08], [
        _p("cylinder", [0.42, 0.42, 0.06], [0, 1.05, 0], "#e0f2fe", 0.1, 0.1, emissive="#38bdf8"),
        _p("cylinder", [0.08, 0.14, 1.0], [0, 0.52, 0], BLACK_METAL, 0.3, 0.8),
        _p("cylinder", [0.34, 0.38, 0.06], [0, 0.03, 0], BRASS, 0.25, 0.9),
    ], tags=["bar", "glow", "luxury"], seats=2),
    _prop("ribbed_barstool_brass", "Ribbed Swivel Barstool · Brass", "seating", [0.46, 0.46, 1.02], [
        _p("cylinder", [0.21, 0.2, 0.08], [0, 0.78, 0], "#1f2937", 0.75),
        _p("torus", [0.18, 0.04], [0, 0.9, -0.08], "#1f2937", 0.75, rot=[1.4, 0, 0]),
        _p("cylinder", [0.035, 0.035, 0.74], [0, 0.38, 0], BRASS, 0.25, 0.9),
        _p("torus", [0.17, 0.015], [0, 0.28, 0], BRASS, 0.25, 0.9, rot=[1.5708, 0, 0]),
        _p("cylinder", [0.23, 0.25, 0.03], [0, 0.015, 0], BRASS, 0.25, 0.9),
    ], tags=["bar", "luxury"], seats=1),
    _prop("vip_throne_gold", "High-Back VIP Throne", "seating", [0.85, 0.82, 1.45], [
        _p("extrude", [0.76, 0.18, 0.72], [0, 0.46, 0], "#2b1635", 0.85),
        _p("extrude", [0.76, 1.0, 0.16], [0, 0.95, -0.28], "#2b1635", 0.85),
        _p("box", [0.82, 1.05, 0.06], [0, 0.96, -0.35], BRASS, 0.25, 0.9),
        _p("box", [0.12, 0.36, 0.68], [0.38, 0.66, 0], BRASS, 0.25, 0.9),
        _p("box", [0.12, 0.36, 0.68], [-0.38, 0.66, 0], BRASS, 0.25, 0.9),
        _p("cylinder", [0.04, 0.03, 0.38], [0.3, 0.19, 0.28], BRASS, 0.25, 0.9),
        _p("cylinder", [0.04, 0.03, 0.38], [-0.3, 0.19, 0.28], BRASS, 0.25, 0.9),
        _p("cylinder", [0.04, 0.03, 0.38], [0.3, 0.19, -0.28], BRASS, 0.25, 0.9),
        _p("cylinder", [0.04, 0.03, 0.38], [-0.3, 0.19, -0.28], BRASS, 0.25, 0.9),
    ], tags=["vip", "luxury"], seats=1),
    _prop("brass_pendant_cluster", "Brass Pendant Cluster", "lighting", [1.1, 1.1, 2.6], [
        _p("cylinder", [0.32, 0.32, 0.04], [0, 3.0, 0], BLACK_METAL, 0.35, 0.8),
        _p("cylinder", [0.012, 0.012, 1.1], [-0.2, 2.45, 0.12], BRASS, 0.25, 0.9),
        _p("sphere", [0.14, 0.14, 0.14], [-0.2, 1.88, 0.12], "#ffe4a0", 0.18, 0.0, emissive="#ffd27a"),
        _p("cylinder", [0.012, 0.012, 1.5], [0.18, 2.25, -0.14], BRASS, 0.25, 0.9),
        _p("sphere", [0.16, 0.16, 0.16], [0.18, 1.48, -0.14], "#ffe4a0", 0.18, 0.0, emissive="#ffd27a"),
        _p("cylinder", [0.012, 0.012, 0.8], [0.05, 2.6, 0.22], BRASS, 0.25, 0.9),
        _p("sphere", [0.11, 0.11, 0.11], [0.05, 2.18, 0.22], "#ffe4a0", 0.18, 0.0, emissive="#ffd27a"),
    ], tags=["lighting", "luxury"]),
    _prop("neon_quote_sign", "Neon Quote Wall Sign", "lighting", [2.2, 0.16, 1.1], [
        _p("box", [2.2, 1.0, 0.06], [0, 2.0, 0], "#11151d", 0.4, 0.3),
        _p("box", [1.8, 0.06, 0.05], [0, 2.2, 0.05], NEON_PINK, 0.15, 0.0, emissive=NEON_PINK),
        _p("box", [1.3, 0.06, 0.05], [-0.15, 1.98, 0.05], "#ffd27a", 0.15, 0.0, emissive="#ffd27a"),
        _p("box", [1.5, 0.05, 0.05], [0.1, 1.76, 0.05], NEON_CYAN, 0.15, 0.0, emissive=NEON_CYAN),
    ], tags=["lighting", "neon", "luxury"]),
    _prop("marble_lounge_pod", "Marble-Base Lounge Pod", "sofa", [2.0, 2.0, 1.6], [
        _p("cylinder", [0.95, 1.0, 0.22], [0, 0.11, 0], MARBLE, 0.25, 0.1),
        _p("torus", [0.92, 0.16], [0, 0.34, 0], "#d9d1c5", 0.9, rot=[1.5708, 0, 0]),
        _p("cylinder", [0.68, 0.68, 0.14], [0, 0.28, 0], "#ebe4d8", 0.9),
        _p("cylinder", [0.06, 0.06, 1.3], [0, 0.9, -0.75], BRASS, 0.25, 0.9),
        _p("sphere", [0.85, 0.85, 0.32], [0, 1.5, -0.1], "#ebe4d8", 0.85, opacity=0.4),
    ], tags=["luxury", "vip", "rooftop"], seats=3),
    _prop("curved_glass_wall", "Curved Glass Curtain Wall", "architecture", [4.2, 1.2, 3.8], [
        _p("box", [1.4, 3.6, 0.06], [-1.35, 1.8, -0.35], GLASS, 0.06, 0.1, rot=[0, 0.32, 0], opacity=0.28),
        _p("box", [1.45, 3.6, 0.06], [0, 1.8, -0.58], GLASS, 0.06, 0.1, opacity=0.28),
        _p("box", [1.4, 3.6, 0.06], [1.35, 1.8, -0.35], GLASS, 0.06, 0.1, rot=[0, -0.32, 0], opacity=0.28),
        _p("box", [4.1, 0.1, 0.12], [0, 3.65, -0.45], BLACK_METAL, 0.3, 0.85),
        _p("box", [4.1, 0.1, 0.12], [0, 0.05, -0.45], BLACK_METAL, 0.3, 0.85),
        _p("box", [0.08, 3.6, 0.12], [-0.7, 1.8, -0.56], BLACK_METAL, 0.3, 0.85),
        _p("box", [0.08, 3.6, 0.12], [0.7, 1.8, -0.56], BLACK_METAL, 0.3, 0.85),
    ], tags=["facade", "glass", "luxury"]),
    _prop("glass_staircase_modern", "Floating Glass Staircase", "architecture", [1.6, 4.6, 4.0], [
        _p("box", [1.45, 0.1, 0.42], [0, 0.25 + i * 0.36, -1.8 + i * 0.36], "#d8cfc2", 0.35, 0.1)
        for i in range(10)
    ] + [
        _p("box", [0.05, 1.05, 4.8], [0.75, 2.2, -0.1], GLASS, 0.06, 0.1, rot=[0.785, 0, 0], opacity=0.35),
        _p("box", [0.05, 1.05, 4.8], [-0.75, 2.2, -0.1], GLASS, 0.06, 0.1, rot=[0.785, 0, 0], opacity=0.35),
        _p("box", [0.08, 0.06, 4.9], [0.75, 2.75, -0.1], BRASS, 0.25, 0.9, rot=[0.785, 0, 0]),
    ], tags=["stairs", "multi-floor", "luxury"]),
]

PROP_CATALOG += _LUXURY_PROPS

# ---- indexes / helpers ----------------------------------------------------------
PROP_BY_ID: Dict[str, Dict[str, Any]] = {p["id"]: p for p in PROP_CATALOG}

PROP_GROUPS: List[Dict[str, str]] = [
    {"id": "seating", "name": "Chairs & Barstools"},
    {"id": "sofa", "name": "Sofas & Lounge"},
    {"id": "tables", "name": "Tables & Bars"},
    {"id": "canopy", "name": "Curtains, Pergolas & Shades"},
    {"id": "architecture", "name": "Architecture & Facades"},
    {"id": "structure", "name": "Structure & Shelter"},
    {"id": "bar", "name": "Bar & Nightlife"},
    {"id": "lighting", "name": "Lighting & Neon"},
    {"id": "nature", "name": "Plants & Water"},
    {"id": "decor", "name": "Decor & Props"},
    {"id": "wayfinding", "name": "Reception & Wayfinding"},
    {"id": "tech", "name": "Tech & AV"},
    {"id": "tableware", "name": "Tableware"},
    {"id": "npc", "name": "Animated NPCs"},
]

NPC_IDS = [p["id"] for p in PROP_CATALOG if p["category"] == "npc"]


def get_prop(prop_id: str) -> Optional[Dict[str, Any]]:
    return PROP_BY_ID.get(prop_id)


def props_for_ids(ids: List[str]) -> List[Dict[str, Any]]:
    return [PROP_BY_ID[i] for i in ids if i in PROP_BY_ID]


def scene_prop_catalog(prop_ids: List[str]) -> Dict[str, Dict[str, Any]]:
    """Resolve the prop *recipes* (with parts) used by a scene graph."""
    out: Dict[str, Dict[str, Any]] = {}
    for pid in prop_ids:
        if pid and pid not in out:
            prop = PROP_BY_ID.get(pid)
            if prop:
                out[pid] = prop
    return out


def catalog_meta(include_parts: bool = False) -> Dict[str, Any]:
    """Catalog payload for the frontend builder (optionally with part geometry)."""
    return {
        "groups": PROP_GROUPS,
        "count": len(PROP_CATALOG),
        "props": [
            {
                "id": p["id"],
                "name": p["name"],
                "category": p["category"],
                "tags": p["tags"],
                "seats": p["seats"],
                "footprint": p["footprint"],
                "part_count": len(p.get("parts") or []),
                **({"parts": p["parts"]} if include_parts else {}),
            }
            for p in PROP_CATALOG
        ],
    }
