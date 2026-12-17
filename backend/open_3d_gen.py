"""
open_3d_gen.py — 100% free / open-source Image-to-3D adapter for the Dish Composer.

This module is the *primary* front stage of the modelling pipeline. It drives a free,
open-weights Image-to-3D engine that turns a photo of a real dish (or a single isolated
item cropped out of that photo) into a mesh with genuine surface detail, so the final
model stops looking like a flat "toy" build.

Every supported back-end is open source with open weights and can be self-hosted for
free (local GPU, Colab, Hugging Face Spaces, RunPod, a university box, ...). There is
**no paid API anywhere** in this module, and if nothing is configured/reachable the
module simply reports ``available() == False`` and the composer falls back to the
textured Sculpta build — the main backend can never break because of it.

Transports (tried in this order)
--------------------------------
0. **TRELLIS.2 endpoint** — ``TRELLIS_ENDPOINT``. The *primary* primary generator:
   Microsoft's open-source ``microsoft/TRELLIS.2`` (MIT, ``TRELLIS.2-4B``) served by a
   self-hosted Space / worker / local box. It accepts the (already background-isolated)
   item image and returns a ``.glb`` carrying PBR maps (baseColor, roughness, metallic,
   opacity). The returned GLB is post-processed (scale normalisation, normal/winding
   repair, hole fill) before it enters the composer. When unset, unreachable or slow
   the composer silently falls back to the procedural build — never an empty mesh.

1. **CLI / extension hook** — ``OPEN_3D_CLI``. A command template run as a subprocess.
   This is the canonical *Modly* integration surface::

       OPEN_3D_CLI="python tools/modly-cli/agent.py generate --image {image} --output {out}"

   ``{image}`` -> the input photo path, ``{out}`` -> the GLB path to write,
   ``{model}`` -> the requested model key. Any open-source CLI works (Modly's
   ``agent.py``, a ComfyUI script, ``hunyuan3d``, ...).

2. **HTTP endpoint** — ``OPEN_3D_ENDPOINT``. Any HTTP(S) URL that accepts an image and
   returns a GLB (raw bytes, base64, a download URL, or a Gradio payload).

3. **Modly local API** — the Modly desktop app exposes a FastAPI backend on
   ``http://127.0.0.1:8765``. When the app is running this is auto-detected and driven
   over ``/workflow-runs/from-image`` (with a legacy ``/generate`` fallback).

Back-ends (``OPEN_3D_MODEL``)
-----------------------------
* ``hunyuan3d-2.1``  — ``Tencent-Hunyuan/Hunyuan3D-2.1``. Best realism + PBR texture.
* ``hunyuan3d-2.mini``— ``Tencent-Hunyuan/Hunyuan3D-2`` Mini. ~6 GB VRAM, Modly-bundled.
* ``pixal3d``        — ``TencentARC/Pixal3D`` (TRELLIS.2 backbone). Strong texture detail.
* ``trellis2``       — ``microsoft/TRELLIS.2``. Strong geometry + texture (GGUF via Modly).
* ``triposg``        — ``VAST-AI-Research/TripoSG``. Fast, clean geometry.
* ``triposr``        — ``VAST-AI-Research/TripoSR``. Lightweight (~6 GB VRAM).
* ``auto``           — ask for whatever the endpoint advertises, else the order above.

Configuration (environment variables)
-------------------------------------
``OPEN_3D_CLI``        Command template (see above) — the Modly / open-source CLI hook.
``TRELLIS_ENDPOINT``   HTTP(S) URL serving ``microsoft/TRELLIS.2`` (primary generator).
``TRELLIS_TOKEN``      Optional bearer token for the TRELLIS.2 endpoint.
``TRELLIS_MODEL``      Model key sent to the TRELLIS.2 endpoint (default ``trellis2``).
``TRELLIS_TIMEOUT``    TRELLIS.2 request timeout in seconds (default: ``OPEN_3D_TIMEOUT``).
``OPEN_3D_ENDPOINT``   HTTP(S) URL that accepts an image and returns a GLB.
``OPEN_3D_MODLY_URL``  Modly local API base (default ``http://127.0.0.1:8765``).
``OPEN_3D_MODLY``      ``0`` disables the local Modly probe entirely.
``OPEN_3D_MODEL``      Which back-end to ask for (default ``auto``).
``OPEN_3D_TOKEN``      Optional bearer token (a *free* Hugging Face token is fine).
``OPEN_3D_TIMEOUT``    Per-request timeout in seconds (default ``180``).
``OPEN_3D_FIELD``      Multipart form field name for the image (default ``image``).
``OPEN_3D_STYLE``      Transport style: ``auto`` | ``multipart`` | ``json``.

The HTTP contract is deliberately tolerant: an endpoint may reply with raw GLB bytes, a
JSON object containing a base64 GLB, a JSON object containing a download URL / local
file path, or a Gradio-style ``{"data": [{"url": ...}]}`` payload.
"""

