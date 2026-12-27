// Shared helpers for the DishLook v2 parametric 3D venue renderer.
// Mirrors the backend `dishlook.scene.v1` scene graph and `core/props.py`
// primitive recipe schema so a saved scene re-renders identically client-side.

import {
  Matrix4,
  Euler,
  Vector3,
  Quaternion,
  Vector2,
  Shape,
  LatheGeometry,
  ExtrudeGeometry,
} from 'three';

// Lighting presets keyed the same way as the backend (services/scene_templates.py).
export const LIGHTING_PRESETS = {
  sunny_morning: { mode: 'day', background: '#b8d9f8', sky_top: '#5fa4e6', sky_bottom: '#e8f3ff', ambient: 0.92, sun: 1.35, color: '#fff4e0', fog: true, fog_near: 36, fog_far: 95 },
  golden_hour: { mode: 'day', background: '#e8b382', sky_top: '#524a78', sky_bottom: '#f7c27d', ambient: 0.72, sun: 1.25, color: '#ffb347', fog: true, fog_near: 34, fog_far: 90 },
  warm_evening: { mode: 'evening', background: '#121a2d', sky_top: '#0b1224', sky_bottom: '#25304d', ambient: 0.48, sun: 0.55, color: '#fbbf24', fog: true, fog_near: 32, fog_far: 92 },
  nightclub: { mode: 'evening', background: '#0f0d24', sky_top: '#08061a', sky_bottom: '#231942', ambient: 0.36, sun: 0.35, color: '#c084fc', fog: true, fog_near: 30, fog_far: 86 },
  rainy_cozy: { mode: 'day', background: '#3b4b5c', sky_top: '#233040', sky_bottom: '#5c6f82', ambient: 0.62, sun: 0.55, color: '#93c5fd', fog: true, fog_near: 28, fog_far: 80 },
};

export const LIGHTING_OPTIONS = [
  { id: 'sunny_morning', label: 'Sunny Morning' },
  { id: 'golden_hour', label: 'Golden Hour' },
  { id: 'warm_evening', label: 'Warm Evening' },
  { id: 'nightclub', label: 'Nightclub Glow' },
  { id: 'rainy_cozy', label: 'Rainy Cozy' },
];

// Cinematic atmosphere, post-processing, volumetric, and reflection tuning per lighting preset.
export const SCENE_ATMOSPHERE = {
  sunny_morning: {
    exposure: 1.04,
    bloomStrength: 0.24,
    bloomRadius: 0.45,
    bloomThreshold: 0.96,
    volumetricColor: '#fff5dc',
    volumetricOpacity: 0.085,
    sunDirection: [0.42, 0.78, 0.46],
    reflectionStrength: 0.42,
    particleMode: 'dust',
    particleColor: '#fff7e0',
    grade: {
      contrast: 1.04,
      saturation: 1.06,
      vibrance: 0.14,
      temperature: 0.05,
      tint: 0.0,
      shadowTint: [0.95, 0.98, 1.04],
      highlightTint: [1.03, 1.01, 0.97],
      vignette: 0.16,
      grain: 0.012,
    },
  },
  golden_hour: {
    exposure: 1.06,
    bloomStrength: 0.48,
    bloomRadius: 0.62,
    bloomThreshold: 0.88,
    volumetricColor: '#ffb85c',
    volumetricOpacity: 0.15,
    sunDirection: [0.62, 0.36, 0.58],
    reflectionStrength: 0.62,
    particleMode: 'embers',
    particleColor: '#ffd485',
    grade: {
      contrast: 1.08,
      saturation: 1.1,
      vibrance: 0.2,
      temperature: 0.16,
      tint: 0.02,
      shadowTint: [0.92, 0.9, 1.04],
      highlightTint: [1.08, 0.99, 0.88],
      vignette: 0.24,
      grain: 0.015,
    },
  },
  warm_evening: {
    exposure: 1.08,
    bloomStrength: 0.56,
    bloomRadius: 0.68,
    bloomThreshold: 0.84,
    volumetricColor: '#ffd27d',
    volumetricOpacity: 0.125,
    sunDirection: [0.25, 0.82, 0.52],
    reflectionStrength: 0.82,
    particleMode: 'embers',
    particleColor: '#ffe09e',
    grade: {
      contrast: 1.1,
      saturation: 1.08,
      vibrance: 0.22,
      temperature: 0.11,
      tint: 0.01,
      shadowTint: [0.89, 0.93, 1.07],
      highlightTint: [1.07, 1.0, 0.9],
      vignette: 0.28,
      grain: 0.018,
    },
  },
  nightclub: {
    exposure: 1.12,
    bloomStrength: 0.78,
    bloomRadius: 0.76,
    bloomThreshold: 0.76,
    volumetricColor: '#c084fc',
    volumetricOpacity: 0.16,
    sunDirection: [0.0, 0.92, 0.35],
    reflectionStrength: 0.92,
    particleMode: 'club',
    particleColor: '#e879f9',
    grade: {
      contrast: 1.14,
      saturation: 1.18,
      vibrance: 0.28,
      temperature: -0.06,
      tint: 0.06,
      shadowTint: [0.86, 0.9, 1.12],
      highlightTint: [1.06, 0.94, 1.08],
      vignette: 0.34,
      grain: 0.02,
    },
  },
  rainy_cozy: {
    exposure: 1.02,
    bloomStrength: 0.44,
    bloomRadius: 0.58,
    bloomThreshold: 0.86,
    volumetricColor: '#93c5fd',
    volumetricOpacity: 0.1,
    sunDirection: [0.28, 0.84, 0.45],
    reflectionStrength: 0.88,
    particleMode: 'rain',
    particleColor: '#bae6fd',
    grade: {
      contrast: 1.07,
      saturation: 0.98,
      vibrance: 0.18,
      temperature: -0.09,
      tint: -0.02,
      shadowTint: [0.86, 0.96, 1.08],
      highlightTint: [1.05, 0.98, 0.92],
      vignette: 0.26,
      grain: 0.016,
    },
  },
};

