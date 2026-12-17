/**
 * Sculpta -> GLB bridge.
 *
 * Reads a single JSON job from stdin:
 *   { "code": "<Sculta-Pipe script>", "out_glb": "<abs path>", "unit": "m", "strict": true,
 *     "out_png": "<abs path>" (optional), "png_view": "iso", "png_size": 640 }
 *
 * Writes a single JSON result line to stdout:
 *   { "ok": true,  "tris": N, "parts": [...], "watertight": bool, "non_manifold": N,
 *     "size_bytes": N, "has_png": bool }
 *   { "ok": false, "error": "..." }
 *
 * All named scene parts are exported into ONE multi-node GLB (scene export).
 */
import { writeFile } from "node:fs/promises";

async function readStdin() {
  const chunks = [];
  for await (const chunk of process.stdin) chunks.push(chunk);
  return Buffer.concat(chunks).toString("utf8");
}

function emit(obj) {
  process.stdout.write(JSON.stringify(obj));
}

let job = null;
try {
  const raw = await readStdin();
  job = JSON.parse(raw);
} catch (err) {
  emit({ ok: false, error: `bridge: bad job json: ${String(err && err.message || err)}` });
  process.exit(0);
}

try {
  const { loadSculta } = await import("sculta-3d");

  const engine = await loadSculta();
  const session = engine.createSession();

  if (job.unit) {
    try { session.setUnit(job.unit); } catch (_) { /* keep default metres */ }
  }

  const strict = job.strict !== false;
  let obs;
  try {
    obs = session.eval(job.code, { strict });
  } catch (evalErr) {
    emit({ ok: false, error: `eval threw: ${String(evalErr && evalErr.message || evalErr)}` });
    process.exit(0);
  }

  if (!obs || obs.ok === false) {
    const warn = Array.isArray(obs && obs.warnings) ? obs.warnings.join("; ") : "";
    emit({ ok: false, error: `eval rejected${warn ? `: ${warn}` : ""}` });
    process.exit(0);
  }

  let bytes;
  try {
    bytes = session.exportSceneBytes("glb");
  } catch (expErr) {
    emit({ ok: false, error: `export threw: ${String(expErr && expErr.message || expErr)}` });
    process.exit(0);
  }

  if (!bytes || bytes.length < 64) {
    emit({ ok: false, error: "export produced an empty glb" });
    process.exit(0);
  }

  await writeFile(job.out_glb, Buffer.from(bytes));

  // Optional: render a real studio preview PNG of the whole scene.
  let hasPng = false;
  if (job.out_png) {
    try {
      const png = session.exportScenePngBytes(
        Number(job.png_size) || 640,
        String(job.png_view || "iso"),
      );
      if (png && png.length > 64) {
        await writeFile(job.out_png, Buffer.from(png));
        hasPng = true;
      }
    } catch (_) {
      hasPng = false;
    }
  }

  const parts = obs.parts || {};
  const names = Object.keys(parts);
  let tris = 0;
  let watertight = names.length > 0;
  let nonManifold = 0;
  for (const name of names) {
    const inv = parts[name] || {};
    tris += Number(inv.tris || 0);
    if (inv.watertight !== true) watertight = false;
    nonManifold += Number(inv.non_manifold_edges || 0);
  }

  emit({
    ok: true,
    tris,
    parts: names,
    watertight,
    non_manifold: nonManifold,
    size_bytes: bytes.length,
    has_png: hasPng,
  });
  process.exit(0);
} catch (err) {
  emit({ ok: false, error: `bridge: ${String(err && err.message || err)}` });
  process.exit(0);
}
