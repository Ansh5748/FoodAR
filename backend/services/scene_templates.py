"""Parametric 3D venue templates for DishLook v2.

59 presets (~50% restaurant/cafe/resort, ~50% bar/nightlife) described as
*lightweight metadata*, not heavy `.glb` files. `build_scene()` turns a template plus a few
scalars (floor count, table count, seats per table, zone layout) into a complete
JSON scene graph that the browser renderer expands into real geometry with the
`core.props` catalogue.

Everything is deterministic (seeded by template id + params) so a saved scene
re-renders identically, and 100% free/open-source - no external assets.
"""

import math
import random
from typing import Any, Dict, List, Optional

FLOOR_HEIGHT = 4.0

LIGHTING_PRESETS: Dict[str, Dict[str, Any]] = {
    "sunny_morning": {"mode": "day", "background": "#b8d9f8", "sky_top": "#5fa4e6", "sky_bottom": "#e8f3ff", "ambient": 0.92, "sun": 1.35, "color": "#fff4e0", "fog": True, "fog_near": 36, "fog_far": 95},
    "golden_hour": {"mode": "day", "background": "#e8b382", "sky_top": "#524a78", "sky_bottom": "#f7c27d", "ambient": 0.72, "sun": 1.25, "color": "#ffb347", "fog": True, "fog_near": 34, "fog_far": 90},
    "warm_evening": {"mode": "evening", "background": "#121a2d", "sky_top": "#0b1224", "sky_bottom": "#25304d", "ambient": 0.48, "sun": 0.55, "color": "#fbbf24", "fog": True, "fog_near": 32, "fog_far": 92},
    "nightclub": {"mode": "evening", "background": "#0f0d24", "sky_top": "#08061a", "sky_bottom": "#231942", "ambient": 0.36, "sun": 0.35, "color": "#c084fc", "fog": True, "fog_near": 30, "fog_far": 86},
    "rainy_cozy": {"mode": "day", "background": "#3b4b5c", "sky_top": "#233040", "sky_bottom": "#5c6f82", "ambient": 0.62, "sun": 0.55, "color": "#93c5fd", "fog": True, "fog_near": 28, "fog_far": 80},
}

ZONE_LAYOUTS = ["grid", "rows", "perimeter", "booths", "u_shape", "club", "mixed"]

FOOTPRINT_TYPES = [
    "l_shape",
    "u_shape_courtyard",
    "curved_atrium",
    "terraced_rooftop",
    "container_stack",
    "narrow_bistro",
    "hex_island",
]

# ---- template library -----------------------------------------------------------
# Common decorative prop palettes reused across templates.
_CAFE_PROPS = ["potted_plant", "hanging_plant", "wall_art", "brass_pendant_cluster", "table_lantern", "chalkboard_menu", "side_table", "rug", "perforated_planter_gold"]
_OUTDOOR_PROPS = ["cantilever_umbrella_sail", "potted_plant", "string_lights", "perforated_planter_gold", "palm_tree", "louver_pergola", "hedge", "jaali_screen_brass"]
_FINE_PROPS = ["brass_pendant_cluster", "chandelier", "wall_art", "vase", "centerpiece_flowers", "mirror", "sculpture", "rug", "boucle_curved_sofa"]
_BAR_PROPS = ["back_bar_shelf", "bottle_shelf", "beer_tap", "neon_quote_sign", "bar_backdrop", "glass_rack", "floor_lamp", "speaker", "champagne_tower"]
_CLUB_PROPS = ["dj_booth", "dance_floor", "vip_booth", "neon_quote_sign", "bar_backdrop", "speaker", "spot_light", "champagne_tower", "perforated_planter_cyan"]

# Large-footprint shells that are anchored as deliberate landmarks (never
# scattered into the dining floor).
_LANDMARKS = {
    "glass_dome_charcoal",
    "container_module_corten",
    "container_module_charcoal",
    "container_module_concrete",
    "container_module_timber",
}


def _t(
    tid: str,
    name: str,
    category: str,
    vibe: str,
    description: str,
    zones: List[str],
    *,
    tables: int,
    seats: int,
    floors: int = 1,
    layout: str = "grid",
    lighting: str = "warm_evening",
    ground: str = "#8a7358",
    pattern: str = "wood",
    wall: str = "#2a2320",
    accent: str = "#f59e0b",
    props: Optional[List[str]] = None,
    bar: bool = False,
    club: bool = False,
) -> Dict[str, Any]:
    return {
        "id": tid,
        "name": name,
        "category": category,
        "vibe": vibe,
        "description": description,
        "zones": zones,
        "defaults": {
            "floors": floors,
            "tables": tables,
            "seats_per_table": seats,
            "zone_layout": layout,
        },
        "palette": {"ground": ground, "pattern": pattern, "wall": wall, "accent": accent},
        "lighting": lighting,
        "prop_palette": props or _CAFE_PROPS,
        "bar": bar,
        "club": club,
    }