export const DEFAULT_GRAPHICS_SETTINGS = {
  pbrTextures: true,
  instancing: true,
  reflections: true,
  bloom: true,
  volumetrics: true,
  colorGrading: true,
  particles: true,
};

// Table statuses shared with the operations floor map.
export const SCENE_TABLE_STATUS = {
  free: { label: 'Free', color: '#22c55e' },
  held: { label: 'Held', color: '#f59e0b' },
  reserved: { label: 'Reserved', color: '#3b82f6' },
  occupied: { label: 'Occupied', color: '#ef4444' },
  cleaning: { label: 'Cleaning', color: '#eab308' },
  blocked: { label: 'Blocked', color: '#64748b' },
};

// Occasion / ambiance tags available at booking time (with a small 3D marker).
export const OCCASION_TAGS = [
  { id: 'birthday', label: 'Birthday', marker: 'cake' },
  { id: 'anniversary', label: 'Anniversary', marker: 'flower' },
  { id: 'date_night', label: 'Date Night', marker: 'candle' },
  { id: 'business', label: 'Business', marker: null },
  { id: 'family', label: 'Family', marker: null },
  { id: 'quiet_corner', label: 'Quiet Corner', marker: null },
  { id: 'window', label: 'Window', marker: null },
  { id: 'outdoor', label: 'Outdoor', marker: null },
];

export const ACCESSIBILITY_FILTERS = [
  { id: 'wheelchair', label: 'Wheelchair-accessible table' },
  { id: 'ground_floor', label: 'Elevator / ground floor only' },
  { id: 'high_chair', label: 'High chair for kids' },
];

export const WAITER_REASONS = ['Water', 'Cutlery', 'Order help', 'Assistance', 'Bill'];

// ---- geometry helpers -----------------------------------------------------------
// `lathe` profile: a 2-tuple [radius, height] turned solid (vases, posts, plates,
// pedestal bases). The profile is revolved around Y and centred, mirroring how
// THREE.CylinderGeometry sits on origin so authored part positions stay valid.
export function latheProfile(part) {
  const s = part.size || [0.3, 0.5];
  const r = Math.max(Math.abs(s[0] ?? 0.3), 0.001);
  const h = Math.max(Math.abs(s[1] ?? 0.5), 0.001);
  // Slight end-rounding gives the "turned / lathed" look without extra cost.
  return [
    new Vector2(0, 0),
    new Vector2(r * 0.9, 0),
    new Vector2(r, h * 0.08),
    new Vector2(r, h * 0.92),
    new Vector2(r * 0.9, h),
    new Vector2(0, h),
  ];
}

