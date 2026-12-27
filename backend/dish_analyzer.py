"""
dish_analyzer.py — offline "understand the photo" stage.

Takes an uploaded food photo and returns a serialisable analysis payload that the
frontend detection popup renders:

* every food component that was actually found (name, type, sampled colour,
  confidence, count, normalised bounding boxes),
* the serving surface that was detected (plate / board / slate / bowl / none)
  together with the sampled surface colour,
* a knowledge-based list of *suggested* tableware (spoon / fork / ...),
* the full "additional items" catalogue + serving-surface options for the UI.

It also exposes a name resolver used at compose time so items the user types into
the "what did we miss?" textbox are resolved against the library first and fall
back to subject knowledge (e.g. "paneer tikka" -> dairy slab) when unknown.

Everything here is deterministic / offline — no network calls, no API keys.
"""

from __future__ import annotations

import io
import re
import time
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageOps

import dish_library as lib

try:
    import food_vision as fv
except Exception:  # pragma: no cover - vision is optional
    fv = None

try:
    import media_processor as mp
except Exception:  # pragma: no cover - media_processor is a hard backend dep
    mp = None


# ---------------------------------------------------------------------------
# Subject knowledge: free-text name -> nutrition type
# ---------------------------------------------------------------------------

# Savoury "main" types. These are the readings most likely to be hallucinated onto a
# dessert/bread crop, so they are only trusted when the evidence is strong.
_SAVOURY_TYPES = {"meat", "seafood", "noodle"}

# "ice cream" is the classic false positive on any layered/glassy dessert or drink. When
# one of these specific layered variants is anywhere close, it wins instead — so the
# result keeps the real name/variant rather than collapsing to a generic scoop.
_ICE_CREAM_KEYS = {"ice_cream", "gelato", "sorbet", "sundae"}
_LAYERED_VARIANT_KEYS = {"layered_dessert", "tiramisu", "layered_drink", "parfait", "trifle", "mousse", "panna_cotta"}


_TYPE_HINTS: List[Tuple[Tuple[str, ...], str]] = [
    (("chicken", "beef", "steak", "pork", "lamb", "mutton", "bacon", "ham", "sausage",
      "meat", "kebab", "tikka", "nugget", "wing", "rib", "pepperoni", "salami",
      "meatball", "schnitzel", "brisket", "pastrami", "chorizo", "prosciutto"), "meat"),
    (("fish", "salmon", "tuna", "shrimp", "prawn", "crab", "lobster", "calamari",
      "squid", "octopus", "oyster", "clam", "mussel", "scallop", "cod", "seafood"), "seafood"),
    (("rice", "pilaf", "biryani", "risotto", "paella", "sushi", "congee"), "rice"),
    (("noodle", "pasta", "spaghetti", "ramen", "udon", "soba", "linguine",
      "fettuccine", "macaroni", "vermicelli", "penne", "lasagna", "ravioli"), "noodle"),
    (("bread", "bun", "toast", "baguette", "bagel", "croissant", "naan", "pita",
      "tortilla", "focaccia", "brioche", "sourdough", "roll"), "bread"),
    (("cheese", "butter", "yogurt", "yoghurt", "cream", "paneer", "mozzarella",
      "feta", "ricotta", "mascarpone"), "dairy"),
    (("egg", "omelette", "omelet", "frittata", "scramble"), "egg"),
    (("fries", "fry", "potato", "pommes", "wedge", "chip", "hashbrown", "gnocchi",
      "starch", "quinoa", "couscous"), "starch"),
    (("cake", "cookie", "brownie", "donut", "doughnut", "pastry", "pie", "tart",
      "pudding", "ice cream", "gelato", "mousse", "cheesecake", "waffle", "pancake",
      "macaron", "cupcake", "sorbet", "biscuit", "ganache", "banana bread",
      "coffee cake", "teacake"), "dessert"),
    (("apple", "banana", "orange", "berry", "strawberry", "blueberry", "grape",
      "mango", "pineapple", "melon", "peach", "pear", "kiwi", "lemon", "lime",
      "fruit", "cherry", "avocado"), "fruit"),
    (("lettuce", "salad", "tomato", "pepper", "broccoli", "cucumber", "onion",
      "carrot", "spinach", "kale", "cabbage", "mushroom", "zucchini", "eggplant",
      "courgette", "corn", "pea", "bean", "olive", "asparagus", "veg", "vegetable",
      "potato", "cauliflower", "beet"), "veg"),
    (("mint", "basil", "parsley", "cilantro", "coriander", "rosemary", "thyme",
      "herb", "garnish", "dill", "chive", "oregano"), "herb"),
    (("sauce", "ketchup", "mayo", "mayonnaise", "mustard", "gravy", "dressing",
      "salsa", "dip", "chutney", "aioli", "pesto", "syrup", "jam", "honey",
      "relish", "tahini", "hummus", "raita"), "sauce"),
    (("juice", "coffee", "tea", "soda", "cola", "water", "smoothie", "shake",
      "milkshake", "drink", "wine", "beer", "lemonade", "cider", "latte",
      "cappuccino", "espresso", "americano", "macchiato", "mocha", "flat white",
      "cold brew", "matcha"), "drink"),
    (("soup", "broth", "stew", "bisque", "chowder", "curry", "dal", "daal",
      "chili", "chilli", "chowder", "porridge", "oatmeal", "gumbo"), "starch"),
]

