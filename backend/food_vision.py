"""
food_vision.py — offline local vision for the Dish Composer.

Two ONNX models run entirely on the backend CPU via ``onnxruntime`` — no API keys,
no network at inference time:

1. **CLIP ViT-B/32 zero-shot (primary).** Open-vocabulary: the image is matched
   against a curated list of *menu* prompts ("a photo of a sandwich", "a photo of a
   cup of coffee", "a photo of a dosa" ...), so it recognises real menu items that a
   fixed 1000-class ImageNet head cannot name at all. This is what fixes the classic
   "a sandwich was labelled as grilled chicken" mistake.
2. **MobileNetV2 ImageNet-1k (fallback).** Used only when the CLIP files are missing;
   its classes are mapped onto our catalogue.

All model files live in ``backend/models/`` and are downloaded once on first use
(best-effort) and then cached. If neither model is available the caller falls back to
the colour/shape heuristics in ``dish_analyzer``.

Public API
----------
``available()`` / ``info()``                     -> diagnostics
``clip_available()`` / ``clip_info()``           -> diagnostics for the zero-shot model
``zero_shot(rgb, topk, kind)``                   -> [{key,label,type,kind,prob,source='clip'}]
``classify_rgb(rgb, topk)`` / ``classify(...)``  -> ImageNet ranked [{index,label,prob,nid}]
``map_classification(topk)``                     -> ImageNet -> catalogue entries
``detect(rgb, topk)``                            -> best available unified food list
"""

from __future__ import annotations

import threading
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
from PIL import Image

MODELS_DIR = Path(__file__).resolve().parent / "models"

# --- MobileNetV2 / ImageNet (fallback) --------------------------------------
MODEL_PATH = MODELS_DIR / "mobilenetv2-10.onnx"
LABELS_PATH = MODELS_DIR / "synset.txt"
MODEL_URL = (
    "https://media.githubusercontent.com/media/onnx/models/main/"
    "validated/vision/classification/mobilenet/model/mobilenetv2-10.onnx"
)
LABELS_URL = (
    "https://raw.githubusercontent.com/onnx/models/main/"
    "validated/vision/classification/synset.txt"
)
_MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
_STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)

# --- CLIP ViT-B/32 (primary, open-vocabulary) --------------------------------
CLIP_VISION_PATH = MODELS_DIR / "clip_vision.onnx"
CLIP_TEXT_PATH = MODELS_DIR / "clip_text.onnx"
CLIP_TOKENIZER_PATH = MODELS_DIR / "clip_tokenizer.json"
# legacy file names used by the first download pass
_CLIP_ALT = {
    "vision": MODELS_DIR / "clip_onnx_vision_model_quantized_onnx",
    "text": MODELS_DIR / "clip_onnx_text_model_quantized_onnx",
    "tokenizer": MODELS_DIR / "clip_tokenizer_json",
}
CLIP_VISION_URL = "https://huggingface.co/Xenova/clip-vit-base-patch32/resolve/main/onnx/vision_model_quantized.onnx"
CLIP_TEXT_URL = "https://huggingface.co/Xenova/clip-vit-base-patch32/resolve/main/onnx/text_model_quantized.onnx"
CLIP_TOKENIZER_URL = "https://huggingface.co/Xenova/clip-vit-base-patch32/resolve/main/tokenizer.json"

_CLIP_MEAN = np.array([0.48145466, 0.4578275, 0.40821073], dtype=np.float32)
_CLIP_STD = np.array([0.26862954, 0.26130258, 0.27577711], dtype=np.float32)
_CLIP_LEN = 77
_CLIP_PAD = 49407          # <|endoftext|>, CLIP's pad/eos id
# CLIP's own logit scale (exp(4.6052) ~= 100). Cosine similarities live in a narrow
# ~0.10-0.35 band, so they must be multiplied by this *before* the softmax; otherwise
# the distribution comes out almost uniform and every prompt looks equally likely.
_CLIP_LOGIT_SCALE = 100.0