TEMPLATE_LIBRARY: List[Dict[str, Any]] = [
    # ---- restaurants / cafes (31) ----------------------------------------------
    _t("classic_dining_hall", "Classic Dining Hall", "restaurant", "timeless", "Warm wood, pendant lamps and a bustling main floor.", ["Main Hall", "Window", "Corner"], tables=16, seats=4, lighting="warm_evening", ground="#7c5a3a", wall="#2c221a", accent="#c9a227"),
    _t("cozy_cafe", "Cozy Cafe", "restaurant", "cosy", "Small tables, hanging plants and soft morning light.", ["Window", "Reading Nook", "Counter"], tables=10, seats=2, lighting="sunny_morning", ground="#a98c6b", pattern="tile", wall="#5a4632", props=_CAFE_PROPS),
    _t("bistro_corner", "Bistro Corner", "restaurant", "chic", "Marble tops, brass details and a chalkboard menu.", ["Main", "Bar Rail", "Window"], tables=12, seats=2, lighting="golden_hour", ground="#6b6b6b", pattern="stone", wall="#3a3a3a", accent="#b98a56"),
    _t("fine_dining", "Fine Dining", "restaurant", "elegant", "Chandeliers, white linen and intimate spacing.", ["Main Hall", "Private", "Window"], tables=14, seats=4, lighting="warm_evening", ground="#3a2f3a", pattern="carpet", wall="#241b22", accent="#d4af37", props=_FINE_PROPS),
    _t("family_restaurant", "Family Restaurant", "restaurant", "lively", "Big booths and long tables for groups of all sizes.", ["Main Hall", "Booths", "Kids Corner"], tables=18, seats=4, layout="booths", lighting="sunny_morning", ground="#8a6a45", wall="#3f3024", accent="#e56b8a"),
    _t("rooftop_restaurant", "Rooftop Restaurant", "restaurant", "breezy", "Open sky, string lights and skyline views.", ["Terrace", "Skyline", "Bar"], tables=16, seats=4, layout="perimeter", lighting="golden_hour", ground="#9c8f7a", pattern="deck", wall="#262a30", props=_OUTDOOR_PROPS),
    _t("courtyard_dining", "Courtyard Dining", "restaurant", "rustic", "A central fountain ringed by leafy tables.", ["Courtyard", "Arcade", "Garden"], tables=18, seats=4, layout="perimeter", lighting="sunny_morning", ground="#b7a98c", pattern="stone", wall="#6b5a45", props=["fountain", "potted_plant", "ficus_tree", "string_lights", "bench"]),
    _t("garden_patio", "Garden Patio", "restaurant", "green", "Hedges, pergolas and picnic-style seating.", ["Patio", "Lawn", "Pergola"], tables=14, seats=4, layout="mixed", lighting="sunny_morning", ground="#6f7d52", pattern="grass", wall="#3c4a2f", props=["hedge", "grass_patch", "flower_bed", "pergola", "umbrella", "potted_plant"]),
    _t("container_cafe", "Container Cafe", "restaurant", "industrial", "Stacked shipping containers with a street-side deck.", ["Container", "Street Deck", "Upper Deck"], tables=12, seats=2, floors=2, layout="rows", lighting="golden_hour", ground="#4a4a4a", pattern="stone", wall="#1f1f1f", accent="#e8b84b", props=["container_module_charcoal", "pergola", "string_lights", "planter_box", "potted_plant", "a_frame_sign"]),
    _t("beachside_shack", "Beachside Shack", "restaurant", "tropical", "Barefoot sand dining under straw canopies.", ["Beach", "Shack", "Sunset Row"], tables=14, seats=4, layout="rows", lighting="golden_hour", ground="#d9c39a", pattern="sand", wall="#8a6a45", props=["umbrella", "palm_tree", "string_lights", "picnic_table", "flower_bed"]),
    _t("resort_poolside", "Resort Poolside", "restaurant", "luxe", "Day beds and loungers around a glinting pool.", ["Poolside", "Cabana", "Lounge"], tables=16, seats=4, layout="perimeter", lighting="sunny_morning", ground="#c9c2b4", pattern="tile", wall="#e8dcc8", props=["umbrella", "palm_tree", "ottoman", "lounge_chair", "potted_plant"]),
    _t("brunch_cafe", "Brunch Cafe", "restaurant", "bright", "Light wood, big windows and communal benches.", ["Main", "Window", "Communal"], tables=14, seats=4, layout="mixed", lighting="sunny_morning", ground="#c2a878", pattern="wood", wall="#f0e6d2", props=["communal_table", "hanging_plant", "wall_art", "pendant_lamp", "coffee_cup"]),
    _t("bakery_cafe", "Bakery Cafe", "restaurant", "artisan", "Display counters, warm ovens and cosy corners.", ["Counter", "Window", "Nook"], tables=10, seats=2, lighting="sunny_morning", ground="#a98c6b", pattern="tile", wall="#6b4a2b", props=["counter" if False else "potted_plant", "chalkboard_menu", "bread_basket", "pendant_lamp", "wall_art"]),
    _t("pizzeria", "Neapolitan Pizzeria", "restaurant", "rustic", "Wood-fired oven, checkered tables and chalkboards.", ["Main Hall", "Oven Side", "Window"], tables=16, seats=4, lighting="warm_evening", ground="#8a5a3a", pattern="tile", wall="#4a2f22", accent="#b91c1c", props=["chalkboard_menu", "bottle_shelf", "potted_plant", "pendant_lamp", "plate_stack"]),
    _t("steakhouse", "Steakhouse", "restaurant", "bold", "Dark leather booths and low amber lighting.", ["Main Hall", "Booths", "Bar Rail"], tables=16, seats=4, layout="booths", lighting="warm_evening", ground="#3a2a24", pattern="carpet", wall="#241a16", accent="#b45309", bar=True, props=["booth_sofa", "pendant_lamp", "wall_art", "bottle_shelf", "candle"]),
    _t("sushi_bar", "Sushi Bar", "restaurant", "minimal", "A calm counter with clean lines and soft light.", ["Sushi Counter", "Tatami", "Window"], tables=12, seats=2, layout="rows", lighting="warm_evening", ground="#c2b294", pattern="wood", wall="#2f2a26", accent="#0f766e", props=["bar_counter", "bamboo", "bonsai", "pendant_lamp", "vase"]),
    _t("thali_house", "Vegetarian Thali House", "restaurant", "warm", "Bright, family-friendly and full of brassware.", ["Main Hall", "Family", "Window"], tables=18, seats=4, lighting="sunny_morning", ground="#b98a56", pattern="tile", wall="#7c5a3a", accent="#e0a800", props=["potted_plant", "wall_art", "pendant_lamp", "plate_stack", "vase"]),
    _t("breakfast_diner", "Breakfast Diner", "restaurant", "retro", "Chrome counter, vinyl booths and neon glow.", ["Counter", "Booths", "Window"], tables=14, seats=4, layout="booths", lighting="warm_evening", ground="#5a5a5a", pattern="tile", wall="#1f2937", accent="#ff3d81", props=["booth_sofa", "neon_sign", "barstool", "coffee_cup", "wall_art"]),
    _t("ice_cream_parlour", "Ice Cream Parlour", "restaurant", "playful", "Pastel walls, counter stools and tiled floors.", ["Counter", "Garden", "Window"], tables=10, seats=2, lighting="sunny_morning", ground="#e6d3d8", pattern="tile", wall="#f6c9d6", accent="#c084fc", props=["barstool", "potted_plant", "neon_sign", "vase", "coffee_cup"]),
    _t("tea_house", "Tea House", "restaurant", "serene", "Low tables, lanterns and quiet corners.", ["Main", "Garden Seat", "Nook"], tables=12, seats=2, layout="mixed", lighting="warm_evening", ground="#c2a878", pattern="wood", wall="#4a3a2a", props=["bonsai", "table_lantern", "bamboo", "vase", "potted_plant"]),
    _t("food_court_corner", "Food Court Corner", "restaurant", "busy", "Tray tables, bright signage and quick turns.", ["Court", "Window", "Counter"], tables=20, seats=4, layout="grid", lighting="sunny_morning", ground="#b0b0b0", pattern="tile", wall="#e5e7eb", accent="#f97316", props=["potted_plant", "neon_sign", "directional_sign", "a_frame_sign", "wall_art"]),
    _t("wine_restaurant", "Wine Restaurant", "restaurant", "refined", "A wall of wine and soft golden light.", ["Main Hall", "Wine Wall", "Window"], tables=14, seats=2, lighting="warm_evening", ground="#3a2f2a", pattern="wood", wall="#241a16", accent="#7f1d1d", props=["bottle_shelf", "wine_glass", "pendant_lamp", "wall_art", "rug"]),
    _t("terrace_lounge", "Terrace Lounge", "restaurant", "chill", "Low sofas, lanterns and sunset views.", ["Terrace", "Lounge", "Edge"], tables=12, seats=2, layout="perimeter", lighting="golden_hour", ground="#9c8f7a", pattern="deck", wall="#262a30", props=["sofa_2seat", "coffee_table", "floor_lamp", "potted_plant", "string_lights"]),
    _t("cloud_kitchen_front", "Cloud Kitchen Front", "restaurant", "sleek", "Pickup counter with a few quick seats.", ["Pickup", "Quick Seats", "Window"], tables=8, seats=2, lighting="sunny_morning", ground="#c9c2b4", pattern="tile", wall="#374151", accent="#22d3ee", props=["counter" if False else "potted_plant", "directional_sign", "kds_screen", "pos_terminal", "wall_art"]),
    _t("heritage_haveli", "Heritage Haveli Dining", "restaurant", "ornate", "Carved arches, brass lanterns and courtyard tables.", ["Courtyard", "Arcade", "Rooftop"], tables=18, seats=4, floors=2, layout="perimeter", lighting="golden_hour", ground="#b98a56", pattern="stone", wall="#6b4a2b", accent="#c9a227", props=["arch", "table_lantern", "fountain", "potted_plant", "rug"]),
    _t("nordic_cafe", "Minimalist Nordic Cafe", "restaurant", "airy", "Pale wood, white walls and clean lines.", ["Main", "Window", "Counter"], tables=12, seats=2, lighting="sunny_morning", ground="#e2d8c8", pattern="wood", wall="#f4f1ea", accent="#7d9aa8", props=["potted_plant", "pendant_lamp", "wall_art", "coffee_cup", "vase"]),
    _t("industrial_loft", "Industrial Loft Eatery", "restaurant", "gritty", "Exposed brick, steel beams and Edison bulbs.", ["Main Hall", "Mezzanine", "Bar Rail"], tables=16, seats=4, floors=2, layout="mixed", lighting="warm_evening", ground="#4a4a4a", pattern="stone", wall="#3a241c", accent="#b45309", bar=True, props=["wall_sconce", "potted_plant", "bottle_shelf", "communal_table", "wall_art"]),
    _t("tropical_tiki_restaurant", "Tropical Tiki Restaurant", "restaurant", "tropical", "Thatch, palms and carved tiki decor.", ["Tiki Hut", "Lagoon", "Deck"], tables=16, seats=4, layout="perimeter", lighting="golden_hour", ground="#c2a878", pattern="sand", wall="#8a6a45", accent="#0f766e", props=["palm_tree", "umbrella", "string_lights", "potted_plant", "flower_bed"]),
    _t("persian_grill", "Persian Grill House", "restaurant", "opulent", "Rich carpets, brass and jewel tones.", ["Main Hall", "Carpet Seating", "Window"], tables=16, seats=4, layout="mixed", lighting="warm_evening", ground="#5a2f33", pattern="carpet", wall="#3a1f24", accent="#c9a227", props=["rug", "table_lantern", "vase", "wall_art", "potted_plant"]),
    _t("coastal_fish_house", "Coastal Fish House", "restaurant", "fresh", "Nautical blues, rope details and sea views.", ["Main Hall", "Window", "Deck"], tables=16, seats=4, layout="rows", lighting="sunny_morning", ground="#a9b7bd", pattern="wood", wall="#dbe7ea", accent="#0369a1", props=["potted_plant", "wall_art", "pendant_lamp", "vase", "side_table"]),
    _t("glass_dome_pavilion", "Glass Dome Pavilion", "restaurant", "grand", "A round hall under a steel-and-glass lattice dome.", ["Atrium", "Colonnade", "Garden"], tables=18, seats=4, layout="perimeter", lighting="sunny_morning", ground="#c9c2b4", pattern="stone", wall="#8f8f8a", accent="#0ea5e9", props=["glass_dome_charcoal", "ficus_tree", "planter_box", "bench", "potted_plant"]),

    # ---- bars / pubs / lounges / clubs (28) ------------------------------------
    _t("sports_bar", "Sports Bar", "bar", "energetic", "Big screens, high tables and a bustling rail.", ["Bar Rail", "Screen Wall", "Booths"], tables=18, seats=4, layout="rows", lighting="warm_evening", ground="#3a3a3a", pattern="tile", wall="#111827", accent="#22c55e", bar=True, props=["bar_counter", "barstool", "kds_screen", "neon_sign", "bottle_shelf"]),
    _t("cocktail_lounge", "Cocktail Lounge", "bar", "sultry", "Velvet booths, brass and low amber glow.", ["Lounge", "Bar", "Corner"], tables=14, seats=2, layout="mixed", lighting="warm_evening", ground="#2a1f2f", pattern="carpet", wall="#1b1220", accent="#c9a227", bar=True, props=["sofa_2seat", "cocktail_station", "floor_lamp", "mirror", "candle"]),
    _t("irish_pub", "Irish Pub", "bar", "hearty", "Dark timber, snug booths and a long bar.", ["Bar Rail", "Snug", "Corner"], tables=18, seats=4, layout="booths", lighting="warm_evening", ground="#5a3a24", pattern="wood", wall="#241a12", accent="#166534", bar=True, props=["bar_counter", "beer_tap", "booth_sofa", "bottle_shelf", "wall_art"]),
    _t("craft_taproom", "Craft Beer Taproom", "bar", "hoppy", "A wall of taps and communal beer-hall seating.", ["Tap Wall", "Communal", "Patio"], tables=20, seats=4, layout="rows", lighting="warm_evening", ground="#4a4238", pattern="stone", wall="#1f2937", accent="#f59e0b", bar=True, props=["bar_counter", "beer_tap", "bottle_shelf", "communal_table", "neon_sign"]),
    _t("rooftop_bar", "Rooftop Bar", "bar", "glam", "Skyline views, low sofas and lantern glow.", ["Skyline", "Lounge", "Bar"], tables=16, seats=2, layout="perimeter", lighting="golden_hour", ground="#9c8f7a", pattern="deck", wall="#1b1f2a", accent="#a855f7", bar=True, props=["sofa_2seat", "cocktail_station", "string_lights", "potted_plant", "floor_lamp"]),
    _t("nightclub_mainfloor", "Nightclub Mainfloor", "bar", "electric", "A packed dance floor ringed by bars and booths.", ["Dance Floor", "Bar", "VIP"], tables=14, seats=4, layout="club", lighting="nightclub", ground="#141824", pattern="tile", wall="#0a0612", accent="#ff3d81", bar=True, club=True, props=_CLUB_PROPS),
    _t("vip_nightclub_booth", "VIP Nightclub Booth", "bar", "exclusive", "Private booths with bottle service and neon.", ["VIP", "Bar", "Dance Floor"], tables=10, seats=6, layout="perimeter", lighting="nightclub", ground="#181022", pattern="carpet", wall="#0a0612", accent="#c9a227", bar=True, club=True, props=["vip_booth", "bottle_shelf", "neon_sign", "spot_light", "ice_bucket"]),
    _t("whisky_bar", "Whisky Bar", "bar", "mellow", "Leather chairs, amber light, deep shelves.", ["Bar Rail", "Lounge", "Corner"], tables=12, seats=2, layout="mixed", lighting="warm_evening", ground="#3a2418", pattern="wood", wall="#1a100c", accent="#b45309", bar=True, props=["armchair", "bottle_shelf", "floor_lamp", "wall_art", "candle"]),
    _t("wine_bar", "Wine Bar", "bar", "refined", "Bottle walls, marble counters and soft jazz.", ["Bar Rail", "Window", "Lounge"], tables=12, seats=2, lighting="warm_evening", ground="#3a2f2a", pattern="wood", wall="#241a16", accent="#7f1d1d", bar=True, props=["bar_counter", "wine_glass", "bottle_shelf", "pendant_lamp", "mirror"]),
    _t("gin_tonic_bar", "Gin & Tonic Bar", "bar", "botanical", "Copper stills, greenery and citrus notes.", ["Bar Rail", "Garden", "Window"], tables=14, seats=2, layout="mixed", lighting="warm_evening", ground="#3a4a3a", pattern="tile", wall="#1f2937", accent="#22d3ee", bar=True, props=["bar_counter", "bottle_shelf", "potted_plant", "neon_sign", "hanging_plant"]),
    _t("tiki_cocktail_bar", "Tiki Cocktail Bar", "bar", "tropical", "Carved idols, thatch and rum-forward cocktails.", ["Bar Rail", "Lanai", "Corner"], tables=14, seats=2, lighting="warm_evening", ground="#7c5a3a", pattern="wood", wall="#3a2418", accent="#0f766e", bar=True, props=["bar_counter", "palm_tree", "string_lights", "bottle_shelf", "table_lantern"]),
    _t("jazz_lounge", "Jazz Lounge", "bar", "intimate", "A small stage, velvet seating and moody light.", ["Lounge", "Stage", "Bar"], tables=12, seats=2, layout="mixed", lighting="warm_evening", ground="#2a1f2f", pattern="carpet", wall="#141018", accent="#a855f7", bar=True, props=["sofa_2seat", "cocktail_station", "floor_lamp", "speaker", "candle"]),
    _t("karaoke_bar", "Karaoke Bar", "bar", "fun", "Neon rooms and a spotlight stage.", ["Rooms", "Stage", "Bar"], tables=12, seats=4, layout="grid", lighting="nightclub", ground="#1b1526", pattern="tile", wall="#0f0a18", accent="#22d3ee", bar=True, club=True, props=["neon_sign", "speaker", "spot_light", "bar_counter", "sofa_2seat"]),
    _t("hookah_lounge", "Hookah Lounge", "bar", "relaxed", "Low sofas, rugs and lantern light.", ["Lounge", "Courtyard", "Bar"], tables=12, seats=2, layout="mixed", lighting="warm_evening", ground="#5a3a3a", pattern="carpet", wall="#2a1a1a", accent="#c9a227", bar=True, props=["sofa_2seat", "coffee_table", "table_lantern", "rug", "potted_plant"]),
    _t("dive_bar", "Dive Bar", "bar", "gritty", "Neon, sticky floors and a jukebox.", ["Bar Rail", "Booths", "Corner"], tables=14, seats=2, layout="booths", lighting="nightclub", ground="#3a3a3a", pattern="tile", wall="#1a1a1a", accent="#ff3d81", bar=True, props=["bar_counter", "barstool", "neon_sign", "speaker", "booth_sofa"]),
    _t("brewpub", "Brewpub", "bar", "craft", "Copper kettles, long tables and exposed steel.", ["Brewhouse", "Communal", "Patio"], tables=20, seats=4, layout="rows", lighting="warm_evening", ground="#4a4238", pattern="stone", wall="#2a231c", accent="#f59e0b", bar=True, props=["bar_counter", "beer_tap", "communal_table", "bottle_shelf", "wall_sconce"]),
    _t("distillery_bar", "Gin Distillery Bar", "bar", "artisan", "Copper stills, chalkboards and tasting flights.", ["Still Room", "Bar Rail", "Window"], tables=12, seats=2, lighting="warm_evening", ground="#4a4a4a", pattern="tile", wall="#374151", accent="#22d3ee", bar=True, props=["bar_counter", "bottle_shelf", "chalkboard_menu", "pendant_lamp", "potted_plant"]),
    _t("sky_bar", "Rooftop Sky Bar", "bar", "glam", "Heated terrace, glass rails and skyline sparkle.", ["Skyline", "Lounge", "Bar"], tables=16, seats=2, layout="perimeter", lighting="nightclub", ground="#2a2f3a", pattern="deck", wall="#141824", accent="#a855f7", bar=True, props=["railing", "sofa_2seat", "cocktail_station", "neon_sign", "string_lights"]),
    _t("beach_bar", "Beach Bar", "bar", "tropical", "Sand floors, tiki bar and sunset cocktails.", ["Beach", "Tiki Bar", "Deck"], tables=16, seats=2, layout="rows", lighting="golden_hour", ground="#d9c39a", pattern="sand", wall="#8a6a45", accent="#0ea5e9", bar=True, props=["umbrella", "bar_counter", "palm_tree", "string_lights", "barstool"]),
    _t("pool_bar", "Poolside Swim-Up Bar", "bar", "resort", "A swim-up bar with submerged stools.", ["Pool Bar", "Deck", "Cabana"], tables=14, seats=2, layout="perimeter", lighting="sunny_morning", ground="#c9c2b4", pattern="tile", wall="#e8dcc8", accent="#0ea5e9", bar=True, props=["bar_counter", "umbrella", "palm_tree", "cocktail_station", "barstool"]),
    _t("champagne_bar", "Champagne Bar", "bar", "chic", "Gold accents, marble and bubbly on ice.", ["Bar Rail", "Lounge", "Window"], tables=12, seats=2, lighting="warm_evening", ground="#e2d8c8", pattern="stone", wall="#2a2320", accent="#d4af37", bar=True, props=["bar_counter", "mirror", "chandelier", "ice_bucket", "vip_booth"]),
    _t("sake_bar", "Sake Bar", "bar", "minimal", "Clean wood, lanterns and quiet precision.", ["Bar Rail", "Tatami", "Window"], tables=10, seats=2, layout="rows", lighting="warm_evening", ground="#c2b294", pattern="wood", wall="#2a2320", accent="#0f766e", bar=True, props=["bar_counter", "bamboo", "bonsai", "table_lantern", "glass_rack"]),
    _t("mezcaleria", "Mezcaleria", "bar", "smoky", "Terracotta, agave and warm lantern light.", ["Bar Rail", "Courtyard", "Corner"], tables=12, seats=2, layout="mixed", lighting="warm_evening", ground="#b98a56", pattern="tile", wall="#5a3a24", accent="#e56b8a", bar=True, props=["bar_counter", "bottle_shelf", "potted_plant", "table_lantern", "cactus"]),
    _t("disco_club", "Disco Club", "bar", "retro", "Mirror ball, illuminated floor and booths.", ["Dance Floor", "Booths", "Bar"], tables=14, seats=4, layout="club", lighting="nightclub", ground="#1b1526", pattern="tile", wall="#0f0a18", accent="#ff3d81", bar=True, club=True, props=["dance_floor", "dj_booth", "vip_booth", "neon_sign", "spot_light"]),
    _t("rooftop_lounge_club", "Rooftop Lounge & Club", "bar", "hybrid", "Chill lounge by day, club by night.", ["Lounge", "Dance Floor", "Bar"], tables=16, seats=2, layout="perimeter", lighting="nightclub", ground="#2a2f3a", pattern="deck", wall="#141824", accent="#a855f7", bar=True, club=True, props=["sofa_2seat", "dance_floor", "dj_booth", "neon_sign", "string_lights"]),
    _t("speakeasy", "Speakeasy", "bar", "secret", "Hidden door, dim lamps and jazz.", ["Main", "Hidden Door", "Bar"], tables=12, seats=2, layout="mixed", lighting="warm_evening", ground="#2a1f1a", pattern="wood", wall="#14100c", accent="#c9a227", bar=True, props=["armchair", "bottle_shelf", "wall_sconce", "candle", "mirror"]),
    _t("piano_bar", "Piano Bar", "bar", "classic", "A grand piano, velvet stools and martinis.", ["Bar Rail", "Piano", "Lounge"], tables=12, seats=2, layout="mixed", lighting="warm_evening", ground="#2a1f2f", pattern="carpet", wall="#141018", accent="#d4af37", bar=True, props=["bar_counter", "armchair", "wall_sconce", "mirror", "candle"]),
    _t("warehouse_rave", "Warehouse Rave", "bar", "underground", "Raw concrete, lasers and a huge floor.", ["Dance Floor", "Bar", "Chill"], tables=18, seats=4, layout="club", lighting="nightclub", ground="#141414", pattern="stone", wall="#0a0a0a", accent="#22d3ee", bar=True, club=True, props=["dance_floor", "dj_booth", "speaker", "spot_light", "neon_sign"]),
]

