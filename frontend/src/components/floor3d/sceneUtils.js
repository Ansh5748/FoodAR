// Geometry helpers shared by the 3D canvas and the 2D fallback map.

export function rotateY(lx, lz, ry) {
  const c = Math.cos(ry);
  const s = Math.sin(ry);
  return { x: c * lx + s * lz, z: -s * lx + c * lz };
}

export function dimsOf(obj) {
  const g = obj.geometry || {};
  return {
    width: Number(g.width) || 1.2,
    depth: Number(g.depth) || 1.2,
    height: Number(g.height) || 0.74,
    seatHeight: Number(g.seatHeight) || 0.45,
  };
}

// Number of chairs to draw for a table/booth (min_seats..max_seats, capped).
export function seatCountFor(obj) {
  const max = Number(obj.max_seats) || (obj.kind === 'booth' ? 6 : 4);
  return Math.max(0, Math.min(max, 8));
}

// World-space chair transforms around a table, returned as instances so the
// canvas can render them in a single draw call.
export function chairTransformsForObject(obj) {
  if (!['table', 'booth'].includes(obj.kind)) return [];
  const count = seatCountFor(obj);
  const { width, depth } = dimsOf(obj);
  const ry = Number(obj.rotation?.y) || 0;
  const px = Number(obj.position?.x) || 0;
  const pz = Number(obj.position?.z) || 0;

  if (obj.shape === 'rect') {
    // chairs along the two long edges
    const perSide = Math.ceil(count / 2);
    const out = [];
    for (let i = 0; i < count; i += 1) {
      const side = i < perSide ? 1 : -1;
      const idx = i < perSide ? i : i - perSide;
      const lx = -width / 2 + ((idx + 0.5) / perSide) * width;
      const lz = side * (depth / 2 + 0.32);
      const { x, z } = rotateY(lx, lz, ry);
      // Local +Z faces inward toward table
      out.push({ x: px + x, z: pz + z, ry: ry + (side > 0 ? Math.PI : 0) });
    }
    return out;
  }

  const radius = Math.max(width, depth) / 2 + 0.34;
  const out = [];
  for (let i = 0; i < count; i += 1) {
    const a = (i / count) * Math.PI * 2;
    const lx = Math.cos(a) * radius;
    const lz = Math.sin(a) * radius;
    const { x, z } = rotateY(lx, lz, ry);
    // Local +Z points inward toward table center
    out.push({ x: px + x, z: pz + z, ry: -a - Math.PI / 2 + ry });
  }
  return out;
}

// Seated guest figures clustered around a table for a given party size.
export function seatedFigureTransforms(obj, partySize) {
  const count = Math.max(0, Math.min(Number(partySize) || 0, seatCountFor(obj)));
  if (!count) return [];
  const { width, depth } = dimsOf(obj);
  const ry = Number(obj.rotation?.y) || 0;
  const px = Number(obj.position?.x) || 0;
  const pz = Number(obj.position?.z) || 0;
  const radius = Math.max(width, depth) / 2 + 0.28;
  const out = [];
  for (let i = 0; i < count; i += 1) {
    const a = (i / count) * Math.PI * 2;
    const { x, z } = rotateY(Math.cos(a) * radius, Math.sin(a) * radius, ry);
    out.push({ x: px + x, z: pz + z, ry: -a + ry, seated: true });
  }
  return out;
}

// Heatmap red->yellow->green ramp for the revenue/dwell overlay (0..1).
export function heatColor(intensity) {
  const t = Math.max(0, Math.min(1, Number(intensity) || 0));
  // green (low) -> amber -> red (high)
  const stops = [
    { t: 0, c: [34, 197, 94] },
    { t: 0.5, c: [234, 179, 8] },
    { t: 1, c: [239, 68, 68] },
  ];
  let a = stops[0];
  let b = stops[stops.length - 1];
  for (let i = 0; i < stops.length - 1; i += 1) {
    if (t >= stops[i].t && t <= stops[i + 1].t) {
      a = stops[i];
      b = stops[i + 1];
      break;
    }
  }
  const span = b.t - a.t || 1;
  const k = (t - a.t) / span;
  const c = a.c.map((v, i) => Math.round(v + (b.c[i] - v) * k));
  return `rgb(${c[0]}, ${c[1]}, ${c[2]})`;
}