from __future__ import annotations

import base64
import io as _io
import os
import shlex
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    import requests  # type: ignore
except Exception:  # pragma: no cover - requests is a hard dependency of the server
    requests = None  # type: ignore

try:
    import numpy as _np  # type: ignore
    import trimesh as _tm  # type: ignore
except Exception:  # pragma: no cover - trimesh is optional here
    _np = None  # type: ignore
    _tm = None  # type: ignore

_GLB_MAGIC = b"glTF"

# ---------------------------------------------------------------------------
# Supported open-source back-ends
# ---------------------------------------------------------------------------

MODELS: Dict[str, Dict[str, Any]] = {
    "hunyuan3d-2.1": {
        "label": "Hunyuan3D-2.1",
        "repo": "Tencent-Hunyuan/Hunyuan3D-2.1",
        "license": "Tencent Hunyuan Community License (free to self-host)",
        "vram_gb": 12,
        "pbr": True,
    },
    "hunyuan3d-2.mini": {
        "label": "Hunyuan3D-2 Mini",
        "repo": "Tencent-Hunyuan/Hunyuan3D-2",
        "license": "Tencent Hunyuan Community License (free to self-host)",
        "vram_gb": 6,
        "pbr": True,
    },
    "pixal3d": {
        "label": "Pixal3D (TRELLIS.2)",
        "repo": "TencentARC/Pixal3D",
        "license": "Apache-2.0 (TRELLIS.2 backbone)",
        "vram_gb": 16,
        "pbr": True,
    },
    "trellis2": {
        "label": "TRELLIS.2",
        "repo": "microsoft/TRELLIS.2",
        "license": "MIT",
        "vram_gb": 10,
        "pbr": True,
    },
    "triposg": {
        "label": "TripoSG",
        "repo": "VAST-AI-Research/TripoSG",
        "license": "MIT",
        "vram_gb": 8,
        "pbr": False,
    },
    "triposr": {
        "label": "TripoSR",
        "repo": "VAST-AI-Research/TripoSR",
        "license": "MIT",
        "vram_gb": 6,
        "pbr": False,
    },
}

# Preference order when ``OPEN_3D_MODEL=auto``.
_AUTO_ORDER: List[str] = [
    "hunyuan3d-2.1", "hunyuan3d-2.mini", "pixal3d", "trellis2", "triposg", "triposr",
]

# Default local Modly desktop API (FastAPI) base URL.
_MODLY_DEFAULT_URL = "http://127.0.0.1:8765"


def _env(name: str, default: str = "") -> str:
    return (os.environ.get(name) or default).strip()


# ---------------------------------------------------------------------------
# Configuration accessors
# ---------------------------------------------------------------------------


def endpoint() -> str:
    """The configured generic Image-to-3D endpoint, or ``""`` when unset."""
    return _env("OPEN_3D_ENDPOINT")


def trellis_endpoint() -> str:
    """
    The dedicated ``microsoft/TRELLIS.2`` endpoint (``TRELLIS_ENDPOINT``), or ``""``.

    This is the *primary* generator: when set (and reachable) it is tried before every
    other transport. ``OPEN_3D_TRELLIS_ENDPOINT`` is accepted as an alias.
    """
    return _env("TRELLIS_ENDPOINT") or _env("OPEN_3D_TRELLIS_ENDPOINT")