_TYPE_FALLBACK_COLOR: Dict[str, Tuple[float, float, float]] = {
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
    "herb": (0.30, 0.60, 0.28),
    "sauce": (0.55, 0.22, 0.16),
    "drink": (0.60, 0.72, 0.55),
    "condiment": (0.78, 0.32, 0.18),
    "unknown": (0.72, 0.52, 0.34),
}

# container-type / sampled-surface-colour -> serving surface key
_SURFACE_FROM_PLATE_COLOR = {
    "white": "plate",
    "slate": "slate",
    "wood": "board",
}


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", (text or "").lower()).strip("_") or "food"


def infer_type_from_name(name: str) -> Optional[str]:
    """Best-effort nutrition type for a free-text item name (offline knowledge)."""
    n = f" {(name or '').lower()} "
    for words, type_key in _TYPE_HINTS:
        for w in words:
            if f" {w}" in n or w in n:
                return type_key
    return None


def infer_food_from_name(name: str) -> Optional[Dict[str, Any]]:
    """
    Resolve a free-text food name -> catalogue entry, else a knowledge-based stub.

    Returns ``{name, key, label, type, color, source}`` or ``None`` for empty input.
    ``name`` is the user's *exact* typed text (so "Veg Sandwich" stays "Veg Sandwich"
    while ``key``/geometry resolve to the generic ``sandwich`` recipe), and ``label``
    is the human-friendly display name (the typed text for unknown items).
    """
    name = (name or "").strip()
    if not name:
        return None

    hit = lib.resolve_food(name)
    if hit is not None:
        key, meta = hit
        return {
            "name": name,
            "key": key,
            "label": meta["label"],
            "type": meta["type"],
            "color": [round(c * 255) for c in meta["color"]],
            "source": "library",
        }

    type_key = infer_type_from_name(name) or "unknown"
    col = _TYPE_FALLBACK_COLOR.get(type_key, _TYPE_FALLBACK_COLOR["unknown"])
    return {
        "name": name,
        "key": _slug(name),
        "label": name.title(),
        "type": type_key,
        "color": [round(c * 255) for c in col],
        "source": "knowledge",
    }


def resolve_requested_names(names: List[str]) -> List[Dict[str, Any]]:
    """Turn a list of user-typed names into food entries (library-first fallback)."""
    out: List[Dict[str, Any]] = []
    seen = set()
    for raw in names or []:
        info = infer_food_from_name(str(raw))
        if not info:
            continue
        sig = info["key"]
        if sig in seen:
            continue
        seen.add(sig)
        out.append(info)
    return out


# ---------------------------------------------------------------------------
# Colour / type helpers
# ---------------------------------------------------------------------------


def _kmeans_palette(pix: "np.ndarray", k: int = 5, iters: int = 8) -> List[Tuple[float, float, float]]:
    """
    Tiny k-means over sampled RGB pixels -> up to ``k`` dominant tones.

    Pure numpy (no sklearn / PIL quantize dependency) so it is available wherever the
    rest of the offline vision stack is. Starts from luminance-spread seeds so the
    tones are separated across the light / dark range of the region.
    """
    n = int(len(pix))
    if n == 0:
        return []
    k = max(2, min(int(k), n))
    lum = pix @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
    order = np.argsort(lum)
    seeds = np.linspace(0, n - 1, k).astype(np.int64)
    centers = pix[order[seeds]].astype(np.float32).copy()
    for _ in range(max(1, int(iters))):
        d = ((pix[:, None, :] - centers[None, :, :]) ** 2).sum(axis=2)
        lab = d.argmin(axis=1)
        for j in range(k):
            m = lab == j
            if bool(np.any(m)):
                centers[j] = pix[m].mean(axis=0)
    return [tuple(float(v) for v in c) for c in centers]