// `extrude` profile: a 3-tuple [width, height, depth] bevelled slab (cushions,
// tufted panels, seats, counters). Produces a Shape (rounded rect) + options.
export function extrudeProfile(part) {
  const s = part.size || [1, 1, 0.5];
  const w = Math.max(Math.abs(s[0] ?? 1), 0.001);
  const h = Math.max(Math.abs(s[1] ?? 1), 0.001);
  const d = Math.max(Math.abs(s[2] ?? 0.5), 0.001);
  const r = Math.min(Math.min(w, h) * 0.14, 0.06);
  const shape = new Shape();
  shape.moveTo(-w / 2 + r, -h / 2);
  shape.lineTo(w / 2 - r, -h / 2);
  shape.quadraticCurveTo(w / 2, -h / 2, w / 2, -h / 2 + r);
  shape.lineTo(w / 2, h / 2 - r);
  shape.quadraticCurveTo(w / 2, h / 2, w / 2 - r, h / 2);
  shape.lineTo(-w / 2 + r, h / 2);
  shape.quadraticCurveTo(-w / 2, h / 2, -w / 2, h / 2 - r);
  shape.lineTo(-w / 2, -h / 2 + r);
  shape.quadraticCurveTo(-w / 2, -h / 2, -w / 2 + r, -h / 2);
  const bevel = Math.min(Math.min(w, h, d) * 0.12, 0.03);
  const options = {
    depth: Math.max(d - bevel * 2, 0.001),
    bevelEnabled: bevel > 0.0015,
    bevelThickness: bevel,
    bevelSize: bevel,
    bevelSegments: 2,
    curveSegments: 4,
  };
  return { shape, options };
}

// Build a THREE.BufferGeometry for the richer profile shapes, or null for the
// plain primitives (which are declared directly as r3f JSX elements).
export function profileGeometry(part) {
  if (part?.shape === 'lathe') {
    const g = new LatheGeometry(latheProfile(part), 20);
    g.center();
    return g;
  }
  if (part?.shape === 'extrude') {
    const { shape, options } = extrudeProfile(part);
    const g = new ExtrudeGeometry(shape, options);
    g.center();
    return g;
  }
  return null;
}

export function partGeometryArgs(part) {
  const s = part.size || [1, 1, 1];
  switch (part.shape) {
    case 'box':
      return ['box', [s[0] || 1, s[1] || 1, s[2] || 1]];
    case 'cylinder':
      return ['cylinder', [s[0] ?? 0.5, s[1] ?? s[0] ?? 0.5, s[2] ?? 1, 16]];
    case 'cone':
      return ['cone', [s[0] ?? 0.5, s[2] ?? s[1] ?? 1, 24]];
    case 'sphere':
      return ['sphere', [s[0] ?? 0.5, 16, 12]];
    case 'torus':
      return ['torus', [s[0] ?? 0.5, s[1] ?? 0.05, 8, 24]];
    case 'capsule':
      return ['capsule', [s[0] ?? 0.2, s[1] ?? 0.4, 4, 12]];
    case 'plane':
      return ['plane', [s[0] || 1, s[1] || 1]];
    case 'lathe':
      return ['lathe', []];
    case 'extrude':
      return ['extrude', []];
    default:
      return ['box', [s[0] || 1, s[1] || 1, s[2] || 1]];
  }
}

// Compose a THREE.Matrix4 from a position/rotation/scale triple.
export function matrixFrom(tr) {
  const m = new Matrix4();
  const pos = new Vector3(tr.x || 0, tr.y || 0, tr.z || 0);
  const rot = new Euler(tr.rx || 0, tr.ry || 0, tr.rz || 0);
  const scl = tr.s === undefined ? 1 : tr.s;
  const scale = new Vector3(
    tr.sx !== undefined ? tr.sx : scl,
    tr.sy !== undefined ? tr.sy : scl,
    tr.sz !== undefined ? tr.sz : scl,
  );
  m.compose(pos, new Quaternion().setFromEuler(rot), scale);
  return m;
}

// Group scene props by `prop_id` so each (prop, part) becomes a single
// InstancedMesh draw call instead of thousands of individual meshes.
export function groupPropsById(props = []) {
  const byId = new Map();
  props.forEach((p, index) => {
    const pid = p.prop_id;
    if (!pid) return;
    if (!byId.has(pid)) byId.set(pid, []);
    byId.get(pid).push({
      x: p.position?.x || 0,
      y: p.position?.y || 0,
      z: p.position?.z || 0,
      ry: p.rotation?.y || 0,
      s: p.scale?.x || 1,
      index,
    });
  });
  return byId;
}

