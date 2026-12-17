"""
sculta_engine.py — Python runner for the local Sculpta (WASM) 3D modeling engine.

Sculpta (https://github.com/wrong-nebula/sculta) is a pure-Rust headless polyhedral
modeling engine exposed here through a small Node bridge (`sculta_bridge/run_bridge.mjs`).
This module shells out to Node, feeds a Sculta-Pipe script, and returns a single unified
multi-part `.glb` (all named parts live in ONE scene file).

If Node / the engine is unavailable for any reason, callers get ``ok=False`` and are
expected to fall back to the pure-Python (trimesh) composer so a model is never missing.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, Optional

BRIDGE_DIR = Path(__file__).resolve().parent / "sculta_bridge"
BRIDGE_SCRIPT = BRIDGE_DIR / "run_bridge.mjs"
ENGINE_PKG = BRIDGE_DIR / "node_modules" / "sculta-3d"

_NODE_BIN: Optional[str] = None
_NODE_RESOLVED = False


def _node_binary() -> Optional[str]:
    """Resolve the Node executable once (PATH + common Windows install locations)."""
    global _NODE_BIN, _NODE_RESOLVED
    if _NODE_RESOLVED:
        return _NODE_BIN

    candidate = shutil.which("node")
    if not candidate:
        for guess in (
            r"C:\Program Files\nodejs\node.exe",
            r"C:\Program Files (x86)\nodejs\node.exe",
            os.path.expandvars(r"%LOCALAPPDATA%\Programs\nodejs\node.exe"),
            os.path.expandvars(r"%ProgramFiles%\nodejs\node.exe"),
        ):
            if guess and Path(guess).exists():
                candidate = guess
                break

    _NODE_BIN = candidate
    _NODE_RESOLVED = True
    return _NODE_BIN


def sculta_available() -> bool:
    """True when the Node bridge and the Sculpta package are both present."""
    return bool(_node_binary()) and BRIDGE_SCRIPT.exists() and ENGINE_PKG.exists()


def compose_with_sculta(
    code: str,
    timeout: int = 90,
    unit: str = "m",
    want_png: bool = True,
    png_view: str = "iso",
    png_size: int = 640,
) -> Dict[str, Any]:
    """
    Run a Sculta-Pipe script through the engine and return the resulting GLB bytes.

    Returns a dict:
        { "ok": bool, "glb_bytes": bytes|None, "png_bytes": bytes|None, "tris": int,
          "parts": [...], "watertight": bool, "non_manifold": int, "error": str|None }
    """
    result: Dict[str, Any] = {
        "ok": False,
        "glb_bytes": None,
        "png_bytes": None,
        "tris": 0,
        "parts": [],
        "watertight": False,
        "non_manifold": 0,
        "error": None,
    }

    node = _node_binary()
    if not node:
        result["error"] = "node runtime not found"
        return result
    if not BRIDGE_SCRIPT.exists():
        result["error"] = "bridge script missing"
        return result

    with tempfile.TemporaryDirectory() as tmp_dir:
        out_path = Path(tmp_dir) / "sculta_scene.glb"
        png_path = Path(tmp_dir) / "sculta_preview.png"
        job = {
            "code": code,
            "out_glb": str(out_path),
            "unit": unit,
            "strict": True,
            "out_png": str(png_path) if want_png else None,
            "png_view": png_view,
            "png_size": png_size,
        }

        try:
            proc = subprocess.run(
                [node, str(BRIDGE_SCRIPT)],
                input=json.dumps(job).encode("utf-8"),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=timeout,
                cwd=str(BRIDGE_DIR),
            )
        except subprocess.TimeoutExpired:
            result["error"] = f"engine timeout after {timeout}s"
            return result
        except Exception as exc:  # pragma: no cover - environment dependent
            result["error"] = f"engine spawn failed: {exc}"
            return result

        stdout = (proc.stdout or b"").decode("utf-8", errors="ignore").strip()
        if not stdout:
            stderr = (proc.stderr or b"").decode("utf-8", errors="ignore").strip()
            result["error"] = f"engine produced no output{': ' + stderr[:240] if stderr else ''}"
            return result

        try:
            payload = json.loads(stdout.splitlines()[-1])
        except Exception:
            result["error"] = f"unparseable engine output: {stdout[:200]}"
            return result

        if not payload.get("ok"):
            result["error"] = str(payload.get("error", "engine rejected the script"))
            return result

        if not out_path.exists():
            result["error"] = "engine reported success but wrote no glb"
            return result

        data = out_path.read_bytes()
        if len(data) < 64:
            result["error"] = "engine produced an empty glb"
            return result

        png_data = None
        if want_png and png_path.exists():
            try:
                candidate = png_path.read_bytes()
                if len(candidate) > 64:
                    png_data = candidate
            except Exception:
                png_data = None

        result.update(
            ok=True,
            glb_bytes=data,
            png_bytes=png_data,
            tris=int(payload.get("tris", 0)),
            parts=list(payload.get("parts", [])),
            watertight=bool(payload.get("watertight", False)),
            non_manifold=int(payload.get("non_manifold", 0)),
            error=None,
        )
        return result