def _region_palette(
    rgb: "np.ndarray",
    mask: Any = None,
    bbox: Optional[List[float]] = None,
    k: int = 5,
) -> List[List[int]]:
    """
    Dominant-colour *palette* of one region (NOT a single flat average RGB).

    Uses the region's own segmentation mask when present so the palette describes
    *that* item rather than the whole photo. Falls back to the normalised bounding
    box, then to the whole frame. Returns up to ``k`` RGB triples ordered dark -> light
    (so downstream code can build a crust-edge -> lighter-interior gradient).
    """
    try:
        H, W = rgb.shape[:2]
        pix = None
        if mask is not None and bool(np.any(mask)):
            pix = rgb[mask]
        else:
            x0 = y0 = 0
            x1, y1 = W, H
            if bbox and len(bbox) == 4:
                x0 = max(0, min(W - 1, int(round(float(bbox[0]) * W))))
                y0 = max(0, min(H - 1, int(round(float(bbox[1]) * H))))
                x1 = max(x0 + 1, min(W, int(round(float(bbox[2]) * W))))
                y1 = max(y0 + 1, min(H, int(round(float(bbox[3]) * H))))
            reg = rgb[y0:y1, x0:x1].reshape(-1, 3)
            pix = reg if reg.size else rgb.reshape(-1, 3)
        if pix is None or len(pix) == 0:
            return []
        pix = np.asarray(pix, dtype=np.float32)
        if len(pix) > 4000:
            idx = np.linspace(0, len(pix) - 1, 4000).astype(np.int64)
            pix = pix[idx]
        tones = _kmeans_palette(pix, k)
        out = [[int(round(float(v))) for v in t] for t in tones]
        out.sort(key=lambda c: 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2])
        # de-duplicate near-identical tones so the palette carries real variation only
        dedup: List[List[int]] = []
        for c in out:
            if not dedup or max(abs(c[i] - dedup[-1][i]) for i in range(3)) > 4:
                dedup.append(c)
        return dedup
    except Exception:
        return []


def _guess_type_from_color(rgb: Tuple[int, int, int]) -> str:
    r, g, b = (float(v) for v in rgb)
    if g > r * 1.06 and g > b * 1.06:
        return "veg"
    if r > 150 and g > 150 and b > 150 and abs(r - g) < 40 and abs(g - b) < 40:
        return "starch"
    if r > g > b and r > 120:
        return "meat"
    return "unknown"


def _component_type(comp: Dict[str, Any]) -> str:
    counts = {
        "meat": int(np.sum(comp["meat_mask"])),
        "veg": int(np.sum(comp["veg_mask"])),
        "herb": int(np.sum(comp["herb_mask"])),
        "sauce": int(np.sum(comp["sauce_mask"])),
    }
    best_type = max(counts, key=counts.get)
    if counts[best_type] <= 0:
        return _guess_type_from_color(tuple(int(x) for x in comp["rgb"]))
    return best_type


_HOT_DRINK_KEYS = {"coffee", "cappuccino", "black_coffee", "latte", "tea"}
_COLD_DRINK_KEYS = {"soda", "juice", "smoothie", "water", "beer"}


def _suggest_extras(types: List[str], serving: str, keys: Optional[List[str]] = None) -> List[Dict[str, Any]]:
    """Knowledge-based tableware suggestions for the detected dish."""
    tset = set(types)
    kset = set(keys or [])
    ex: Dict[str, int] = {}

    def add(key: str, count: int = 1) -> None:
        ex[key] = max(ex.get(key, 0), count)

    hot = kset & _HOT_DRINK_KEYS
    cold = kset & _COLD_DRINK_KEYS

    # A hot coffee/tea is served on a saucer (the "sub-plate", modelled as part of the
    # drink recipe) with a stirring spoon — never a drinking straw. A cold drink gets a
    # glass and, where appropriate, a straw.
    if hot:
        add("spoon")
    if cold:
        add("glass")
        add("straw")
    elif "drink" in tset and not hot:
        add("glass")

    if "dessert" in tset:
        add("spoon")
        add("fork")
    if "starch" in tset and ("soup" in tset or "noodle" in tset):
        add("spoon")
    if "meat" in tset or "seafood" in tset:
        add("fork")
        add("knife")
    elif "noodle" in tset:
        add("fork")
    elif "rice" in tset or "starch" in tset:
        add("spoon")

    add("napkin")
    if serving == "board":
        add("knife")

    return [{"key": k, "count": c} for k, c in ex.items() if k in lib.ADDITIONAL_BY_KEY]