TEMPLATE_BY_ID: Dict[str, Dict[str, Any]] = {t["id"]: t for t in TEMPLATE_LIBRARY}

# ---- layout helpers -------------------------------------------------------------
TABLE_SHAPE_BY_SEATS = {1: ("square", 1), 2: ("round", 2), 4: ("round", 4), 6: ("rect", 6), 8: ("rect", 8), 10: ("rect", 10)}


def _shape_for_seats(seats: int) -> str:
    if seats <= 2:
        return "round"
    if seats <= 4:
        return "round"
    if seats <= 6:
        return "rect"
    return "rect"


def _clamp(value: Any, lo: int, hi: int, default: int) -> int:
    try:
        return max(lo, min(hi, int(value)))
    except (TypeError, ValueError):
        return default


def normalize_params(template: Dict[str, Any], params: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    d = template["defaults"]
    params = params or {}
    return {
        "floors": _clamp(params.get("floors", d["floors"]), 1, 3, d["floors"]),
        "tables": _clamp(params.get("tables", d["tables"]), 2, 60, d["tables"]),
        "seats_per_table": _clamp(params.get("seats_per_table", d["seats_per_table"]), 1, 10, d["seats_per_table"]),
        "zone_layout": params.get("zone_layout") or d["zone_layout"],
    }


def _rng(seed: str) -> random.Random:
    return random.Random(seed)


def _footprint_for_template(template: Dict[str, Any]) -> str:
    tid = template["id"]
    if any(k in tid for k in ("container", "industrial", "warehouse", "brewpub")):
        return "container_stack"
    if any(k in tid for k in ("courtyard", "garden", "haveli", "poolside", "beachside")):
        return "u_shape_courtyard"
    if any(k in tid for k in ("dome", "fine_dining", "champagne", "wine_restaurant", "wine_bar", "gin_tonic")):
        return "curved_atrium"
    if any(k in tid for k in ("rooftop", "sky_bar", "terrace")):
        return "terraced_rooftop"
    if any(k in tid for k in ("cozy", "bakery", "sushi", "sake", "tea_house", "speakeasy", "nordic", "cloud_kitchen", "ice_cream")):
        return "narrow_bistro"
    if any(k in tid for k in ("nightclub", "disco", "vip", "cocktail", "tiki", "pool_bar", "karaoke", "jazz")):
        return "hex_island"
    return "l_shape"


def _dimensions_for_footprint(footprint: str, tables_n: int, layout: str) -> Any:
    spacing = 3.4 if layout == "club" else 3.0
    if footprint == "narrow_bistro":
        width = max(11.0, round(spacing * 3.6 + 3.0, 1))
        depth = max(18.0, round(max(4, math.ceil(tables_n / 2.2)) * spacing + 6.0, 1))
    elif footprint == "l_shape":
        width = max(16.0, round(max(4, math.ceil(math.sqrt(tables_n) * 1.15)) * spacing + 4.0, 1))
        depth = max(16.0, round(max(4, math.ceil(math.sqrt(tables_n) * 1.05)) * spacing + 4.0, 1))
    elif footprint == "u_shape_courtyard":
        width = max(18.0, round(max(5, math.ceil(math.sqrt(tables_n) * 1.25)) * spacing + 4.0, 1))
        depth = max(16.0, round(max(4, math.ceil(math.sqrt(tables_n) * 1.0)) * spacing + 4.0, 1))
    elif footprint == "container_stack":
        width = max(17.0, round(max(4, math.ceil(math.sqrt(tables_n) * 1.2)) * spacing + 4.0, 1))
        depth = max(13.0, round(max(3, math.ceil(math.sqrt(tables_n) * 0.85)) * spacing + 4.0, 1))
    elif footprint == "curved_atrium":
        span = max(17.0, round(max(4, math.ceil(math.sqrt(tables_n) * 1.15)) * spacing + 5.0, 1))
        width = span
        depth = span
    elif footprint == "hex_island":
        span = max(18.0, round(max(4, math.ceil(math.sqrt(tables_n) * 1.15)) * spacing + 5.0, 1))
        width = span
        depth = round(span * 0.92, 1)
    else:  # terraced_rooftop
        width = max(18.0, round(max(5, math.ceil(math.sqrt(tables_n) * 1.2)) * spacing + 4.0, 1))
        depth = max(15.0, round(max(4, math.ceil(math.sqrt(tables_n) * 0.95)) * spacing + 4.0, 1))
    return width, depth, spacing


def _point_inside_footprint(footprint: str, x: float, z: float, half_w: float, half_d: float) -> bool:
    """Keep tables inside the non-square slab silhouette (and out of central entry aisle)."""
    # Keep front entry + left reception path clear
    if z > half_d - 2.6 and -4.2 < x < 2.2:
        return False
    if footprint == "l_shape":
        # Notch out top-right quadrant for L-shape courtyard terrace
        if x > half_w * 0.18 and z < -half_d * 0.15:
            return False
    elif footprint == "u_shape_courtyard":
        # Open central courtyard notch at the back/center
        if abs(x) < half_w * 0.34 and z < half_d * 0.18 and z > -half_d * 0.55:
            return False
    elif footprint == "curved_atrium" or footprint == "hex_island":
        nx = x / max(1.0, half_w)
        nz = z / max(1.0, half_d)
        if nx * nx + nz * nz > 0.88:
            return False
    return True


def _build_floor_levels(
    width: float,
    depth: float,
    floors_n: int,
    footprint: str,
    palette: Dict[str, str],
    template: Dict[str, Any],
) -> List[Dict[str, Any]]:
    levels: List[Dict[str, Any]] = []
    ground_color = palette["ground"]
    upper_color = "#2e323c" if template["lighting"] in ("warm_evening", "nightclub") else "#d4c8b4"
    roof_color = "#242a36" if template["lighting"] in ("warm_evening", "nightclub") else "#b8a88e"

    for lvl in range(floors_n):
        y = round(lvl * FLOOR_HEIGHT, 2)
        if lvl == 0:
            name = "Ground Floor"
            w_lvl, d_lvl = width, depth
            color = ground_color
            pattern = palette["pattern"]
            cutout = None
            has_rooftop = floors_n == 1 and "rooftop" in template["id"]
        elif lvl == 1:
            name = "Floor 1 · Mezzanine" if floors_n >= 2 else "Floor 1"
            scale = 0.92 if footprint == "terraced_rooftop" else 0.96
            w_lvl = round(width * scale, 1)
            d_lvl = round(depth * scale, 1)
            color = upper_color
            pattern = "wood" if template["category"] == "restaurant" else "terrazzo"
            # Double-height atrium cutout on the front side so ground level stays visible
            cutout = {
                "x": 0.0,
                "z": round(d_lvl * 0.24, 2),
                "w": round(w_lvl * 0.48, 2),
                "d": round(d_lvl * 0.34, 2),
            }
            has_rooftop = floors_n == 2 and any(k in template["id"] for k in ("rooftop", "container", "sky", "terrace"))
        else:
            name = "Floor 2 · Sky Terrace"
            w_lvl = round(width * 0.84, 1)
            d_lvl = round(depth * 0.82, 1)
            color = roof_color
            pattern = "deck"
            cutout = {
                "x": 0.0,
                "z": round(d_lvl * 0.22, 2),
                "w": round(w_lvl * 0.36, 2),
                "d": round(d_lvl * 0.28, 2),
            }
            has_rooftop = True

        levels.append(
            {
                "level": lvl,
                "name": name,
                "y": y,
                "height": FLOOR_HEIGHT,
                "width": w_lvl,
                "depth": d_lvl,
                "shape": footprint,
                "color": color,
                "pattern": pattern,
                "cutout": cutout,
                "has_rooftop": has_rooftop,
            }
        )
    return levels


def build_scene(template_id: str, params: Optional[Dict[str, Any]] = None, *, name: Optional[str] = None) -> Dict[str, Any]:
    """Expand a template + params into a full multi-floor JSON scene graph."""
    template = TEMPLATE_BY_ID.get(template_id)
    if not template:
        raise KeyError(f"Unknown template: {template_id}")

    p = normalize_params(template, params)
    seed = f"{template_id}|{p['floors']}|{p['tables']}|{p['seats_per_table']}|{p['zone_layout']}"
    rng = _rng(seed)

    floors_n = p["floors"]
    tables_n = p["tables"]
    seats = p["seats_per_table"]
    layout = p["zone_layout"]
    zones = list(template["zones"])
    footprint = _footprint_for_template(template)

    # Compute footprint dimensions based on ground floor table density.
    tables_per_floor = max(2, math.ceil(tables_n / floors_n))
    width, depth, spacing = _dimensions_for_footprint(footprint, tables_per_floor, layout)
    half_w = width / 2 - 2.0
    half_d = depth / 2 - 2.0

    # ---- multi-floor slabs ------------------------------------------------------
    floor_levels = _build_floor_levels(width, depth, floors_n, footprint, template["palette"], template)

    # ---- zones ------------------------------------------------------------------
    zone_count = len(zones) or 1
    zone_objs: List[Dict[str, Any]] = []
    band_w = (width - 4.0) / zone_count
    for i, zname in enumerate(zones or ["Main Hall"]):
        zone_objs.append(
            {
                "id": f"zone_{i}",
                "name": zname,
                "color": template["palette"]["accent"],
                "bounds": {
                    "x": round(-half_w + band_w * i + band_w / 2, 2),
                    "z": 0.0,
                    "w": round(band_w, 2),
                    "d": round(depth - 4.0, 2),
                },
                "tags": [zname.lower()],
            }
        )

    # ---- distribute tables across ALL floors ------------------------------------
    tables: List[Dict[str, Any]] = []
    shape = _shape_for_seats(seats)
    created = 0
    for lvl_info in floor_levels:
        lvl = lvl_info["level"]
        lvl_y = lvl_info["y"]
        lw_half = lvl_info["width"] / 2 - 2.2
        ld_half = lvl_info["depth"] / 2 - 2.2
        cutout = lvl_info.get("cutout")

        remaining = tables_n - created
        if remaining <= 0:
            break
        remaining_floors = floors_n - lvl
        quota = remaining if remaining_floors == 1 else max(2, math.ceil(remaining / remaining_floors))

        # Build candidate grid spots inside this floor's footprint.
        spots: List[Any] = []
        cols = max(2, int((lw_half * 2) // max(2.6, spacing - 0.1))) + 1
        rows = max(2, int((ld_half * 2) // max(2.6, spacing - 0.1))) + 1
        for r in range(rows):
            for c in range(cols):
                x = round(-lw_half + (c / max(1, cols - 1)) * lw_half * 2, 2)
                z = round(-ld_half + (r / max(1, rows - 1)) * ld_half * 2, 2)
                if lvl == 0 and not _point_inside_footprint(footprint, x, z, lw_half + 1.2, ld_half + 1.2):
                    continue
                if lvl >= 1 and cutout:
                    if abs(x - cutout["x"]) < cutout["w"] / 2 + 0.9 and abs(z - cutout["z"]) < cutout["d"] / 2 + 0.9:
                        continue
                # Keep staircase corner unobstructed
                if x > lw_half - 2.8 and z > ld_half - 4.4:
                    continue
                # Keep bar wall unobstructed on ground floor
                if z < -ld_half + 1.6 and abs(x) < 3.4:
                    continue
                spots.append((x, z))

        # Ensure enough spots even for high table counts on compact footprints.
        if len(spots) < quota:
            for r in range(max(2, math.ceil(math.sqrt(quota)))):
                for c in range(max(2, math.ceil(quota / max(1, math.ceil(math.sqrt(quota)))))):
                    x = round(-lw_half + (c + 0.5) * (lw_half * 2 / max(2, math.ceil(math.sqrt(quota)))), 2)
                    z = round(-ld_half + (r + 0.5) * (ld_half * 2 / max(2, math.ceil(math.sqrt(quota)))), 2)
                    if lvl == 0 and z > ld_half - 2.2 and -4.2 < x < 2.2:
                        continue
                    spots.append((x, z))

        for x, z in spots[:quota]:
            created += 1
            zone_idx = min(zone_count - 1, int(((x + lw_half) / max(1.0, lw_half * 2)) * zone_count))
            zone = (zones or ["Main Hall"])[zone_idx]
            if lvl == 1:
                zone = zones[1] if len(zones) > 1 else "Mezzanine"
            elif lvl == 2:
                zone = zones[-1] if len(zones) > 2 else "Sky Terrace"
            tables.append(
                {
                    "id": f"tbl_{created:03d}",
                    "label": f"T{created}",
                    "zone": zone,
                    "floor_level": lvl,
                    "shape": shape,
                    "min_seats": max(1, seats - 2),
                    "max_seats": seats,
                    "position": {"x": x, "y": lvl_y, "z": z},
                    "rotation": {"x": 0.0, "y": round(rng.choice([0, 0.7854, 1.5708]) if shape == "square" else 0.0, 4), "z": 0.0},
                    "seats": seats,
                    "is_vip": "vip" in zone.lower() or lvl == 2,
                    "is_window": "window" in zone.lower() or "skyline" in zone.lower() or abs(x) > lw_half * 0.7,
                    "is_outdoor": lvl == 2 or any(k in " ".join(zones).lower() for k in ("patio", "garden", "terrace", "beach", "deck", "lawn", "skyline", "courtyard", "poolside", "lanai")),
                }
            )

    # ---- props (distributed across all floors) ----------------------------------
    props: List[Dict[str, Any]] = []

    def add_prop(prop_id: str, x: float, z: float, *, y: float = 0.0, floor_level: int = 0, ry: float = 0.0, zone: Optional[str] = None, scale: float = 1.0) -> None:
        props.append(
            {
                "id": f"prop_{len(props) + 1:03d}",
                "prop_id": prop_id,
                "floor_level": floor_level,
                "position": {"x": round(x, 2), "y": round(y, 2), "z": round(z, 2)},
                "rotation": {"x": 0.0, "y": round(ry, 4), "z": 0.0},
                "scale": {"x": scale, "y": scale, "z": scale},
                "zone": zone,
            }
        )

    palette = template["prop_palette"]
    has_bar = template["bar"] or any("bar" in z.lower() for z in zones)

    # Ground-floor Bar / Onyx Counter
    if has_bar:
        bar_pid = "onyx_bar_counter" if template["lighting"] in ("warm_evening", "nightclub") else "bar_counter"
        add_prop(bar_pid, 0.0, -half_d + 0.2, y=0.0, floor_level=0, zone="Bar")
        add_prop("back_bar_shelf", 0.0, -half_d - 0.95, y=0.0, floor_level=0, ry=math.pi, zone="Bar")
        add_prop("beer_tap", -1.4, -half_d + 0.45, y=0.0, floor_level=0, zone="Bar")
        if template["lighting"] in ("warm_evening", "nightclub"):
            add_prop("champagne_tower", 1.8, -half_d + 0.2, y=0.0, floor_level=0, zone="Bar")
        for i in range(4):
            add_prop("ribbed_barstool_brass", -1.5 + i * 1.0, -half_d + 1.05, y=0.0, floor_level=0, zone="Bar")

    # Club centerpiece
    if template["club"] or layout == "club":
        add_prop("dance_floor", 0.0, 0.0, y=0.0, floor_level=0, zone="Dance Floor")
        add_prop("dj_booth", 0.0, -half_d + 2.2, y=0.0, floor_level=0, ry=0.0, zone="Dance Floor")
        for i in range(2):
            add_prop("boucle_curved_sofa_emerald", (-half_w + 1.4) if i == 0 else (half_w - 1.4), -1.0 + i * 2.5, y=0.0, floor_level=0, ry=1.5708 if i == 0 else -1.5708, zone="VIP")

    # Signature landmark shells (never overlapping dining tables)
    landmark_ids = [pid for pid in palette if pid in _LANDMARKS]
    scatter_palette = [pid for pid in palette if pid not in _LANDMARKS] or palette
    for li, pid in enumerate(landmark_ids):
        lx = -half_w + (li + 0.5) * ((width - 2.0) / max(1, len(landmark_ids)))
        add_prop(pid, round(lx, 2), round(-half_d - 3.0, 2), y=0.0, floor_level=0, ry=0.0, zone="Landmark")

    # Container-stack cafe extra upper stacked containers (ref 2!)
    if footprint == "container_stack":
        add_prop("container_module_charcoal", -width / 4, -depth / 2 - 1.2, y=0.0, floor_level=0, zone="Shell")
        if floors_n >= 2:
            add_prop("container_module_corten", -width / 4 + 0.4, -depth / 2 - 1.0, y=FLOOR_HEIGHT, floor_level=1, zone="Upper Deck")

    # Decorative props on EVERY floor level
    for lvl_info in floor_levels:
        lvl = lvl_info["level"]
        lvl_y = lvl_info["y"]
        lw_h = lvl_info["width"] / 2 - 1.1
        ld_h = lvl_info["depth"] / 2 - 1.1

        # Corner luxury planters / palms
        for cx, cz in [(-lw_h, -ld_h), (lw_h, -ld_h), (-lw_h, ld_h)]:
            add_prop("perforated_planter_gold" if template["lighting"] != "nightclub" else "perforated_planter_cyan", cx, cz, y=lvl_y, floor_level=lvl)

        # Perimeter curated decor
        count = 10 if lvl == 0 else 8
        for i in range(count):
            prop_id = scatter_palette[(i + lvl * 3) % len(scatter_palette)]
            edge = i % 3
            if edge == 0:
                x, z = round(rng.uniform(-lw_h, lw_h), 2), -ld_h
            elif edge == 1:
                x, z = lw_h, round(rng.uniform(-ld_h, ld_h - 3.5), 2)
            else:
                x, z = -lw_h, round(rng.uniform(-ld_h, ld_h - 2.0), 2)
            add_prop(prop_id, x, z, y=lvl_y, floor_level=lvl, ry=round(rng.uniform(0, 6.28), 2), scale=round(rng.uniform(0.92, 1.1), 2))

        # Top floor / Sky Terrace gets designer louver pergolas, fairy string lights & palms
        if lvl_info.get("has_rooftop"):
            add_prop("louver_pergola", -lw_h * 0.48, -ld_h * 0.25, y=lvl_y, floor_level=lvl, zone="Sky Terrace")
            add_prop("louver_pergola", lw_h * 0.48, -ld_h * 0.25, y=lvl_y, floor_level=lvl, zone="Sky Terrace")
            add_prop("string_lights", 0.0, -ld_h + 0.5, y=lvl_y, floor_level=lvl, scale=1.25)
            add_prop("palm_tree", -lw_h + 0.6, 0.2, y=lvl_y, floor_level=lvl)
            add_prop("palm_tree", lw_h - 0.6, 0.2, y=lvl_y, floor_level=lvl)

        # Floor 1 & 2 brass pendants + lounge pods
        if lvl == 1:
            add_prop("brass_pendant_cluster", -lw_h * 0.4, -ld_h * 0.35, y=lvl_y + 0.6, floor_level=lvl)
            add_prop("brass_pendant_cluster", lw_h * 0.4, -ld_h * 0.35, y=lvl_y + 0.6, floor_level=lvl)
            add_prop("jaali_screen_brass", -lw_h * 0.85, 0.0, y=lvl_y, floor_level=lvl, ry=1.5708)

    # Entrance arch gate (front center) + exterior luxury plaza planters + infinity pool
    entry_z = round(depth / 2 + 0.2, 2)
    entry = {"x": 0.0, "y": 0.0, "z": entry_z}
    spawn_outside = {"x": 0.0, "y": 0.0, "z": round(depth / 2 + 5.8, 2)}

    add_prop("arched_gate_charcoal", 0.0, entry_z, y=0.0, floor_level=0, zone="Entrance")
    add_prop("perforated_planter_gold", -2.3, round(depth / 2 + 1.2, 2), y=0.0, floor_level=0, zone="Plaza")
    add_prop("perforated_planter_gold", 2.3, round(depth / 2 + 1.2, 2), y=0.0, floor_level=0, zone="Plaza")
    add_prop("palm_tree", -4.6, round(depth / 2 + 2.8, 2), y=0.0, floor_level=0, zone="Plaza")
    add_prop("palm_tree", 4.6, round(depth / 2 + 2.8, 2), y=0.0, floor_level=0, zone="Plaza")
    if footprint in ("curved_atrium", "u_shape_courtyard", "terraced_rooftop") or template["vibe"] in ("luxe", "grand", "glam", "elegant"):
        add_prop("infinity_pool_edge", -5.8, round(depth / 2 + 3.6, 2), y=0.0, floor_level=0, zone="Plaza")

    # ---- Reception Desk Rule: INSIDE, few steps to the LEFT after entering -------
    rec_x = round(-min(3.2, max(2.2, width * 0.2)), 2)
    rec_z = round(depth / 2 - 2.3, 2)
    reception_pos = {"x": rec_x, "y": 0.0, "z": rec_z}
    add_prop("luxury_reception_desk", rec_x, rec_z, y=0.0, floor_level=0, ry=0.32, zone="Reception")

    # ---- Working Staircases connecting 0 -> 1 and 1 -> 2 ------------------------
    stairs: List[Dict[str, Any]] = []
    if floors_n >= 2:
        sx = round(width / 2 - 2.2, 2)
        sz = round(depth / 2 - 4.0, 2)
        stairs.append(
            {
                "id": "stair_0_1",
                "from_level": 0,
                "to_level": 1,
                "prop_id": "glass_staircase_modern",
                "position": {"x": sx, "y": 0.0, "z": sz},
                "rotation": {"x": 0.0, "y": math.pi, "z": 0.0},
                "waypoints": [
                    {"x": sx, "y": 0.0, "z": round(sz + 2.0, 2)},
                    {"x": sx, "y": FLOOR_HEIGHT, "z": round(sz - 2.0, 2)},
                ],
            }
        )
    if floors_n >= 3:
        sx = round(-width / 2 + 2.2, 2)
        sz = round(depth / 2 - 4.4, 2)
        stairs.append(
            {
                "id": "stair_1_2",
                "from_level": 1,
                "to_level": 2,
                "prop_id": "glass_staircase_modern",
                "position": {"x": sx, "y": FLOOR_HEIGHT, "z": sz},
                "rotation": {"x": 0.0, "y": math.pi, "z": 0.0},
                "waypoints": [
                    {"x": sx, "y": FLOOR_HEIGHT, "z": round(sz + 2.0, 2)},
                    {"x": sx, "y": FLOOR_HEIGHT * 2, "z": round(sz - 2.0, 2)},
                ],
            }
        )

    # Glass elevator shaft on 3-floor luxury venues
    elevator = None
    if floors_n >= 3:
        elevator = {
            "id": "elev_main",
            "prop_id": "glass_elevator",
            "position": {"x": round(-width / 2 + 2.0, 2), "y": 0.0, "z": round(-depth / 2 + 2.0, 2)},
            "levels": [0, 1, 2],
            "floor_height": FLOOR_HEIGHT,
        }

    # ---- Named animated NPCs ----------------------------------------------------
    npcs: List[Dict[str, Any]] = [
        {
            "id": "npc_rec",
            "name": "Maya · Reception",
            "role": "receptionist",
            "prop_id": "npc_receptionist",
            "station": "reception",
            "floor_level": 0,
            "position": {"x": round(rec_x - 0.15, 2), "y": 0.0, "z": round(rec_z - 0.72, 2)},
            "rotation": {"x": 0, "y": 0.32, "z": 0},
            "animation": "greeting",
        },
        {
            "id": "npc_host",
            "name": "Arjun · Host",
            "role": "host",
            "prop_id": "npc_host",
            "station": "entry",
            "floor_level": 0,
            "position": {"x": 2.1, "y": 0.0, "z": round(depth / 2 - 1.1, 2)},
            "rotation": {"x": 0, "y": -0.35, "z": 0},
            "animation": "idle",
        },
    ]
    if has_bar:
        npcs.append(
            {
                "id": "npc_bartender",
                "name": "Kabir · Mixologist",
                "role": "bartender",
                "prop_id": "npc_bartender",
                "station": "bar",
                "floor_level": 0,
                "position": {"x": 0.0, "y": 0.0, "z": round(-half_d - 0.45, 2)},
                "rotation": {"x": 0, "y": 0, "z": 0},
                "animation": "pouring",
            }
        )
    if template["club"]:
        npcs.append(
            {
                "id": "npc_dj",
                "name": "DJ Rhea",
                "role": "dj",
                "prop_id": "npc_dj",
                "station": "dj",
                "floor_level": 0,
                "position": {"x": 0.0, "y": 0.0, "z": round(-half_d + 1.5, 2)},
                "rotation": {"x": 0, "y": 0, "z": 0},
                "animation": "vibing",
            }
        )

    # Waiters roaming on ground & upper floors
    for lvl_info in floor_levels:
        lvl = lvl_info["level"]
        npcs.append(
            {
                "id": f"npc_waiter_l{lvl}",
                "name": f"Waiter · L{lvl}" if lvl > 0 else "Rohan · Server",
                "role": "waiter",
                "prop_id": "npc_waiter",
                "station": "floor",
                "floor_level": lvl,
                "position": {"x": round(rng.uniform(-half_w * 0.5, half_w * 0.5), 2), "y": lvl_info["y"], "z": round(rng.uniform(-half_d * 0.4, half_d * 0.2), 2)},
                "rotation": {"x": 0, "y": 0, "z": 0},
                "animation": "serving",
            }
        )

    # Seated ambient guest NPCs across tables
    occupied_target = max(1, int(len(tables) * (0.32 if template["category"] == "restaurant" else 0.26)))
    step = max(1, len(tables) // max(1, occupied_target))
    for i in range(0, len(tables), step):
        table = tables[i]
        seats_here = min(2, max(1, seats // 2))
        for s in range(seats_here):
            ang = (s / max(1, seats_here)) * math.pi * 2
            npcs.append(
                {
                    "id": f"npc_g_{i}_{s}",
                    "role": "guest",
                    "prop_id": "npc_guest_seated",
                    "station": f"table:{table['id']}",
                    "floor_level": table.get("floor_level", 0),
                    "position": {
                        "x": round(table["position"]["x"] + math.cos(ang) * 0.72, 2),
                        "y": table["position"]["y"],
                        "z": round(table["position"]["z"] + math.sin(ang) * 0.72, 2),
                    },
                    "rotation": {"x": 0, "y": round(-ang - math.pi / 2, 4), "z": 0},
                    "animation": rng.choice(["chatting", "drinking", "dining"]),
                }
            )

    lighting = dict(LIGHTING_PRESETS.get(template["lighting"], LIGHTING_PRESETS["warm_evening"]))
    walls = _build_walls(floor_levels, template["palette"]["wall"], template["palette"]["pattern"], template["palette"]["accent"])

    return {
        "schema": "dishlook.scene.v2",
        "template_id": template_id,
        "name": name or template["name"],
        "category": template["category"],
        "vibe": template["vibe"],
        "footprint": footprint,
        "floor_height": FLOOR_HEIGHT,
        "meta": {
            "floors": floors_n,
            "tables": len(tables),
            "seats_per_table": seats,
            "zone_layout": layout,
            "zones": zones,
            "footprint": footprint,
            "floor_height": FLOOR_HEIGHT,
        },
        "lighting": template["lighting"],
        "lighting_values": lighting,
        "background": lighting["background"],
        "ground": {
            "size": [width, depth],
            "shape": footprint,
            "pattern": template["palette"]["pattern"],
            "color": template["palette"]["ground"],
        },
        "floors": floor_levels,
        "stairs": stairs,
        "elevator": elevator,
        "walls": walls,
        "zones": zone_objs,
        "props": props,
        "tables": tables,
        "npcs": npcs,
        "spawn_outside": {"position": spawn_outside, "rotation": {"x": 0, "y": math.pi, "z": 0}},
        "entry": {"position": entry, "rotation": {"x": 0, "y": math.pi, "z": 0}},
        "reception": {
            "position": reception_pos,
            "stand_spot": {"x": round(rec_x + 0.55, 2), "y": 0.0, "z": round(rec_z + 1.15, 2)},
            "rotation": {"x": 0, "y": 0.32, "z": 0},
            "prop_id": "luxury_reception_desk",
            "side": "left",
        },
    }


def _build_walls(
    floor_levels: List[Dict[str, Any]],
    color: str,
    pattern: str,
    accent: str,
) -> List[Dict[str, Any]]:
    walls: List[Dict[str, Any]] = []
    for info in floor_levels:
        lvl = info["level"]
        y = info["y"]
        w = info["width"]
        d = info["depth"]
        fp = info.get("shape", "l_shape")
        wh = FLOOR_HEIGHT - 0.25 if not info.get("has_rooftop") else 1.1
        kind_side = "glass" if (lvl >= 1 and not info.get("has_rooftop")) else ("rail" if info.get("has_rooftop") else "wall")

        if fp == "curved_atrium":
            # Segmented elliptical curtain wall / balustrade following the curved slab
            segs = 12
            rx = w * 0.51
            rz = d * 0.51
            for s in range(segs):
                a0 = (s / segs) * math.pi * 2
                a1 = ((s + 1) / segs) * math.pi * 2
                am = (a0 + a1) / 2
                x0, z0 = rx * math.cos(a0), rz * math.sin(a0)
                x1, z1 = rx * math.cos(a1), rz * math.sin(a1)
                mx, mz = (x0 + x1) / 2, (z0 + z1) / 2
                # Keep front entry doorway gap clear on ground floor
                if lvl == 0 and mz > rz * 0.72 and abs(mx) < 1.8:
                    continue
                seg_len = round(math.hypot(x1 - x0, z1 - z0), 3)
                ry = round(-math.atan2(z1 - z0, x1 - x0), 4)
                is_back = mz < -rz * 0.35 and lvl == 0 and not info.get("has_rooftop")
                walls.append(
                    {
                        "id": f"l{lvl}_curve_{s}",
                        "floor_level": lvl,
                        "kind": "wall" if is_back else "glass",
                        "position": {"x": round(mx, 2), "y": y, "z": round(mz, 2)},
                        "rotation": {"x": 0.0, "y": ry, "z": 0.0},
                        "size": [seg_len, wh, 0.12 if is_back else 0.08],
                        "color": color if is_back else "#bcd7e6",
                        "pattern": pattern if is_back else "glass",
                    }
                )
        elif fp == "hex_island":
            # Octagonal chamfered perimeter matching buildSlabShape('hex_island')
            hw, hd = w / 2, d / 2
            c = min(hw, hd) * 0.42
            verts = [
                (-hw + c, -hd),
                (hw - c, -hd),
                (hw, -hd + c),
                (hw, hd - c),
                (hw - c, hd),
                (-hw + c, hd),
                (-hw, hd - c),
                (-hw, -hd + c),
            ]
            for s in range(len(verts)):
                x0, z0 = verts[s]
                x1, z1 = verts[(s + 1) % len(verts)]
                mx, mz = (x0 + x1) / 2, (z0 + z1) / 2
                seg_len = round(math.hypot(x1 - x0, z1 - z0), 3)
                ry = round(-math.atan2(z1 - z0, x1 - x0), 4)
                if lvl == 0 and abs(mx) < 1.5 and mz > hd * 0.85:
                    # Split front glass edge to leave open doorway at x=0
                    panel_w = max(0.8, (seg_len - 3.0) / 2)
                    for sign in (-1, 1):
                        walls.append(
                            {
                                "id": f"l0_hex_front_{sign}",
                                "floor_level": 0,
                                "kind": "glass",
                                "position": {"x": round(sign * (1.5 + panel_w / 2), 2), "y": y, "z": round(mz, 2)},
                                "rotation": {"x": 0.0, "y": 0.0, "z": 0.0},
                                "size": [round(panel_w, 2), wh, 0.08],
                                "color": "#bcd7e6",
                                "pattern": "glass",
                            }
                        )
                    continue
                is_back = s == 0 and lvl == 0 and not info.get("has_rooftop")
                walls.append(
                    {
                        "id": f"l{lvl}_hex_{s}",
                        "floor_level": lvl,
                        "kind": "wall" if is_back else "glass",
                        "position": {"x": round(mx, 2), "y": y, "z": round(mz, 2)},
                        "rotation": {"x": 0.0, "y": ry, "z": 0.0},
                        "size": [seg_len, wh, 0.18 if is_back else 0.08],
                        "color": color if is_back else "#bcd7e6",
                        "pattern": pattern if is_back else "glass",
                    }
                )
        elif fp == "l_shape":
            # World-space L-shape contour matching buildSlabShape('l_shape'):
            # back-right notch is x in [nx, hw], z in [-hd, nz] where nz = +0.18*hd
            hw, hd = w / 2, d / 2
            nx = hw * 0.22
            nz = hd * 0.18
            back_w = nx - (-hw)
            back_cx = (-hw + nx) / 2
            if info.get("has_rooftop"):
                walls += [
                    {"id": f"l{lvl}_rail_back", "floor_level": lvl, "kind": "glass", "position": {"x": round(back_cx, 2), "y": y, "z": -hd}, "size": [round(back_w, 2), 1.1, 0.08], "color": "#bcd7e6", "pattern": "glass"},
                    {"id": f"l{lvl}_rail_left", "floor_level": lvl, "kind": "glass", "position": {"x": -hw, "y": y, "z": 0.0}, "size": [0.08, 1.1, d], "color": "#bcd7e6", "pattern": "glass"},
                    {"id": f"l{lvl}_rail_right_f", "floor_level": lvl, "kind": "glass", "position": {"x": hw, "y": y, "z": round((nz + hd) / 2, 2)}, "size": [0.08, 1.1, round(hd - nz, 2)], "color": "#bcd7e6", "pattern": "glass"},
                    {"id": f"l{lvl}_rail_notch_h", "floor_level": lvl, "kind": "glass", "position": {"x": round((nx + hw) / 2, 2), "y": y, "z": round(nz, 2)}, "size": [round(hw - nx, 2), 1.1, 0.08], "color": "#bcd7e6", "pattern": "glass"},
                    {"id": f"l{lvl}_rail_notch_v", "floor_level": lvl, "kind": "glass", "position": {"x": round(nx, 2), "y": y, "z": round((-hd + nz) / 2, 2)}, "size": [0.08, 1.1, round(nz - (-hd), 2)], "color": "#bcd7e6", "pattern": "glass"},
                    {"id": f"l{lvl}_rail_front", "floor_level": lvl, "kind": "glass", "position": {"x": 0.0, "y": y, "z": hd}, "size": [w, 1.1, 0.08], "color": "#bcd7e6", "pattern": "glass"},
                ]
            else:
                walls += [
                    {"id": f"l{lvl}_wall_back", "floor_level": lvl, "kind": "wall", "position": {"x": round(back_cx, 2), "y": y, "z": -hd - 0.1}, "size": [round(back_w, 2), wh, 0.22], "color": color, "pattern": pattern},
                    {"id": f"l{lvl}_wall_left", "floor_level": lvl, "kind": kind_side, "position": {"x": -hw - 0.1, "y": y, "z": 0.0}, "size": [0.16, wh, d], "color": "#bcd7e6" if kind_side == "glass" else color, "pattern": pattern},
                    {"id": f"l{lvl}_wall_right_f", "floor_level": lvl, "kind": "glass", "position": {"x": hw + 0.08, "y": y, "z": round((nz + hd) / 2, 2)}, "size": [0.1, wh, round(hd - nz, 2)], "color": "#bcd7e6", "pattern": "glass"},
                    {"id": f"l{lvl}_wall_notch_h", "floor_level": lvl, "kind": "glass", "position": {"x": round((nx + hw) / 2, 2), "y": y, "z": round(nz, 2)}, "size": [round(hw - nx, 2), wh, 0.1], "color": "#bcd7e6", "pattern": "glass"},
                    {"id": f"l{lvl}_wall_notch_v", "floor_level": lvl, "kind": "glass", "position": {"x": round(nx, 2), "y": y, "z": round((-hd + nz) / 2, 2)}, "size": [0.1, wh, round(nz - (-hd), 2)], "color": "#bcd7e6", "pattern": "glass"},
                ]
                if lvl == 0:
                    walls += [
                        {"id": "l0_front_l", "floor_level": 0, "kind": "glass", "position": {"x": -w / 4 - 0.85, "y": 0.0, "z": hd + 0.08}, "size": [max(1.2, w / 2 - 1.7), wh, 0.1], "color": "#bcd7e6", "pattern": "glass"},
                        {"id": "l0_front_r", "floor_level": 0, "kind": "glass", "position": {"x": w / 4 + 0.85, "y": 0.0, "z": hd + 0.08}, "size": [max(1.2, w / 2 - 1.7), wh, 0.1], "color": "#bcd7e6", "pattern": "glass"},
                    ]
                else:
                    walls.append(
                        {"id": f"l{lvl}_front_rail", "floor_level": lvl, "kind": "glass", "position": {"x": 0.0, "y": y, "z": hd}, "size": [w, 1.1, 0.08], "color": "#bcd7e6", "pattern": "glass"}
                    )
        elif fp == "u_shape_courtyard":
            # World-space U-shape courtyard: open notch at back-center x in [-nw, nw], z in [-hd, nz]
            hw, hd = w / 2, d / 2
            nw = hw * 0.36
            nz = -hd * 0.12
            wing_w = hw - nw
            if info.get("has_rooftop"):
                walls += [
                    {"id": f"l{lvl}_rail_back_l", "floor_level": lvl, "kind": "glass", "position": {"x": round((-hw - nw) / 2, 2), "y": y, "z": -hd}, "size": [round(wing_w, 2), 1.1, 0.08], "color": "#bcd7e6", "pattern": "glass"},
                    {"id": f"l{lvl}_rail_back_r", "floor_level": lvl, "kind": "glass", "position": {"x": round((hw + nw) / 2, 2), "y": y, "z": -hd}, "size": [round(wing_w, 2), 1.1, 0.08], "color": "#bcd7e6", "pattern": "glass"},
                    {"id": f"l{lvl}_rail_left", "floor_level": lvl, "kind": "glass", "position": {"x": -hw, "y": y, "z": 0.0}, "size": [0.08, 1.1, d], "color": "#bcd7e6", "pattern": "glass"},
                    {"id": f"l{lvl}_rail_right", "floor_level": lvl, "kind": "glass", "position": {"x": hw, "y": y, "z": 0.0}, "size": [0.08, 1.1, d], "color": "#bcd7e6", "pattern": "glass"},
                    {"id": f"l{lvl}_rail_front", "floor_level": lvl, "kind": "glass", "position": {"x": 0.0, "y": y, "z": hd}, "size": [w, 1.1, 0.08], "color": "#bcd7e6", "pattern": "glass"},
                ]
            else:
                walls += [
                    {"id": f"l{lvl}_wall_back_l", "floor_level": lvl, "kind": "wall", "position": {"x": round((-hw - nw) / 2, 2), "y": y, "z": -hd - 0.1}, "size": [round(wing_w, 2), wh, 0.22], "color": color, "pattern": pattern},
                    {"id": f"l{lvl}_wall_back_r", "floor_level": lvl, "kind": "wall", "position": {"x": round((hw + nw) / 2, 2), "y": y, "z": -hd - 0.1}, "size": [round(wing_w, 2), wh, 0.22], "color": color, "pattern": pattern},
                    {"id": f"l{lvl}_wall_court_h", "floor_level": lvl, "kind": "glass", "position": {"x": 0.0, "y": y, "z": round(nz, 2)}, "size": [round(nw * 2, 2), wh, 0.09], "color": "#bcd7e6", "pattern": "glass"},
                    {"id": f"l{lvl}_wall_court_l", "floor_level": lvl, "kind": "glass", "position": {"x": round(-nw, 2), "y": y, "z": round((-hd + nz) / 2, 2)}, "size": [0.09, wh, round(nz - (-hd), 2)], "color": "#bcd7e6", "pattern": "glass"},
                    {"id": f"l{lvl}_wall_court_r", "floor_level": lvl, "kind": "glass", "position": {"x": round(nw, 2), "y": y, "z": round((-hd + nz) / 2, 2)}, "size": [0.09, wh, round(nz - (-hd), 2)], "color": "#bcd7e6", "pattern": "glass"},
                    {"id": f"l{lvl}_wall_left", "floor_level": lvl, "kind": kind_side, "position": {"x": -hw - 0.1, "y": y, "z": 0.0}, "size": [0.16, wh, d], "color": "#bcd7e6" if kind_side == "glass" else color, "pattern": pattern},
                    {"id": f"l{lvl}_wall_right", "floor_level": lvl, "kind": kind_side, "position": {"x": hw + 0.1, "y": y, "z": 0.0}, "size": [0.16, wh, d], "color": "#bcd7e6" if kind_side == "glass" else color, "pattern": pattern},
                ]
                if lvl == 0:
                    walls += [
                        {"id": "l0_front_l", "floor_level": 0, "kind": "glass", "position": {"x": -w / 4 - 0.85, "y": 0.0, "z": hd + 0.08}, "size": [max(1.2, w / 2 - 1.7), wh, 0.1], "color": "#bcd7e6", "pattern": "glass"},
                        {"id": "l0_front_r", "floor_level": 0, "kind": "glass", "position": {"x": w / 4 + 0.85, "y": 0.0, "z": hd + 0.08}, "size": [max(1.2, w / 2 - 1.7), wh, 0.1], "color": "#bcd7e6", "pattern": "glass"},
                    ]
                else:
                    walls.append(
                        {"id": f"l{lvl}_front_rail", "floor_level": lvl, "kind": "glass", "position": {"x": 0.0, "y": y, "z": hd}, "size": [w, 1.1, 0.08], "color": "#bcd7e6", "pattern": "glass"}
                    )
        elif info.get("has_rooftop"):
            # Open-air rooftop glass balustrades on all 4 edges
            walls += [
                {"id": f"l{lvl}_rail_back", "floor_level": lvl, "kind": "glass", "position": {"x": 0.0, "y": y, "z": -d / 2}, "size": [w, 1.1, 0.08], "color": "#bcd7e6", "pattern": "glass"},
                {"id": f"l{lvl}_rail_left", "floor_level": lvl, "kind": "glass", "position": {"x": -w / 2, "y": y, "z": 0.0}, "size": [0.08, 1.1, d], "color": "#bcd7e6", "pattern": "glass"},
                {"id": f"l{lvl}_rail_right", "floor_level": lvl, "kind": "glass", "position": {"x": w / 2, "y": y, "z": 0.0}, "size": [0.08, 1.1, d], "color": "#bcd7e6", "pattern": "glass"},
                {"id": f"l{lvl}_rail_front", "floor_level": lvl, "kind": "glass", "position": {"x": 0.0, "y": y, "z": d / 2}, "size": [w, 1.1, 0.08], "color": "#bcd7e6", "pattern": "glass"},
            ]
        else:
            walls += [
                {"id": f"l{lvl}_wall_back", "floor_level": lvl, "kind": "wall", "position": {"x": 0.0, "y": y, "z": -d / 2 - 0.1}, "size": [w, wh, 0.22], "color": color, "pattern": pattern},
                {"id": f"l{lvl}_wall_left", "floor_level": lvl, "kind": kind_side, "position": {"x": -w / 2 - 0.1, "y": y, "z": 0.0}, "size": [0.16, wh, d], "color": "#bcd7e6" if kind_side == "glass" else color, "pattern": pattern},
                {"id": f"l{lvl}_wall_right", "floor_level": lvl, "kind": kind_side, "position": {"x": w / 2 + 0.1, "y": y, "z": 0.0}, "size": [0.16, wh, d], "color": "#bcd7e6" if kind_side == "glass" else color, "pattern": pattern},
            ]
            if lvl == 0:
                # Front glass curtain wall with wide open doorway gap at x=0
                walls += [
                    {"id": "l0_front_l", "floor_level": 0, "kind": "glass", "position": {"x": -w / 4 - 0.85, "y": 0.0, "z": d / 2 + 0.08}, "size": [max(1.2, w / 2 - 1.7), wh, 0.1], "color": "#bcd7e6", "pattern": "glass"},
                    {"id": "l0_front_r", "floor_level": 0, "kind": "glass", "position": {"x": w / 4 + 0.85, "y": 0.0, "z": d / 2 + 0.08}, "size": [max(1.2, w / 2 - 1.7), wh, 0.1], "color": "#bcd7e6", "pattern": "glass"},
                ]
            else:
                walls.append(
                    {"id": f"l{lvl}_front_rail", "floor_level": lvl, "kind": "glass", "position": {"x": 0.0, "y": y, "z": d / 2}, "size": [w, 1.1, 0.08], "color": "#bcd7e6", "pattern": "glass"}
                )

        # Architectural structural columns supporting upper levels (aligned to slab shape)
        if lvl > 0:
            col_pts = [(-w / 2 + 0.4, -d / 2 + 0.4), (-w / 2 + 0.4, d / 2 - 0.4), (w / 2 - 0.4, d / 2 - 0.4)]
            if fp == "curved_atrium":
                col_pts = [
                    (-w * 0.34, -d * 0.34),
                    (w * 0.34, -d * 0.34),
                    (-w * 0.34, d * 0.34),
                    (w * 0.34, d * 0.34),
                ]
            elif fp == "hex_island":
                col_pts = [
                    (-w * 0.3, -d * 0.4),
                    (w * 0.3, -d * 0.4),
                    (-w * 0.3, d * 0.4),
                    (w * 0.3, d * 0.4),
                ]
            elif fp == "l_shape":
                col_pts.append((w * 0.11 - 0.4, -d / 2 + 0.4))
            else:
                col_pts.append((w / 2 - 0.4, -d / 2 + 0.4))
            for cx, cz in col_pts:
                walls.append(
                    {"id": f"l{lvl}_col_{cx:.0f}_{cz:.0f}", "floor_level": lvl, "kind": "column", "position": {"x": cx, "y": y - FLOOR_HEIGHT, "z": cz}, "size": [0.34, FLOOR_HEIGHT, 0.34], "color": "#20242b", "pattern": "metal"}
                )
            # Subtle glowing brass/LED fascia trim around upper floor slab
            fascia_w = w * 0.58 if fp in ("curved_atrium", "hex_island") else w
            walls.append(
                {"id": f"l{lvl}_fascia_front", "floor_level": lvl, "kind": "trim", "position": {"x": 0.0, "y": y - 0.06, "z": d / 2 + 0.04}, "size": [round(fascia_w, 2), 0.1, 0.08], "color": accent, "pattern": "emissive"}
            )
    return walls


def template_catalog() -> List[Dict[str, Any]]:
    """Lightweight list for the gallery (no scene graphs)."""
    return [
        {
            "id": t["id"],
            "name": t["name"],
            "category": t["category"],
            "vibe": t["vibe"],
            "description": t["description"],
            "footprint": _footprint_for_template(t),
            "zones": t["zones"],
            "defaults": t["defaults"],
            "lighting": t["lighting"],
            "palette": t["palette"],
            "bar": t["bar"],
            "club": t["club"],
        }
        for t in TEMPLATE_LIBRARY
    ]