// Deterministic ordered list of prop ids (used to allocate instanced buffers).
export function entriesFromMap(map) {
  return Array.from(map.entries()).map(([propId, transforms]) => ({ propId, transforms }));
}

// Cheap WebGL availability probe used for the 2D fallback.
export function hasWebGL() {
  try {
    const canvas = document.createElement('canvas');
    return !!(
      window.WebGLRenderingContext &&
      (canvas.getContext('webgl') || canvas.getContext('experimental-webgl'))
    );
  } catch (e) {
    return false;
  }
}

// ---- 2D canvas fallback ---------------------------------------------------------
// Draws a clean top-down schematic of the venue when WebGL is unavailable or the
// context is lost, so the guest/staff experience never dead-ends.
export function drawScene2D(ctx, canvas, scene, options = {}) {
  if (!ctx || !scene) return;
  const { highlightTableId = null, statusById = {}, markerTableIds = [] } = options;
  const dpr = Math.min(window.devicePixelRatio || 1, 1.5);
  const W = canvas.clientWidth || 640;
  const H = canvas.clientHeight || 420;
  canvas.width = W * dpr;
  canvas.height = H * dpr;
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, W, H);

  const size = scene.ground?.size || [20, 20];
  const pad = 28;
  const scale = Math.min((W - pad * 2) / size[0], (H - pad * 2) / size[1]);
  const cx = W / 2;
  const cy = H / 2;
  const toX = (x) => cx + x * scale;
  const toY = (z) => cy + z * scale;

  // Floor
  ctx.fillStyle = scene.ground?.color || '#8a7358';
  ctx.fillRect(toX(-size[0] / 2), toY(-size[1] / 2), size[0] * scale, size[1] * scale);
  ctx.strokeStyle = 'rgba(255,255,255,0.35)';
  ctx.lineWidth = 1;
  ctx.strokeRect(toX(-size[0] / 2), toY(-size[1] / 2), size[0] * scale, size[1] * scale);

  // Props (simplified dots)
  (scene.props || []).forEach((p) => {
    ctx.fillStyle = 'rgba(15,23,42,0.18)';
    ctx.beginPath();
    ctx.arc(toX(p.position?.x || 0), toY(p.position?.z || 0), 3, 0, Math.PI * 2);
    ctx.fill();
  });

  // Tables
  (scene.tables || []).forEach((t) => {
    const status = statusById[t.id] || 'free';
    const meta = SCENE_TABLE_STATUS[status] || SCENE_TABLE_STATUS.free;
    const r = (t.shape === 'rect' ? 14 : 10);
    const x = toX(t.position?.x || 0);
    const y = toY(t.position?.z || 0);
    ctx.fillStyle = meta.color;
    ctx.globalAlpha = 0.9;
    ctx.beginPath();
    ctx.arc(x, y, r, 0, Math.PI * 2);
    ctx.fill();
    ctx.globalAlpha = 1;
    if (highlightTableId === t.id) {
      ctx.strokeStyle = '#fb923c';
      ctx.lineWidth = 3;
      ctx.beginPath();
      ctx.arc(x, y, r + 4, 0, Math.PI * 2);
      ctx.stroke();
    }
    if (markerTableIds.includes(t.id)) {
      ctx.fillStyle = '#facc15';
      ctx.beginPath();
      ctx.arc(x + r - 2, y - r + 2, 4, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.fillStyle = '#fff';
    ctx.font = 'bold 9px sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(t.label || '', x, y);
  });

  // Reception + entry markers
  const rec = scene.reception?.position;
  if (rec) {
    ctx.fillStyle = '#3b82f6';
    ctx.fillRect(toX(rec.x) - 6, toY(rec.z) - 6, 12, 12);
  }
  const entry = scene.entry?.position;
  if (entry) {
    ctx.fillStyle = '#22c55e';
    ctx.beginPath();
    ctx.moveTo(toX(entry.x), toY(entry.z) - 8);
    ctx.lineTo(toX(entry.x) - 7, toY(entry.z) + 6);
    ctx.lineTo(toX(entry.x) + 7, toY(entry.z) + 6);
    ctx.closePath();
    ctx.fill();
  }

  ctx.fillStyle = 'rgba(255,255,255,0.75)';
  ctx.font = '11px sans-serif';
  ctx.textAlign = 'left';
  ctx.fillText('2D floor fallback', 10, 18);
}