# ---------------------------------------------------------------------------
# Local vision (offline CLIP zero-shot, ImageNet fallback)
# ---------------------------------------------------------------------------


def _vision_ready() -> bool:
    """True when a local ONNX vision model is loaded and usable."""
    if fv is None:
        return False
    try:
        return bool(fv.available())
    except Exception:
        return False


def _pad_bbox(bbox: List[float], pad: float = 0.14) -> List[float]:
    """Grow a normalised bbox slightly so a crop keeps some plate context."""
    x0, y0, x1, y1 = bbox
    w, h = x1 - x0, y1 - y0
    return [
        max(0.0, x0 - w * pad),
        max(0.0, y0 - h * pad),
        min(1.0, x1 + w * pad),
        min(1.0, y1 + h * pad),
    ]


def _vision_pick_food(rgb: np.ndarray, bbox: List[float], min_prob: float = 0.05) -> Optional[Dict[str, Any]]:
    """Zero-shot (CLIP) classification of one food region, or ``None``."""
    if fv is None:
        return None
    try:
        ranked = fv.zero_shot(rgb, topk=6, kind="food", bbox=_pad_bbox(bbox))
    except Exception:
        return None
    if not ranked:
        return None
    top = ranked[0]
    if not top.get("key") or float(top.get("prob", 0.0)) < min_prob:
        return None
    # A savoury main must win *clearly* to be trusted on a single small crop. When a
    # non-savoury reading sits within the model's noise margin, prefer it — this is what
    # stops a brown coffee cake / banana bread being labelled "salmon" or "grilled meat".
    if top.get("type") in _SAVOURY_TYPES:
        top_p = float(top.get("prob", 0.0))
        for alt in ranked[1:]:
            if alt.get("key") and alt.get("type") not in _SAVOURY_TYPES:
                if float(alt.get("prob", 0.0)) >= top_p * 0.55:
                    top = alt
                    break
    # "ice cream" is the single biggest false positive on a *layered* glass dessert/drink
    # (a tiramisu goblet, a parfait, a layered latte all read as a scoop of ice cream). A
    # layered/assembled-in-glass reading only has to be close to take the win, and it also
    # keeps the specific variant name (tiramisu / layered_dessert / layered_drink) instead
    # of collapsing it to the generic base word.
    if top.get("key") in _ICE_CREAM_KEYS:
        top_p = float(top.get("prob", 0.0))
        for alt in ranked[1:]:
            if alt.get("key") in _LAYERED_VARIANT_KEYS and float(alt.get("prob", 0.0)) >= top_p * 0.45:
                top = alt
                break
    return {
        "key": top["key"],
        "label": top["label"],
        "type": top.get("type"),
        "conf": min(0.97, 0.50 + float(top["prob"])),
        "source": "clip",
    }


def _imagenet_pick_food(rgb: np.ndarray, bbox: List[float], min_prob: float = 0.06) -> Optional[Dict[str, Any]]:
    """ImageNet fallback classification of one food region, or ``None``."""
    if fv is None:
        return None
    try:
        crop = fv._crop_norm(rgb, bbox)
        mapped = [
            e
            for e in fv.map_classification(fv.classify_rgb(crop, topk=5), min_prob=min_prob)
            if e.get("kind") == "food" and e.get("key")
        ]
    except Exception:
        return None
    if not mapped:
        return None
    top = mapped[0]
    return {
        "key": top["key"],
        "label": top["label"],
        "type": top.get("type"),
        "conf": min(0.9, 0.45 + float(top.get("prob", 0.0))),
        "source": "vision",
    }