# ---------------------------------------------------------------------------
# Menu prompt vocabulary (image <-> text zero-shot matching)
# ---------------------------------------------------------------------------
# (prompt, catalogue key, kind) where kind is "food" | "serving" | "extra".
_CLIP_PROMPTS: List[Tuple[str, Optional[str], str]] = [
    # --- composite / main dishes ---
    ("a photo of a sandwich", "sandwich", "food"),
    ("a photo of a grilled sandwich with lettuce and tomato", "sandwich", "food"),
    ("a photo of a hamburger with a bun", "burger", "food"),
    ("a photo of a pizza", "pizza", "food"),
    ("a photo of a wrap or burrito", "wrap", "food"),
    ("a photo of a hot dog", "sausage", "food"),
    ("a photo of french fries", "fries", "food"),
    ("a photo of a bowl of pasta", "pasta", "food"),
    ("a photo of a bowl of noodles or ramen", "noodles", "food"),
    ("a photo of a plate of white rice", "steamed_rice", "food"),
    ("a photo of biryani or fried rice", "biryani", "food"),
    ("a photo of curry in a bowl", "curry", "food"),
    ("a photo of soup", "soup", "food"),
    ("a photo of a green salad", "salad", "food"),
    ("a photo of a dosa", "dosa", "food"),
    ("a photo of idli", "idli", "food"),
    ("a photo of samosa", "samosa", "food"),
    ("a photo of paneer tikka skewers", "paneer_tikka", "food"),
    ("a photo of steamed dumplings or momos", "momos", "food"),
    ("a photo of tacos", "tacos", "food"),
    ("a photo of a kebab skewer", "kebab", "food"),
    ("a photo of a grilled chicken breast", "grilled_chicken", "food"),
    ("a photo of fried chicken", "fried_chicken", "food"),
    ("a photo of a steak", "steak", "food"),
    ("a photo of grilled fish or salmon", "grilled_salmon", "food"),
    ("a photo of sushi rolls", "sushi", "food"),
    ("a photo of an omelette", "omelette", "food"),
    ("a photo of pancakes", "pancakes", "food"),
    ("a photo of a waffle", "waffle", "food"),
    ("a photo of a slice of toast or bread", "bread", "food"),
    ("a photo of a croissant", "croissant", "food"),
    ("a photo of a bagel", "bagel", "food"),
    ("a photo of a donut", "donut", "food"),
    ("a photo of a slice of cake", "cake_slice", "food"),
    ("a photo of a slice of chocolate layer cake", "chocolate_cake", "food"),
    ("a photo of a slice of cheesecake", "cheesecake", "food"),
    ("a photo of a small round coffee cake topped with nuts", "coffee_cake", "food"),
    ("a photo of a slice of banana bread", "banana_bread", "food"),
    ("a photo of a brownie", "brownie", "food"),
    ("a photo of a muffin or cupcake", "muffin", "food"),
    ("a photo of ice cream", "ice_cream", "food"),
    # --- layered desserts / drinks served in a glass (a goblet of layered cream +
    #     cocoa + biscuit is NOT a scoop of ice cream, so it needs its own vocabulary) ---
    ("a photo of a layered dessert in a glass", "layered_dessert", "food"),
    ("a photo of a tiramisu dessert in a glass", "layered_dessert", "food"),
    ("a photo of a trifle or parfait in a tall glass", "layered_dessert", "food"),
    ("a photo of a panna cotta or chocolate mousse in a glass", "layered_dessert", "food"),
    ("a photo of a tiramisu with cocoa and ladyfinger biscuits", "tiramisu", "food"),
    ("a photo of a tiramisu served in a stemmed glass goblet", "tiramisu", "food"),
    ("a photo of a layered iced coffee with milk in a tall glass", "layered_drink", "food"),
    ("a photo of a layered latte or macchiato drink in a glass", "layered_drink", "food"),
    ("a photo of fresh fruit", "fruit_bowl", "food"),
    ("a photo of yogurt in a bowl", "yogurt", "food"),
    ("a photo of cheese", "cheese_slice", "food"),
    ("a photo of garlic bread", "garlic_bread", "food"),
    ("a photo of a baked potato", "jacket_potato", "food"),
    ("a photo of mashed potato", "mashed_potato", "food"),
    ("a photo of a spring roll", "spring_roll", "food"),
    ("a photo of nachos with cheese", "nachos", "food"),
    # --- drinks (coffee is split into its real variants so a cappuccino and a black
    #     coffee are told apart instead of collapsing to one "coffee") ---
    ("a photo of a cup of coffee", "coffee", "food"),
    ("a photo of a cappuccino with foam and latte art", "cappuccino", "food"),
    ("a photo of a milky coffee with a frothy white top", "cappuccino", "food"),
    ("a photo of a mug of black coffee", "black_coffee", "food"),
    ("a photo of an espresso or americano", "black_coffee", "food"),
    ("a photo of a latte in a tall glass", "latte", "food"),
    ("a photo of a cup of tea", "tea", "food"),
    ("a photo of a glass of soda or cola", "soda", "food"),
    ("a photo of a glass of juice", "juice", "food"),
    ("a photo of a milkshake or smoothie", "smoothie", "food"),
    ("a photo of a bottle of water", "water", "food"),
    # --- serving surfaces ---
    ("a photo of food served on a ceramic plate", "plate", "serving"),
    ("a photo of food served in a bowl", "bowl", "serving"),
    ("a photo of food served on a wooden board", "board", "serving"),
    ("a photo of food served on a slate stone plate", "slate", "serving"),
    ("a photo of food on a metal serving tray", "tray", "serving"),
    ("a photo of food with no plate, just the food", "none", "serving"),
    # --- tableware / extras ---
    ("a photo of a metal spoon", "spoon", "extra"),
    ("a photo of a metal fork", "fork", "extra"),
    ("a photo of a metal knife", "knife", "extra"),
    ("a photo of chopsticks", "chopsticks", "extra"),
    ("a photo of a drinking glass", "glass", "extra"),
    ("a photo of a folded napkin", "napkin", "extra"),
    ("a photo of a drinking straw", "straw", "extra"),
    ("a photo of a small condiment cup", "ramekin", "extra"),
    ("a photo of a small saucer or under-plate", "saucer", "extra"),
]