def trellis_model() -> str:
    """Model key sent to the TRELLIS.2 endpoint (default ``trellis2``)."""
    return _env("TRELLIS_MODEL", "trellis2") or "trellis2"


def trellis_timeout() -> int:
    """TRELLIS.2 request timeout in seconds (defaults to ``OPEN_3D_TIMEOUT``)."""
    try:
        return max(10, int(float(_env("TRELLIS_TIMEOUT", str(timeout())))))
    except Exception:
        return timeout()


def cli_hook() -> str:
    """The configured CLI / extension command template, or ``""`` when unset."""
    return _env("OPEN_3D_CLI")


def modly_url() -> str:
    """Base URL of the local Modly desktop API (default ``http://127.0.0.1:8765``)."""
    return (_env("OPEN_3D_MODLY_URL", _MODLY_DEFAULT_URL) or _MODLY_DEFAULT_URL).rstrip("/")


def modly_enabled() -> bool:
    """True unless the caller explicitly disabled the local Modly probe."""
    return _env("OPEN_3D_MODLY", "1").lower() not in ("0", "false", "no", "off")


def requested_model() -> str:
    model = _env("OPEN_3D_MODEL", "auto").lower().replace("_", "-")
    if model in ("", "auto"):
        return "auto"
    if model in MODELS:
        return model
    # tolerate common aliases
    alias = {
        "hunyuan3d": "hunyuan3d-2.1",
        "hunyuan": "hunyuan3d-2.1",
        "tencent-hunyuan": "hunyuan3d-2.1",
        "hunyuan3d-2": "hunyuan3d-2.mini",
        "hunyuan3d-mini": "hunyuan3d-2.mini",
        "pixal": "pixal3d",
        "trellis": "trellis2",
        "trellis-2": "trellis2",
        "trellis2-gguf": "trellis2",
        "tripo-sg": "triposg",
        "tripo": "triposg",
        "tripo-sr": "triposr",
    }.get(model)
    return alias or "auto"


def timeout() -> int:
    try:
        return max(10, int(float(_env("OPEN_3D_TIMEOUT", "180"))))
    except Exception:
        return 180


def configured() -> bool:
    """True when *some* transport has been provided (regardless of reachability)."""
    return bool(trellis_endpoint()) or bool(endpoint()) or bool(cli_hook())


# ---------------------------------------------------------------------------
# Local Modly reachability probe (cached, cheap)
# ---------------------------------------------------------------------------

_MODLY_CACHE: Dict[str, Any] = {"ts": 0.0, "ok": False, "info": None}


def _modly_cache_ttl() -> float:
    try:
        return max(0.0, float(_env("OPEN_3D_MODLY_CACHE", "15")))
    except Exception:
        return 15.0


def _modly_health(sess: "requests.Session") -> Optional[Dict[str, Any]]:
    """GET the Modly health endpoint; returns the JSON payload or ``None``."""
    for path in ("/health", "/api/health", "/"):
        try:
            r = sess.get(f"{modly_url()}{path}", timeout=2.5)
            if r.status_code < 400:
                try:
                    payload = r.json()
                except Exception:
                    payload = {"status": "ok"}
                if isinstance(payload, dict):
                    return payload
        except Exception:
            continue
    return None


def modly_reachable(force: bool = False) -> bool:
    """True when the local Modly desktop API answers. Cached for a few seconds."""
    if not modly_enabled() or requests is None:
        return False
    ttl = _modly_cache_ttl()
    now = time.time()
    if not force and ttl > 0 and (now - float(_MODLY_CACHE["ts"])) < ttl:
        return bool(_MODLY_CACHE["ok"])
    ok = False
    info: Optional[Dict[str, Any]] = None
    try:
        sess = requests.Session()  # type: ignore[union-attr]
        info = _modly_health(sess)
        ok = info is not None
    except Exception:
        ok = False
    _MODLY_CACHE.update(ts=now, ok=ok, info=info)
    return ok


def available() -> bool:
    """True when at least one Image-to-3D transport can actually be attempted."""
    if trellis_endpoint() and requests is not None:
        return True
    if cli_hook():
        return True
    if endpoint() and requests is not None:
        return True
    return modly_reachable()