# ---------------------------------------------------------------------------
# Companion drinks
# ---------------------------------------------------------------------------
#
# A mug / glass beside the plate is routinely missed: the container segmentation only
# returns components *inside* the serving piece, and the whole-image pass then filters
# the drink out because the main dish dominates the CLIP distribution. So the drink
# vocabulary is matched on its own, over a handful of crops that cover where a
# companion drink actually sits (the sides of the frame), and accepted only when the
# best crop is both confident AND away from the main dish (so an orange curry can never
# be re-labelled a "juice").

_DRINK_KEYS = (
    "coffee", "cappuccino", "black_coffee", "latte", "tea", "soda", "juice",
    "smoothie", "water", "wine", "beer",
)

# Candidate crops for a companion drink, biased to the sides where a mug/glass sits.
_DRINK_REGIONS: List[List[float]] = [
    [0.00, 0.00, 0.40, 0.62],
    [0.60, 0.00, 1.00, 0.62],
    [0.00, 0.24, 0.34, 1.00],
    [0.66, 0.24, 1.00, 1.00],
    [0.06, 0.04, 0.94, 0.72],
    [0.00, 0.00, 1.00, 1.00],
]

_DRINK_MIN_PROB = 0.55


def _bbox_overlap(a: List[float], b: List[float]) -> float:
    """Intersection-over-smaller-area of two normalised bboxes (0..1)."""
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    area_a = max(1e-6, (a[2] - a[0]) * (a[3] - a[1]))
    area_b = max(1e-6, (b[2] - b[0]) * (b[3] - b[1]))
    return inter / min(area_a, area_b)


def _companion_drink(
    rgb: np.ndarray,
    detections: List[Dict[str, Any]],
) -> Optional[Dict[str, Any]]:
    """
    Find a companion drink (mug / glass) that the segmentation missed, or ``None``.

    Each candidate crop is matched against the drink vocabulary only; the most
    confident crop wins. A crop that mostly overlaps the largest detected dish is
    rejected, so the main food can never be re-labelled as a drink.
    """
    if fv is None:
        return None
    main = max(detections, key=lambda d: d.get("area", 0), default=None)
    main_box = main.get("bbox") if main else None

    best: Optional[Dict[str, Any]] = None
    best_box: Optional[List[float]] = None
    best_prob = 0.0
    for box in _DRINK_REGIONS:
        if main_box and _bbox_overlap(box, main_box) > 0.6:
            continue
        try:
            ranked = fv.zero_shot(rgb, topk=1, kind="food", bbox=box, keys=_DRINK_KEYS)
        except Exception:
            continue
        if not ranked:
            continue
        top = ranked[0]
        prob = float(top.get("prob", 0.0))
        if not top.get("key") or prob <= best_prob:
            continue
        best, best_box, best_prob = top, box, prob

    if best is None or best_box is None or best_prob < _DRINK_MIN_PROB:
        return None
    H, W = rgb.shape[:2]
    y0 = max(0, min(H - 1, int(best_box[1] * H)))
    y1 = max(y0 + 1, min(H, int(best_box[3] * H)))
    x0 = max(0, min(W - 1, int(best_box[0] * W)))
    x1 = max(x0 + 1, min(W, int(best_box[2] * W)))
    region = rgb[y0:y1, x0:x1]
    color = [int(v) for v in np.mean(region.reshape(-1, 3), axis=0)] if region.size else [160, 140, 120]
    return {
        "key": best["key"],
        "label": best["label"],
        "type": best.get("type") or "drink",
        "color": color,
        "palette": _region_palette(rgb, bbox=best_box),
        "confidence": min(0.95, 0.5 + best_prob * 0.5),
        "area": max(1, int((x1 - x0) * (y1 - y0) * 0.35)),
        "bbox": best_box,
        "source": "clip",
    }


# ---------------------------------------------------------------------------
# Main analysis entry point
# ---------------------------------------------------------------------------