# ---------------------------------------------------------------------------
# ImageNet class -> our catalogue (fallback model)
# ---------------------------------------------------------------------------
# value = (library_key | None, type_hint | None, kind)
_IMAGENET_MAP: Dict[str, Tuple[Optional[str], Optional[str], str]] = {
    "n07697313": ("burger", "bread", "food"),        # cheeseburger
    "n07697537": ("sandwich", "bread", "food"),      # hotdog -> closest bread item
    "n07873807": ("pizza", "bread", "food"),         # pizza
    "n07880968": ("wrap", "bread", "food"),          # burrito
    "n07831146": ("pasta", "noodle", "food"),        # carbonara
    "n07875152": ("pie_slice", "dessert", "food"),   # potpie
    "n07590611": ("curry", "condiment", "food"),     # hot pot
    "n07871810": ("roast_beef", "meat", "food"),     # meat loaf
    "n07711569": ("mashed_potato", "starch", "food"),
    "n07613480": ("pudding", "dessert", "food"),     # trifle
    "n07614500": ("ice_cream", "dessert", "food"),
    "n07584110": ("soup", "noodle", "food"),         # consomme
    "n07583066": ("chutney", "sauce", "food"),       # guacamole
    "n07836838": (None, "sauce", "food"),            # chocolate sauce
    "n07684084": ("bread", "bread", "food"),         # French loaf
    "n07693725": ("bagel", "bread", "food"),         # bagel
    "n07695742": ("bread", "bread", "food"),         # pretzel
    "n07860988": ("bread", "bread", "food"),         # dough
    "n07714571": ("spinach", "veg", "food"),         # head cabbage
    "n07715103": ("broccoli", "veg", "food"),        # cauliflower
    "n07714990": ("broccoli", "veg", "food"),
    "n07716358": ("cucumber", "veg", "food"),        # zucchini
    "n07716906": ("wedges", "starch", "food"),       # spaghetti squash
    "n07717410": ("wedges", "starch", "food"),       # acorn squash
    "n07717556": ("wedges", "starch", "food"),       # butternut squash
    "n07718747": ("broccoli", "veg", "food"),        # artichoke
    "n07718472": ("cucumber", "veg", "food"),        # cucumber
    "n07720875": ("bell_pepper", "veg", "food"),
    "n07734744": ("mushroom", "veg", "food"),
    "n07742313": ("apple", "fruit", "food"),         # Granny Smith
    "n07745940": ("strawberry", "fruit", "food"),
    "n07747607": ("orange", "fruit", "food"),
    "n07749582": ("lemon", "fruit", "food"),
    "n07753113": ("orange", "fruit", "food"),        # fig
    "n07753275": ("fruit_bowl", "fruit", "food"),    # pineapple
    "n07753592": ("fruit_bowl", "fruit", "food"),    # banana
    "n07754684": ("fruit_bowl", "fruit", "food"),    # jackfruit
    "n07760859": ("apple", "fruit", "food"),         # custard apple
    "n07768694": ("grapes", "fruit", "food"),        # pomegranate
    "n07920052": ("coffee", "drink", "food"),        # espresso
    "n03063599": ("coffee", "drink", "food"),        # coffee mug
    "n03063689": ("coffee", "drink", "food"),        # coffeepot
    "n03297495": ("coffee", "drink", "food"),        # espresso maker
    "n07932039": ("smoothie", "drink", "food"),      # eggnog
    "n07892512": ("wine", "drink", "food"),          # red wine
    "n02823428": ("beer", "drink", "food"),          # beer bottle
    "n02823750": ("beer", "drink", "food"),          # beer glass
    "n04591713": ("wine", "drink", "food"),          # wine bottle
    "n07930864": ("tea", "drink", "food"),           # cup
    "n04597913": ("spoon", None, "extra"),           # wooden spoon
    "n03633091": ("spoon", None, "extra"),           # ladle
    "n04270147": ("spoon", None, "extra"),           # spatula
    "n03041632": ("knife", None, "extra"),           # cleaver
    "n04131690": ("ramekin", None, "extra"),         # saltshaker
    "n03733805": ("ramekin", None, "extra"),         # measuring cup
    "n04557648": ("glass", None, "extra"),           # water bottle
    "n04560804": ("glass", None, "extra"),           # water jug
    "n03983396": ("glass", None, "extra"),           # pop bottle
    "n03764736": ("glass", None, "extra"),           # milk can
    "n04579145": ("glass", None, "extra"),           # whiskey jug
    "n07579787": ("plate", None, "serving"),         # plate
    "n04263257": ("bowl", None, "serving"),          # soup bowl
    "n03775546": ("bowl", None, "serving"),          # mixing bowl
    "n04476259": ("tray", None, "serving"),          # tray
    "n04542943": (None, None, "ignore"),             # waffle iron
    "n03400231": (None, None, "ignore"),             # frying pan
    "n04596742": (None, None, "ignore"),             # wok
    "n03461385": (None, None, "ignore"),             # grocery store
    "n03201208": (None, None, "ignore"),             # dining table
    "n07565083": (None, None, "ignore"),             # menu
    "n03133878": (None, None, "ignore"),             # Crock Pot
    "n02939185": (None, None, "ignore"),             # caldron
}


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