def info() -> Dict[str, Any]:
    """Diagnostics payload (never raises) — used by the UI / health checks."""
    reachable = modly_reachable()
    return {
        "available": available(),
        "configured": configured(),
        "transports": {
            "trellis_endpoint": bool(trellis_endpoint()),
            "cli_hook": bool(cli_hook()),
            "http_endpoint": bool(endpoint()),
            "modly_local_api": bool(modly_enabled()),
        },
        "trellis": {
            "endpoint": trellis_endpoint() or None,
            "model": trellis_model(),
            "timeout": trellis_timeout(),
            "primary": bool(trellis_endpoint()),
        },
        "endpoint": endpoint() or None,
        "modly": {
            "enabled": modly_enabled(),
            "url": modly_url() if modly_enabled() else None,
            "reachable": reachable,
            "health": _MODLY_CACHE.get("info") if reachable else None,
        },
        "requested_model": requested_model(),
        "models": [{"key": k, **v} for k, v in MODELS.items()],
        "free_and_open_source": True,
        "paid_apis": False,
        "hint": (
            "Primary: set TRELLIS_ENDPOINT to a self-hosted microsoft/TRELLIS.2 runner "
            "(it accepts an isolated item image and returns a PBR .glb). Otherwise install "
            "& run the free open-source 'modly' desktop app (lightningpixel/modly) and this "
            "backend auto-detects it on 127.0.0.1:8765; or set OPEN_3D_CLI to an open-source "
            "CLI template, or OPEN_3D_ENDPOINT to a self-hosted Hugging Face Space running "
            "Hunyuan3D / Pixal3D / TRELLIS.2 / TripoSG / TripoSR."
        ),
    }


# ---------------------------------------------------------------------------
# Response parsing — tolerant of every common wrapper shape
# ---------------------------------------------------------------------------


def _looks_like_glb(data: Optional[bytes]) -> bool:
    return bool(data) and len(data) > 64 and bytes(data[:4]) == _GLB_MAGIC


def _b64_decode(value: str) -> Optional[bytes]:
    if not isinstance(value, str) or len(value) < 32:
        return None
    text = value.strip()
    if text.startswith("data:"):                       # data URL
        text = text.split(",", 1)[-1]
    try:
        return base64.b64decode(text, validate=False)
    except Exception:
        return None


def _read_local_glb(path_value: Any) -> Optional[bytes]:
    """Read a GLB from a local filesystem path (Modly writes results to disk)."""
    if not isinstance(path_value, str) or not path_value.strip():
        return None
    try:
        p = Path(path_value.strip())
        if p.exists() and p.is_file():
            data = p.read_bytes()
            return data if _looks_like_glb(data) else None
    except Exception:
        return None
    return None


def _extract_glb(payload: Any, session: "requests.Session", depth: int = 0) -> Optional[bytes]:
    """Recursively dig a GLB out of an arbitrary JSON-ish payload."""
    if depth > 5 or payload is None:
        return None
    if isinstance(payload, (bytes, bytearray)):
        return bytes(payload) if _looks_like_glb(bytes(payload)) else None
    if isinstance(payload, str):
        return _b64_decode(payload)
    if isinstance(payload, list):
        for item in payload:
            found = _extract_glb(item, session, depth + 1)
            if found:
                return found
        return None
    if isinstance(payload, dict):
        # direct base64 fields
        for key in ("glb", "glb_base64", "model", "mesh", "data", "result", "output", "file"):
            if key in payload:
                found = _extract_glb(payload[key], session, depth + 1)
                if found:
                    return found
        # url fields -> download
        for key in ("url", "glb_url", "model_url", "download_url", "artifact_url", "export_url"):
            url = payload.get(key)
            if isinstance(url, str) and url.startswith("http"):
                try:
                    r = session.get(url, timeout=min(120, timeout()))
                    if r.status_code == 200 and _looks_like_glb(r.content):
                        return r.content
                except Exception:
                    pass
        # local filesystem path fields -> read (Modly writes the mesh to disk)
        for key in ("path", "output_path", "mesh_path", "glb_path", "artifact_path",
                    "export_path", "output_file", "artifact"):
            found = _read_local_glb(payload.get(key))
            if found:
                return found
        # keep digging through any remaining container values
        for value in payload.values():
            if isinstance(value, (dict, list)):
                found = _extract_glb(value, session, depth + 1)
                if found:
                    return found
    return None