def analyze_food_image(image_bytes: bytes, filename: str = "food.jpg") -> Dict[str, Any]:
    """
    Analyse an uploaded food photo and return the detection payload for the UI.

    Raises ``ValueError`` for an unreadable image, ``RuntimeError`` when the
    segmentation stack is unavailable.
    """
    t0 = time.time()
    if mp is None:
        raise RuntimeError("image analysis backend is unavailable")

    try:
        img = Image.open(io.BytesIO(image_bytes))
        img.load()
    except Exception as exc:
        raise ValueError(f"could not read image: {exc}")

    img = ImageOps.exif_transpose(img)
    rgb = np.array(img.convert("RGB"))
    H, W = rgb.shape[:2]

    depth = mp.AIDepthEstimator.estimate_depth(rgb)
    seg = mp.segment_and_detect_container(img, depth)

    total_area = max(1, int(np.sum(seg.get("overall_mask", np.ones((1, 1))))))
    vision_ok = _vision_ready()

    # --- classify each detected component (local vision first, then heuristics) ---
    raw_detections: List[Dict[str, Any]] = []
    for comp in seg.get("food_components", []):
        mask = comp.get("mask")
        if mask is None or not np.any(mask):
            continue
        ys, xs = np.where(mask)
        if len(xs) == 0:
            continue
        bbox = [
            round(float(xs.min()) / W, 3),
            round(float(ys.min()) / H, 3),
            round(float(xs.max()) / W, 3),
            round(float(ys.max()) / H, 3),
        ]
        sampled = [int(v) for v in comp["rgb"]]
        # Real multi-tone palette for THIS region (dark -> light) so the composer can
        # paint gradients / mottling / edge variation instead of one flat colour.
        palette = _region_palette(rgb, mask=mask, bbox=bbox)

        pick: Optional[Dict[str, Any]] = None
        if vision_ok:
            pick = _vision_pick_food(rgb, bbox) or _imagenet_pick_food(rgb, bbox)
        if pick is None:
            type_key = _component_type(comp)
            key, meta, conf = lib.classify_component(type_key, tuple(sampled))
            pick = {
                "key": key,
                "label": meta["label"],
                "type": meta["type"],
                "conf": float(conf),
                "source": "heuristic",
            }

        raw_detections.append({
            "key": pick["key"],
            "label": pick["label"],
            "type": pick.get("type") or "unknown",
            "color": sampled,
            "palette": palette,
            "confidence": float(pick["conf"]),
            "area": int(comp["area"]),
            "bbox": bbox,
            "source": pick["source"],
        })

    # --- whole-image zero-shot pass: catch items the segmentation split or missed ---
    if vision_ok:
        try:
            whole = fv.zero_shot(rgb, topk=6, kind="food")
        except Exception:
            whole = []
        if whole:
            top_p = float(whole[0].get("prob", 0.0))
            thr = max(0.08, top_p * 0.45)
            existing = {d["key"] for d in raw_detections}
            existing_types = {d.get("type") for d in raw_detections}
            mean_rgb = [int(v) for v in np.mean(rgb.reshape(-1, 3), axis=0)]
            # A weak whole-image guess must not invent a savoury main (salmon/steak/
            # chicken) on a table that clearly has none — this was the "the coffee cake
            # came back as salmon" failure.
            #
            # It must ALSO never invent a *second* item of a category the segmentation
            # already found. That was the root cause of the stray semi-transparent coffee
            # cup that spawned on top of the real cappuccino: the whole-image pass proposed
            # an extra "latte" (a translucent glassware recipe) while the segmentation had
            # already found the drinks. The pass may only fill genuine GAPS — never
            # duplicate an existing category.
            added = 0
            for w in whole:
                if added >= 2:
                    break
                if not w.get("key") or w["key"] in existing:
                    continue
                if float(w.get("prob", 0.0)) < thr:
                    continue
                wtype = w.get("type") or "unknown"
                # already have an item of this category (e.g. a drink)? then this is a
                # duplicate reading, not a new item — skip it.
                if wtype in existing_types:
                    continue
                if wtype in _SAVOURY_TYPES:
                    continue
                raw_detections.append({
                    "key": w["key"],
                    "label": w["label"],
                    "type": wtype,
                    "color": mean_rgb,
                    "palette": _region_palette(rgb, bbox=[0.05, 0.05, 0.95, 0.95]),
                    "confidence": min(0.97, 0.50 + float(w["prob"])),
                    "area": max(1, int(total_area * 0.12)),
                    "bbox": [0.05, 0.05, 0.95, 0.95],
                    "source": "clip",
                })
                existing.add(w["key"])
                existing_types.add(wtype)
                added += 1

    # --- dedicated companion-drink pass ---
    # A coffee mug / glass beside the plate is missed by the container segmentation and
    # filtered out of the whole-image pass (the main dish dominates CLIP). Match the
    # drink vocabulary on its own so a visible companion drink is never dropped.
    if vision_ok and not any(str(d.get("type")) == "drink" for d in raw_detections):
        companion = _companion_drink(rgb, raw_detections)
        if companion:
            raw_detections.append(companion)

    # --- merge duplicate catalogue matches into one entry with a count ---
    merged: Dict[str, Dict[str, Any]] = {}
    for det in raw_detections:
        k = det["key"]
        if k in merged:
            m = merged[k]
            prev = m["area"]
            m["count"] += 1
            m["area"] += det["area"]
            m["confidence"] = max(m["confidence"], det["confidence"])
            # Keep the palette of the larger instance — it describes the item best.
            if det["area"] > prev and det.get("palette"):
                m["palette"] = det["palette"]
            for i in range(3):
                m["color"][i] = round(
                    (m["color"][i] * prev + det["color"][i] * det["area"]) / max(1, prev + det["area"])
                )
            m["bboxes"].append(det["bbox"])
        else:
            d = dict(det)
            d["count"] = 1
            d["bboxes"] = [det["bbox"]]
            merged[k] = d

    detected = sorted(merged.values(), key=lambda x: x["area"], reverse=True)
    detected_payload: List[Dict[str, Any]] = []
    for d in detected:
        detected_payload.append({
            "key": d["key"],
            "name": d["label"],
            "label": d["label"],
            "type": d["type"],
            "color": d["color"],
            "palette": d.get("palette") or [],
            "confidence": round(d["confidence"], 3),
            "count": d["count"],
            "area_pct": round(d["area"] / total_area * 100.0, 1),
            "bboxes": d["bboxes"],
            "source": d.get("source", "heuristic"),
        })

    # --- serving surface ---
    is_container = bool(seg.get("is_container"))
    plate_color = seg.get("detected_plate_color", "white")
    if is_container:
        serving = _SURFACE_FROM_PLATE_COLOR.get(plate_color, "plate")
        surface_conf = 0.85
    else:
        serving = lib.DEFAULT_SERVING
        surface_conf = 0.35
    plate_rgb = seg.get("detected_plate_rgb")
    serving_color = [int(v) for v in (plate_rgb if plate_rgb is not None else [236, 232, 225])]
    # Multi-tone palette for the serving surface too (warm off-white family). Ceramic
    # painting keeps a realistic off-white no matter what the photo's plate looks like.
    serving_palette = _region_palette(rgb, mask=seg.get("plate_mask"))
    if len(serving_palette) < 2:
        serving_palette = [serving_color]

    types = [d["type"] for d in detected_payload]
    keys = [d["key"] for d in detected_payload]
    suggestions = _suggest_extras(types, serving, keys)

    # --- persist a compressed preview of the analysed photo for the UI ---
    image_url: Optional[str] = None
    dimensions: Optional[List[int]] = None
    try:
        opt = mp.optimize_image(image_bytes, filename)
        image_url = opt.get("url")
        dimensions = opt.get("dimensions")
    except Exception:
        pass

    elapsed = round(time.time() - t0, 2)
    detector = "heuristic"
    if vision_ok and fv is not None:
        try:
            detector = "clip" if fv.clip_available() else "imagenet"
        except Exception:
            detector = "imagenet"
    return {
        "image_url": image_url,
        "source_image": image_url,
        "dimensions": dimensions,
        "serving": {
            "key": serving,
            "label": lib.SERVING_SURFACES[serving]["label"],
            "color": serving_color,
            "palette": serving_palette,
            "detected": is_container,
            "confidence": surface_conf,
            "plate_color": plate_color,
        },
        # Hint for the compose stage / UI: the bottom wooden base is on by default and is
        # auto-sized at compose time to support the plate *and* every item around it.
        "wooden_base": {
            "enabled": True,
            "label": "Wooden Base",
            "color": [int(round(c * 255)) for c in lib.BASE_WOOD_COLOR],
            "roughness": lib.BASE_WOOD_ROUGHNESS,
            "note": "Auto-sized at compose time to fit every item.",
        },
        "detected": detected_payload,
        "suggested_extras": suggestions,
        "serving_surfaces": lib.serving_surface_payload(),
        "serving_palette": lib.serving_palette_payload(),
        "additional_items": lib.additional_items_payload(),
        "vision": {
            "available": vision_ok,
            "detector": detector,
        },
        "library_size": len(lib.get_all_library_entries()),
        "component_count": len(detected_payload),
        "processing_time": elapsed,
        "status": "success",
        "message": (
            f"Found {len(detected_payload)} item(s) on a {serving} "
            f"in {elapsed}s ({detector})"
        ),
    }