_lock = threading.Lock()


def _download(url: str, dest: Path, timeout: int = 180) -> bool:
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(dest.suffix + ".part")
        req = urllib.request.Request(url, headers={"User-Agent": "ARMenu/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp, open(tmp, "wb") as fh:
            fh.write(resp.read())
        tmp.replace(dest)
        return dest.exists() and dest.stat().st_size > 1024
    except Exception:
        return False


def _first_existing(*paths: Path) -> Optional[Path]:
    for p in paths:
        if p and p.exists() and p.stat().st_size > 1024:
            return p
    return None


def _softmax(x: np.ndarray) -> np.ndarray:
    x = np.asarray(x, dtype=np.float64)
    x = x - np.max(x)
    e = np.exp(x)
    return e / np.sum(e)


def _crop_norm(rgb: np.ndarray, bbox: Sequence[float]) -> np.ndarray:
    H, W = rgb.shape[:2]
    x0 = max(0, min(W - 1, int(bbox[0] * W)))
    y0 = max(0, min(H - 1, int(bbox[1] * H)))
    x1 = max(x0 + 1, min(W, int(bbox[2] * W)))
    y1 = max(y0 + 1, min(H, int(bbox[3] * H)))
    return rgb[y0:y1, x0:x1]


# ---------------------------------------------------------------------------
# CLIP zero-shot
# ---------------------------------------------------------------------------

_clip_vision = None
_clip_text = None
_clip_tok = None
_clip_text_embeds: Optional[np.ndarray] = None
_clip_ready = False
_clip_error: Optional[str] = None


def _ensure_clip_files() -> bool:
    vision = _first_existing(CLIP_VISION_PATH, _CLIP_ALT["vision"])
    text = _first_existing(CLIP_TEXT_PATH, _CLIP_ALT["text"])
    tok = _first_existing(CLIP_TOKENIZER_PATH, _CLIP_ALT["tokenizer"])
    if vision is None:
        if not _download(CLIP_VISION_URL, CLIP_VISION_PATH, timeout=300):
            return False
        vision = CLIP_VISION_PATH
    if text is None:
        if not _download(CLIP_TEXT_URL, CLIP_TEXT_PATH, timeout=300):
            return False
        text = CLIP_TEXT_PATH
    if tok is None:
        if not _download(CLIP_TOKENIZER_URL, CLIP_TOKENIZER_PATH, timeout=120):
            return False
        tok = CLIP_TOKENIZER_PATH
    return all(p is not None for p in (vision, text, tok))


def _clip_tokenize(prompts: List[str]) -> np.ndarray:
    rows = []
    for p in prompts:
        ids = _clip_tok.encode(p).ids[:_CLIP_LEN]
        rows.append(ids + [_CLIP_PAD] * (_CLIP_LEN - len(ids)))
    return np.array(rows, dtype=np.int64)


# Template ensemble: the same subject phrased several ways. Averaging the text
# embeddings of these is what keeps the match stable across different photos.
_CLIP_TEMPLATES = (
    "a photo of {obj}",
    "a close-up photo of {obj}",
    "a photo of {obj}, food photography",
    "a blurry photo of {obj}",
)


def _clip_prompt_variants(prompt: str) -> List[str]:
    """Expand one canonical prompt into its template variants."""
    obj = prompt[len("a photo of "):] if prompt.startswith("a photo of ") else prompt
    return [t.format(obj=obj) for t in _CLIP_TEMPLATES]


def _load_clip() -> bool:
    global _clip_vision, _clip_text, _clip_tok, _clip_text_embeds, _clip_ready, _clip_error
    if _clip_ready:
        return _clip_vision is not None
    with _lock:
        if _clip_ready:
            return _clip_vision is not None
        _clip_ready = True
        if not _ensure_clip_files():
            _clip_error = "clip model files unavailable"
            return False
        try:
            import onnxruntime as ort
            from tokenizers import Tokenizer

            vision_p = _first_existing(CLIP_VISION_PATH, _CLIP_ALT["vision"])
            text_p = _first_existing(CLIP_TEXT_PATH, _CLIP_ALT["text"])
            tok_p = _first_existing(CLIP_TOKENIZER_PATH, _CLIP_ALT["tokenizer"])
            provider = ["CPUExecutionProvider"]
            _clip_vision = ort.InferenceSession(str(vision_p), providers=provider)
            _clip_text = ort.InferenceSession(str(text_p), providers=provider)
            _clip_tok = Tokenizer.from_file(str(tok_p))

            prompts = [p for p, _, _ in _CLIP_PROMPTS]
            # Encode several phrasings of every prompt and average them. A single
            # phrasing is brittle; averaging a small template set is the standard
            # CLIP trick for a more stable zero-shot decision.
            flat: List[str] = []
            owner: List[int] = []
            for i, p in enumerate(prompts):
                for v in _clip_prompt_variants(p):
                    flat.append(v)
                    owner.append(i)
            ids = _clip_tokenize(flat)
            embeds = np.asarray(_clip_text.run(None, {"input_ids": ids})[0], dtype=np.float32)
            # L2-normalise each row. CLIP embeddings are NOT unit-norm, so a raw dot
            # product silently rewards whichever prompt happens to have the largest
            # vector (here "dosa"/"idli") — that bias is what made a sandwich photo come
            # back as the wrong dish. Cosine similarity removes it.
            embeds /= np.clip(np.linalg.norm(embeds, axis=1, keepdims=True), 1e-8, None)
            acc = np.zeros((len(prompts), embeds.shape[1]), dtype=np.float32)
            for row, i in enumerate(owner):
                acc[i] += embeds[row]
            acc /= np.clip(np.linalg.norm(acc, axis=1, keepdims=True), 1e-8, None)
            _clip_text_embeds = acc
        except Exception as exc:  # pragma: no cover - environment dependent
            _clip_error = f"clip load failed: {exc}"
            _clip_vision = None
            return False
        _clip_error = None
        return True


def clip_available() -> bool:
    return _load_clip()


def clip_info() -> Dict[str, Any]:
    ok = _load_clip()
    return {
        "available": ok,
        "model": "clip-vit-base-patch32",
        "prompts": len(_CLIP_PROMPTS),
        "error": _clip_error,
    }


def _clip_preprocess(img: Image.Image) -> np.ndarray:
    im = img.convert("RGB")
    w, h = im.size
    scale = 224.0 / max(1, min(w, h))
    im = im.resize((max(1, int(round(w * scale))), max(1, int(round(h * scale)))), Image.BICUBIC)
    w, h = im.size
    left = int(round((w - 224) / 2.0))
    top = int(round((h - 224) / 2.0))
    im = im.crop((left, top, left + 224, top + 224))
    arr = np.asarray(im, dtype=np.float32) / 255.0
    arr = (arr - _CLIP_MEAN) / _CLIP_STD
    arr = np.transpose(arr, (2, 0, 1))
    return np.expand_dims(arr, 0).astype(np.float32)


def _clip_embed_one(img: Image.Image) -> Optional[np.ndarray]:
    try:
        x = _clip_preprocess(img)
        out = _clip_vision.run(None, {"pixel_values": x})[0]
        vec = np.asarray(out, dtype=np.float32).reshape(-1)
        return vec / max(float(np.linalg.norm(vec)), 1e-8)
    except Exception:
        return None


def _clip_image_embed(img: Image.Image) -> Optional[np.ndarray]:
    if not _load_clip():
        return None
    # Test-time augmentation: average the embedding with the horizontally flipped
    # image. Plates are roughly symmetric, so this cancels some of the strong
    # left/right bias CLIP picks up from off-centre composition and noticeably
    # steadies the top-1 on plated dishes.
    emb = _clip_embed_one(img)
    if emb is None:
        return None
    try:
        flipped = _clip_embed_one(img.transpose(Image.FLIP_LEFT_RIGHT))
    except Exception:
        flipped = None
    if flipped is None:
        return emb
    vec = emb + flipped
    return vec / max(float(np.linalg.norm(vec)), 1e-8)


def zero_shot(
    rgb: np.ndarray,
    topk: int = 5,
    kind: Optional[str] = None,
    bbox: Optional[Sequence[float]] = None,
    keys: Optional[Sequence[str]] = None,
) -> List[Dict[str, Any]]:
    """
    Zero-shot match an HxWx3 uint8 image (or a normalised ``bbox`` crop of it)
    against the menu prompt vocabulary.

    Probabilities are a softmax **within the requested ``kind`` group**, so they
    read as "how likely among all foods/surfaces/utensils". Pass ``keys`` to narrow
    the group further to an explicit set of catalogue keys (e.g. only the drink
    vocabulary for a dedicated companion-drink pass).

    Returns ranked ``[{key,label,type,kind,prob,prompt,source:'clip'}]``.
    """
    if rgb is None:
        return []
    # Make sure the model + text embeddings are loaded. Without this the very first
    # call in a process returned [] (the "first photo finds nothing" bug), because
    # nothing had triggered _load_clip() yet.
    if _clip_text_embeds is None and not _load_clip():
        return []
    if bbox is not None:
        try:
            rgb = _crop_norm(rgb, bbox)
        except Exception:
            return []
    if rgb.size == 0:
        return []

    try:
        emb = _clip_image_embed(Image.fromarray(rgb.astype("uint8"), "RGB"))
    except Exception:
        return []
    if emb is None:
        return []

    sims = _clip_text_embeds @ emb  # cosine similarity (both sides are unit-norm)
    group_idx = [i for i, (_, _, k) in enumerate(_CLIP_PROMPTS) if (kind is None or k == kind)]
    if keys is not None:
        keyset = {k for k in keys}
        group_idx = [i for i in group_idx if _CLIP_PROMPTS[i][1] in keyset]
    if not group_idx:
        return []

    sub = sims[group_idx]
    e = np.exp((sub - sub.max()) * _CLIP_LOGIT_SCALE)
    probs = e / e.sum()

    order = np.argsort(probs)[::-1][: max(1, topk)]
    out: List[Dict[str, Any]] = []
    for oi in order:
        gi = group_idx[int(oi)]
        prompt, key, k = _CLIP_PROMPTS[gi]
        out.append(
            {
                "key": key,
                "label": _label_for(key, prompt),
                "type": _type_for(key, k),
                "kind": k,
                "prob": round(float(probs[int(oi)]), 4),
                "prompt": prompt,
                "source": "clip",
            }
        )
    return out


def _label_for(key: Optional[str], prompt: str) -> str:
    if key:
        try:
            import dish_library as lib

            meta = lib.FOOD_ITEMS.get(key)
            if meta:
                return meta["label"]
            extra = lib.ADDITIONAL_BY_KEY.get(key)
            if extra:
                return extra["label"]
            surface = lib.SERVING_SURFACES.get(key)
            if surface:
                return surface["label"]
        except Exception:
            pass
    stem = prompt.replace("a photo of ", "").strip(" .")
    return stem[:1].upper() + stem[1:] if stem else "Food"


def _type_for(key: Optional[str], kind: str) -> Optional[str]:
    if key:
        try:
            import dish_library as lib

            meta = lib.FOOD_ITEMS.get(key)
            if meta:
                return meta["type"]
        except Exception:
            pass
    if kind == "extra":
        return "extra"
    if kind == "serving":
        return "serving"
    return None


# ---------------------------------------------------------------------------
# MobileNetV2 / ImageNet (fallback)
# ---------------------------------------------------------------------------

_session = None
_labels: Optional[List[str]] = None
_index_of_nid: Optional[Dict[str, int]] = None
_load_error: Optional[str] = None


def _ensure_files() -> bool:
    if not MODEL_PATH.exists():
        if not _download(MODEL_URL, MODEL_PATH):
            return False
    if not LABELS_PATH.exists():
        if not _download(LABELS_URL, LABELS_PATH, timeout=30):
            return False
    return MODEL_PATH.exists() and LABELS_PATH.exists()


def _clean_label(raw: str) -> str:
    parts = raw.strip().split(" ", 1)
    if len(parts) == 2 and parts[0].startswith("n"):
        raw = parts[1]
    return raw.split(",")[0].strip()


def _load() -> bool:
    global _session, _labels, _index_of_nid, _load_error
    if _session is not None and _labels is not None:
        return True
    with _lock:
        if _session is not None and _labels is not None:
            return True
        if not _ensure_files():
            _load_error = "vision model files unavailable"
            return False
        try:
            import onnxruntime as ort

            _session = ort.InferenceSession(str(MODEL_PATH), providers=["CPUExecutionProvider"])
        except Exception as exc:  # pragma: no cover
            _load_error = f"onnxruntime failed: {exc}"
            _session = None
            return False
        try:
            labels: List[str] = []
            nid_index: Dict[str, int] = {}
            for i, line in enumerate(LABELS_PATH.read_text(encoding="utf-8").splitlines()):
                nid = line.strip().split(" ", 1)[0]
                if nid:
                    nid_index[nid] = i
                labels.append(_clean_label(line))
            _labels = labels
            _index_of_nid = nid_index
        except Exception as exc:  # pragma: no cover
            _load_error = f"label file unreadable: {exc}"
            _labels = None
            return False
        _load_error = None
        return True


def _preprocess(img: Image.Image) -> np.ndarray:
    im = img.convert("RGB")
    w, h = im.size
    scale = 256.0 / max(1, min(w, h))
    im = im.resize((max(1, int(round(w * scale))), max(1, int(round(h * scale)))), Image.BILINEAR)
    w, h = im.size
    left = int(round((w - 224) / 2.0))
    top = int(round((h - 224) / 2.0))
    im = im.crop((left, top, left + 224, top + 224))
    arr = np.asarray(im, dtype=np.float32) / 255.0
    arr = (arr - _MEAN) / _STD
    arr = np.transpose(arr, (2, 0, 1))
    return np.expand_dims(arr, 0).astype(np.float32)


def _run_imagenet(img: Image.Image, topk: int) -> List[Dict[str, Any]]:
    if not _load():
        return []
    try:
        x = _preprocess(img)
        logits = _session.run(None, {_session.get_inputs()[0].name: x})[0][0]
        probs = _softmax(np.asarray(logits, dtype=np.float64))
    except Exception:
        return []

    order = np.argsort(probs)[::-1][: max(1, topk)]
    out: List[Dict[str, Any]] = []
    rev = {v: k for k, v in (_index_of_nid or {}).items()}
    for idx in order:
        i = int(idx)
        out.append(
            {
                "index": i,
                "label": _labels[i] if _labels and i < len(_labels) else f"class_{i}",
                "prob": float(probs[i]),
                "nid": rev.get(i),
            }
        )
    return out


def classify_rgb(rgb: np.ndarray, topk: int = 5) -> List[Dict[str, Any]]:
    """ImageNet classification of an HxWx3 uint8 array."""
    if rgb is None:
        return []
    try:
        return _run_imagenet(Image.fromarray(rgb.astype("uint8"), "RGB"), topk)
    except Exception:
        return []


def map_classification(topk: List[Dict[str, Any]], min_prob: float = 0.02) -> List[Dict[str, Any]]:
    """Map ImageNet results onto catalogue entries (fallback path)."""
    out: List[Dict[str, Any]] = []
    for entry in topk or []:
        mapped = _IMAGENET_MAP.get(entry.get("nid") or "")
        if not mapped:
            continue
        prob = float(entry.get("prob", 0.0))
        if prob < min_prob:
            continue
        key, type_hint, kind = mapped
        if kind == "ignore":
            continue
        out.append(
            {
                "key": key,
                "label": _label_for(key, entry.get("label", "")) if key else entry.get("label", ""),
                "type": type_hint,
                "kind": kind,
                "prob": prob,
                "imagenet": entry.get("label", ""),
                "source": "vision",
            }
        )
    return out


# ---------------------------------------------------------------------------
# Diagnostics + unified entry point
# ---------------------------------------------------------------------------


def available() -> bool:
    return clip_available() or _load()


def info() -> Dict[str, Any]:
    clip = clip_info()
    imagenet_ok = _load()
    return {
        "available": bool(clip["available"] or imagenet_ok),
        "primary": "clip" if clip["available"] else ("imagenet" if imagenet_ok else None),
        "clip": clip,
        "imagenet": {
            "available": imagenet_ok,
            "model": MODEL_PATH.name,
            "classes": len(_labels) if _labels else 0,
            "error": _load_error,
        },
    }


def detect(rgb: np.ndarray, topk: int = 6) -> List[Dict[str, Any]]:
    """Best-available unified food list for a whole image (CLIP first, else ImageNet)."""
    res = zero_shot(rgb, topk=topk, kind="food")
    if res:
        return res
    return [e for e in map_classification(classify_rgb(rgb, topk=topk + 2)) if e.get("kind") == "food"]