def _run_payload_glb(payload: Any, session: "requests.Session") -> Optional[bytes]:
    """Dig a GLB out of a Modly workflow-run payload, including nested run artifacts."""
    found = _extract_glb(payload, session)
    if found:
        return found
    if isinstance(payload, dict):
        for key in ("run", "result", "artifacts", "outputs", "mesh", "exports"):
            found = _extract_glb(payload.get(key), session)
            if found:
                return found
    return None


def _postprocess_glb(glb_bytes: Optional[bytes]) -> Optional[bytes]:
    """
    Clean a generated GLB before it enters the composer.

    Normal check + hole / winding repair (so back-faces and holes don't render as black
    or see-through patches) and a scale normalisation to ~1 unit across the largest
    extent, which makes the composer's own footprint fit deterministic. The aspect ratio
    is preserved, so the item keeps its real proportions.

    Best-effort only: if trimesh is unavailable or the rebuild fails for any reason the
    *original* bytes are returned untouched, so a valid GLB is never lost.
    """
    if not glb_bytes or _tm is None or _np is None:
        return glb_bytes
    try:
        loaded = _tm.load(_io.BytesIO(glb_bytes), file_type="glb")
    except Exception:
        return glb_bytes
    if isinstance(loaded, _tm.Trimesh):
        scene = _tm.Scene()
        scene.add_geometry(loaded)
    elif isinstance(loaded, _tm.Scene):
        scene = loaded
    else:
        return glb_bytes
    if scene.is_empty:
        return glb_bytes
    touched = False
    for geom in list(scene.geometry.values()):
        if geom is None or getattr(geom, "is_empty", True) or not len(getattr(geom, "faces", ())):
            continue
        try:
            _tm.repair.fix_winding(geom)
            _tm.repair.fix_inversion(geom)
            _tm.repair.fill_holes(geom)
            geom.fix_normals()
            touched = True
        except Exception:
            continue
    if not touched:
        return glb_bytes
    try:
        lo, hi = (_np.asarray(b, dtype=float) for b in scene.bounds)
        span = float(_np.max(hi - lo))
        if span > 1e-6 and _np.isfinite(span):
            scene.apply_transform(_tm.transformations.scale_matrix(1.0 / span))
    except Exception:
        pass
    try:
        out = scene.export(file_type="glb")
        if _looks_like_glb(out):
            return out
    except Exception:
        pass
    return glb_bytes


# ---------------------------------------------------------------------------
# Transport 0 — microsoft/TRELLIS.2 (the primary generator)
# ---------------------------------------------------------------------------


def _trellis_generate(
    image_bytes: bytes,
    filename: str,
    want_texture: bool,
) -> Tuple[Optional[bytes], Optional[str]]:
    """
    Dedicated ``microsoft/TRELLIS.2`` transport.

    POSTs the (already background-isolated) item image to the configurable
    ``TRELLIS_ENDPOINT`` and returns a cleaned GLB. Raw GLB bytes, a base64 GLB, a
    download URL, a local file path and the common Gradio / JSON wrappers are all
    understood (see :func:`_extract_glb`). Never raises — an unset, unreachable, slow
    or erroring endpoint yields a clean error string so :func:`generate` falls through
    to the next transport (and, ultimately, the composer's procedural fallback).
    """
    url = trellis_endpoint()
    if not url or requests is None:
        return None, "no TRELLIS_ENDPOINT configured"
    token = _env("TRELLIS_TOKEN") or _env("OPEN_3D_TOKEN")
    headers = {"Accept": "model/gltf-binary, application/json, */*"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    field = _env("TRELLIS_FIELD") or _env("OPEN_3D_FIELD", "image")
    model = trellis_model()
    budget = trellis_timeout()
    session = requests.Session()  # type: ignore[union-attr]
    attempts: List[Dict[str, Any]] = [
        {
            "files": {field: (filename or "item.png", image_bytes, "image/png")},
            "data": {"model": model, "pbr": "true",
                     "bake_texture": str(bool(want_texture)).lower(),
                     "output_format": "glb"},
            "json": None,
        },
        {
            "files": None,
            "data": None,
            "json": {
                "image": base64.b64encode(image_bytes).decode("ascii"),
                "filename": filename,
                "model": model,
                "pbr": True,
                "bake_texture": bool(want_texture),
                "output_format": "glb",
            },
        },
    ]
    last_error: Optional[str] = None
    for payload in attempts:
        try:
            resp = session.post(
                url,
                files=payload["files"],
                data=payload["data"],
                json=payload["json"],
                headers=headers,
                timeout=budget,
            )
        except Exception as exc:
            last_error = f"TRELLIS.2 request failed: {type(exc).__name__}: {exc}"
            continue
        if resp.status_code >= 400:
            last_error = f"TRELLIS.2 HTTP {resp.status_code}: {resp.text[:160]}"
            continue
        body = resp.content or b""
        glb: Optional[bytes] = body if _looks_like_glb(body) else None
        if glb is None:
            try:
                parsed: Any = resp.json()
            except Exception:
                parsed = None
            if parsed is not None:
                glb = _extract_glb(parsed, session)
        if glb:
            cleaned = _postprocess_glb(glb)
            return (cleaned or glb), None
        last_error = "TRELLIS.2 replied but no GLB payload was found"
    return None, last_error or "TRELLIS.2 produced no model"


# ---------------------------------------------------------------------------
# Transport 1 — CLI / extension hook (the canonical Modly surface)
# ---------------------------------------------------------------------------


def _run_cli_hook(
    image_bytes: bytes,
    filename: str,
    model: str,
) -> Tuple[Optional[bytes], Optional[str]]:
    """
    Run the configured CLI template as a subprocess and read the GLB it writes.

    Returns ``(glb_bytes, error)``. Never raises; a non-zero exit, a timeout or a
    missing/invalid output file all come back as a clean error string.
    """
    template = cli_hook()
    if not template:
        return None, "no CLI hook configured"
    try:
        with tempfile.TemporaryDirectory() as tmp:
            img_path = Path(tmp) / (filename or "item.png")
            img_path.write_bytes(image_bytes)
            out_path = Path(tmp) / "item.glb"
            cmd = (template
                   .replace("{image}", str(img_path))
                   .replace("{out}", str(out_path))
                   .replace("{model}", model))
            args = shlex.split(cmd, posix=(os.name != "nt"))
            if not args:
                return None, "empty CLI hook command"
            proc = subprocess.run(
                args,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=timeout(),
            )
            if out_path.exists():
                data = out_path.read_bytes()
                if _looks_like_glb(data):
                    return data, None
            # Some CLIs print the GLB path / base64 to stdout instead of writing it.
            stdout = (proc.stdout or b"").decode("utf-8", errors="ignore").strip()
            for line in reversed(stdout.splitlines()):
                line = line.strip()
                found = _read_local_glb(line) or _b64_decode(line)
                if found:
                    return found, None
            stderr = (proc.stderr or b"").decode("utf-8", errors="ignore").strip()
            return None, (
                f"CLI hook produced no GLB (exit {proc.returncode})"
                + (f": {stderr[:200]}" if stderr else "")
            )
    except subprocess.TimeoutExpired:
        return None, f"CLI hook timed out after {timeout()}s"
    except Exception as exc:
        return None, f"CLI hook failed: {type(exc).__name__}: {exc}"


# ---------------------------------------------------------------------------
# Transport 2 — generic HTTP endpoint
# ---------------------------------------------------------------------------


def _http_generate(
    image_bytes: bytes,
    filename: str,
    model_key: str,
    want_texture: bool,
) -> Tuple[Optional[bytes], Optional[str]]:
    """POST the image to ``OPEN_3D_ENDPOINT`` and dig a GLB out of the reply."""
    url = endpoint()
    if not url or requests is None:
        return None, "no HTTP endpoint configured"
    header_token = _env("OPEN_3D_TOKEN")
    headers = {"Accept": "model/gltf-binary, application/json, */*"}
    if header_token:
        headers["Authorization"] = f"Bearer {header_token}"

    style = _env("OPEN_3D_STYLE", "auto").lower()
    field = _env("OPEN_3D_FIELD", "image")
    models_to_try = _AUTO_ORDER if model_key == "auto" else [model_key]

    session = requests.Session()  # type: ignore[union-attr]
    last_error: Optional[str] = None
    for candidate in models_to_try:
        attempts: List[Dict[str, Any]] = []
        if style in ("auto", "multipart"):
            attempts.append({
                "files": {field: (filename or "dish.png", image_bytes, "image/png")},
                "data": {"model": candidate, "bake_texture": str(bool(want_texture)).lower()},
                "json": None,
            })
        if style in ("auto", "json"):
            attempts.append({
                "files": None,
                "data": None,
                "json": {
                    "image": base64.b64encode(image_bytes).decode("ascii"),
                    "filename": filename,
                    "model": candidate,
                    "bake_texture": bool(want_texture),
                },
            })
        for payload in attempts:
            try:
                resp = session.post(
                    url,
                    files=payload["files"],
                    data=payload["data"],
                    json=payload["json"],
                    headers=headers,
                    timeout=timeout(),
                )
            except Exception as exc:
                last_error = f"{type(exc).__name__}: {exc}"
                continue
            if resp.status_code >= 400:
                last_error = f"HTTP {resp.status_code}: {resp.text[:160]}"
                continue
            body = resp.content or b""
            if _looks_like_glb(body):
                return body, None
            try:
                parsed: Any = resp.json()
            except Exception:
                parsed = None
            glb = _extract_glb(parsed, session) if parsed is not None else None
            if glb:
                return glb, None
            last_error = "endpoint replied but no GLB payload was found"
    return None, last_error or "HTTP endpoint produced no model"


# ---------------------------------------------------------------------------
# Transport 3 — local Modly desktop API
# ---------------------------------------------------------------------------


def _modly_run_once(
    session: "requests.Session",
    image_bytes: bytes,
    filename: str,
    model_key: str,
    want_texture: bool,
) -> Tuple[Optional[bytes], Optional[str]]:
    """Drive one Modly workflow run end-to-end over its local FastAPI."""
    base = modly_url()

    # Canonical: start a run from an image, then poll for the exported mesh.
    run_id: Optional[str] = None
    start_payload: Any = None
    for body in (
        {"image": base64.b64encode(image_bytes).decode("ascii"),
         "filename": filename, "model": model_key, "bake_texture": bool(want_texture)},
        {"image_path": None, "image_base64": base64.b64encode(image_bytes).decode("ascii"),
         "model": model_key},
    ):
        try:
            r = session.post(f"{base}/workflow-runs/from-image", json=body, timeout=timeout())
        except Exception:
            continue
        if r.status_code < 400:
            try:
                start_payload = r.json()
            except Exception:
                start_payload = None
            direct = _run_payload_glb(start_payload, session)
            if direct:
                return direct, None
            if isinstance(start_payload, dict):
                run_id = (start_payload.get("id") or start_payload.get("run_id")
                          or start_payload.get("workflow_run_id"))
            break

    if run_id:
        deadline = time.time() + timeout()
        while time.time() < deadline:
            try:
                r = session.get(f"{base}/workflow-runs/{run_id}", timeout=min(60, timeout()))
            except Exception as exc:
                return None, f"Modly poll failed: {exc}"
            if r.status_code >= 400:
                return None, f"Modly poll HTTP {r.status_code}"
            try:
                state = r.json()
            except Exception:
                state = None
            glb = _run_payload_glb(state, session)
            if glb:
                return glb, None
            status = ""
            if isinstance(state, dict):
                status = str(state.get("status") or state.get("state") or "").lower()
            if status in ("failed", "error", "cancelled", "canceled"):
                return None, f"Modly run {status}"
            if status in ("completed", "complete", "succeeded", "success", "done", "finished"):
                return None, "Modly run finished but no GLB artifact was found"
            time.sleep(1.5)

    # Legacy job endpoint fallback (older Modly builds).
    try:
        r = session.post(
            f"{base}/generate",
            files={"image": (filename or "dish.png", image_bytes, "image/png")},
            data={"model": model_key, "bake_texture": str(bool(want_texture)).lower()},
            timeout=timeout(),
        )
        if r.status_code < 400:
            if _looks_like_glb(r.content):
                return r.content, None
            try:
                parsed = r.json()
            except Exception:
                parsed = None
            glb = _extract_glb(parsed, session) if parsed is not None else None
            if glb:
                return glb, None
    except Exception as exc:
        return None, f"Modly /generate failed: {exc}"

    return None, "Modly did not return a GLB"


def _modly_generate(
    image_bytes: bytes,
    filename: str,
    want_texture: bool,
) -> Tuple[Optional[bytes], Optional[str]]:
    """Try the local Modly API (and, if reachable, the requested model key)."""
    if requests is None:
        return None, "requests unavailable"
    if not modly_reachable():
        return None, "Modly desktop app not reachable on its local API"
    session = requests.Session()  # type: ignore[union-attr]
    model_key = requested_model()
    last_error: Optional[str] = None
    for candidate in (_AUTO_ORDER if model_key == "auto" else [model_key]):
        glb, err = _modly_run_once(session, image_bytes, filename, candidate, want_texture)
        if glb:
            return glb, None
        last_error = err
    return None, last_error or "Modly produced no model"


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def generate(
    image_bytes: bytes,
    filename: str = "dish.png",
    model: Optional[str] = None,
    want_texture: bool = True,
) -> Dict[str, Any]:
    """
    Ask a free, self-hosted / open-source Image-to-3D back-end to build a mesh from a
    photo (optionally a single item cropped out of the photo — see the composer).

    Never raises. Returns::

        { "ok": bool, "glb_bytes": bytes|None, "model": str, "endpoint": str|None,
          "transport": str|None, "elapsed": float, "error": str|None, "attempted": bool }
    """
    result: Dict[str, Any] = {
        "ok": False,
        "glb_bytes": None,
        "model": model or requested_model(),
        "endpoint": trellis_endpoint() or endpoint() or None,
        "transport": None,
        "elapsed": 0.0,
        "error": None,
        "attempted": False,
    }
    if not image_bytes:
        result["error"] = "empty image"
        return result

    t0 = time.time()
    model_key = result["model"]
    errors: List[str] = []

    transports = []  # (name, callable)
    # Primary: the dedicated microsoft/TRELLIS.2 endpoint (when configured).
    if trellis_endpoint():
        transports.append(("trellis", lambda: _trellis_generate(image_bytes, filename, want_texture)))
    if cli_hook():
        transports.append(("cli", lambda: _run_cli_hook(image_bytes, filename, model_key)))
    if endpoint():
        transports.append(("http", lambda: _http_generate(image_bytes, filename, model_key, want_texture)))
    if modly_enabled():
        transports.append(("modly", lambda: _modly_generate(image_bytes, filename, want_texture)))

    if not transports:
        result["error"] = "no Image-to-3D transport configured or reachable"
        return result

    for name, fn in transports:
        result["attempted"] = True
        try:
            glb, err = fn()
        except Exception as exc:  # pragma: no cover - defensive
            glb, err = None, f"{type(exc).__name__}: {exc}"
        if glb:
            result.update(ok=True, glb_bytes=glb, error=None, transport=name,
                          elapsed=round(time.time() - t0, 2))
            return result
        if err:
            errors.append(f"{name}: {err}")

    result["error"] = "; ".join(errors) or "Image-to-3D produced no model"
    result["elapsed"] = round(time.time() - t0, 2)
    return result


def generate_from_bytes(image_bytes: bytes, filename: str = "dish.png", **kwargs: Any) -> Optional[bytes]:
    """Convenience wrapper returning just the GLB bytes (or ``None``)."""
    out = generate(image_bytes, filename=filename, **kwargs)
    return out.get("glb_bytes") if out.get("ok") else None
