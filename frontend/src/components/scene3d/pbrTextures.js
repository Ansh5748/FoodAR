import {
  CanvasTexture,
  NoColorSpace,
  RepeatWrapping,
  SRGBColorSpace,
} from 'three';

// Deterministic PRNG for repeatable procedural surface synthesis (zero external files).
function mulberry32(seed) {
  let a = seed >>> 0;
  return function next() {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// Seamless periodic 2D value noise in [0, 1].
function makePeriodicNoise(gridSize, seed) {
  const rand = mulberry32(seed);
  const grid = new Float32Array(gridSize * gridSize);
  for (let i = 0; i < grid.length; i += 1) grid[i] = rand();
  return (u, v) => {
    const x = ((u % 1) + 1) % 1 * gridSize;
    const y = ((v % 1) + 1) % 1 * gridSize;
    const x0 = Math.floor(x) % gridSize;
    const y0 = Math.floor(y) % gridSize;
    const x1 = (x0 + 1) % gridSize;
    const y1 = (y0 + 1) % gridSize;
    const fx = x - Math.floor(x);
    const fy = y - Math.floor(y);
    const sx = fx * fx * (3 - 2 * fx);
    const sy = fy * fy * (3 - 2 * fy);
    const n00 = grid[y0 * gridSize + x0];
    const n10 = grid[y0 * gridSize + x1];
    const n01 = grid[y1 * gridSize + x0];
    const n11 = grid[y1 * gridSize + x1];
    const nx0 = n00 + (n10 - n00) * sx;
    const nx1 = n01 + (n11 - n01) * sx;
    return nx0 + (nx1 - nx0) * sy;
  };
}

function fbmPeriodic(u, v, octaves) {
  let sum = 0;
  let amp = 0.5;
  let norm = 0;
  for (let i = 0; i < octaves.length; i += 1) {
    sum += octaves[i](u, v) * amp;
    norm += amp;
    amp *= 0.5;
  }
  return sum / (norm || 1);
}

// Converts a seamless height buffer [0..1] into a tangent-space normal map.
function buildNormalCanvas(heightBuf, size, strength = 2.4) {
  const canvas = document.createElement('canvas');
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext('2d');
  const img = ctx.createImageData(size, size);
  const d = img.data;

  const at = (x, y) => {
    const wx = ((x % size) + size) % size;
    const wy = ((y % size) + size) % size;
    return heightBuf[wy * size + wx];
  };

  for (let y = 0; y < size; y += 1) {
    for (let x = 0; x < size; x += 1) {
      const tl = at(x - 1, y - 1);
      const t = at(x, y - 1);
      const tr = at(x + 1, y - 1);
      const l = at(x - 1, y);
      const r = at(x + 1, y);
      const bl = at(x - 1, y + 1);
      const b = at(x, y + 1);
      const br = at(x + 1, y + 1);

      const dx = (tr + 2 * r + br - (tl + 2 * l + bl)) * strength;
      const dy = (bl + 2 * b + br - (tl + 2 * t + tr)) * strength;
      const dz = 1.0;
      const inv = 1.0 / Math.hypot(dx, dy, dz);

      const idx = (y * size + x) * 4;
      d[idx] = Math.round((-dx * inv * 0.5 + 0.5) * 255);
      d[idx + 1] = Math.round((-dy * inv * 0.5 + 0.5) * 255);
      d[idx + 2] = Math.round((dz * inv * 0.5 + 0.5) * 255);
      d[idx + 3] = 255;
    }
  }
  ctx.putImageData(img, 0, 0);
  return canvas;
}

function buildGrayCanvas(buf, size, minV = 0, maxV = 1) {
  const canvas = document.createElement('canvas');
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext('2d');
  const img = ctx.createImageData(size, size);
  const d = img.data;
  for (let i = 0; i < buf.length; i += 1) {
    const val = Math.max(0, Math.min(255, Math.round((minV + buf[i] * (maxV - minV)) * 255)));
    const idx = i * 4;
    d[idx] = val;
    d[idx + 1] = val;
    d[idx + 2] = val;
    d[idx + 3] = 255;
  }
  ctx.putImageData(img, 0, 0);
  return canvas;
}

function buildRgbCanvas(rgbBuf, size) {
  const canvas = document.createElement('canvas');
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext('2d');
  const img = ctx.createImageData(size, size);
  img.data.set(rgbBuf);
  ctx.putImageData(img, 0, 0);
  return canvas;
}

function synthesizeCanvases(kind) {
  const size = 256;
  const n4 = makePeriodicNoise(4, 101);
  const n8 = makePeriodicNoise(8, 202);
  const n16 = makePeriodicNoise(16, 303);
  const n32 = makePeriodicNoise(32, 404);
  const n64 = makePeriodicNoise(64, 505);
  const octs = [n4, n8, n16, n32];

  const height = new Float32Array(size * size);
  const rough = new Float32Array(size * size);
  const albedo = new Uint8ClampedArray(size * size * 4);

  const setPixel = (i, r, g, b, hVal, rVal) => {
    const idx = i * 4;
    albedo[idx] = Math.max(0, Math.min(255, Math.round(r * 255)));
    albedo[idx + 1] = Math.max(0, Math.min(255, Math.round(g * 255)));
    albedo[idx + 2] = Math.max(0, Math.min(255, Math.round(b * 255)));
    albedo[idx + 3] = 255;
    height[i] = Math.max(0, Math.min(1, hVal));
    rough[i] = Math.max(0, Math.min(1, rVal));
  };

  if (kind === 'wood' || kind === 'deck') {
    const planks = kind === 'deck' ? 6 : 4;
    for (let y = 0; y < size; y += 1) {
      const v = y / size;
      const plankIdx = Math.floor(v * planks);
      const plankLocalV = (v * planks) % 1;
      const seamV = Math.min(plankLocalV, 1 - plankLocalV);
      const plankShift = ((plankIdx * 37) % 11) / 11;

      for (let x = 0; x < size; x += 1) {
        const u = x / size;
        const offsetU = (u + plankShift * 0.43) % 1;
        const endSeam = Math.min(offsetU, 1 - offsetU);
        const isGap = seamV < (kind === 'deck' ? 0.032 : 0.018) || endSeam < 0.008;

        const turb = fbmPeriodic(offsetU * 0.6, v * 2.2, octs);
        const ring = Math.sin((v * 26 + turb * 5.2 + plankShift * 4) * Math.PI) * 0.5 + 0.5;
        const fiber = n64(offsetU * 0.25, v * 6.0);
        const shade = isGap ? 0.54 : 0.84 + ring * 0.1 + fiber * 0.06 - plankShift * 0.06;
        const hVal = isGap ? 0.08 : 0.55 + ring * 0.25 + fiber * 0.18;
        const rVal = isGap ? 0.98 : 0.68 + (1 - ring) * 0.24;
        setPixel(y * size + x, shade, shade * 0.98, shade * 0.95, hVal, rVal);
      }
    }
    return {
      mapCanvas: buildRgbCanvas(albedo, size),
      normalCanvas: buildNormalCanvas(height, size, kind === 'deck' ? 3.2 : 2.1),
      roughCanvas: buildGrayCanvas(rough, size, 0.58, 1.0),
    };
  }

  if (kind === 'marble') {
    for (let y = 0; y < size; y += 1) {
      const v = y / size;
      for (let x = 0; x < size; x += 1) {
        const u = x / size;
        const warp = fbmPeriodic(u, v, [n4, n8, n16, n32]);
        const veinPrimary = Math.abs(Math.sin((u * 2.0 + v * 1.4 + warp * 2.6) * Math.PI));
        const veinSharp = Math.pow(veinPrimary, 0.28);
        const subVein = Math.pow(Math.abs(Math.sin((u * 5.0 - v * 3.0 + warp * 3.5) * Math.PI)), 0.18);
        const micro = n64(u * 2, v * 2);

        const lum = 0.76 + veinSharp * 0.16 + subVein * 0.05 + micro * 0.03;
        const hVal = 0.45 + veinSharp * 0.35 + micro * 0.1;
        const rVal = 0.56 + (1 - veinSharp) * 0.28 + micro * 0.08;
        setPixel(y * size + x, lum, lum * 0.995, lum * 0.985, hVal, rVal);
      }
    }
    return {
      mapCanvas: buildRgbCanvas(albedo, size),
      normalCanvas: buildNormalCanvas(height, size, 1.15),
      roughCanvas: buildGrayCanvas(rough, size, 0.52, 0.94),
    };
  }

  if (kind === 'tile' || kind === 'terrazzo' || kind === 'plaza') {
    const tiles = kind === 'plaza' ? 4 : 3;
    for (let y = 0; y < size; y += 1) {
      const v = y / size;
      const ty = Math.floor(v * tiles);
      const lv = (v * tiles) % 1;
      const dv = Math.min(lv, 1 - lv);
      for (let x = 0; x < size; x += 1) {
        const u = x / size;
        const tx = Math.floor(u * tiles);
        const lu = (u * tiles) % 1;
        const du = Math.min(lu, 1 - lu);
        const edgeDist = Math.min(du, dv);
        const groutW = kind === 'plaza' ? 0.035 : 0.022;
        const isGrout = edgeDist < groutW;
        const bevel = Math.min(1, Math.max(0, (edgeDist - groutW) / 0.03));

        const tileJitter = (((tx * 17 + ty * 31) % 9) / 9 - 0.5) * 0.05;
        const speck = n64(u * 4, v * 4);
        const chip = kind === 'terrazzo' && speck > 0.72 ? 0.1 : 0;
        const baseLum = isGrout ? 0.64 : 0.9 + tileJitter + (speck - 0.5) * 0.08 + chip;
        const hVal = isGrout ? 0.08 : 0.35 + bevel * 0.45 + speck * 0.15;
        const rVal = isGrout ? 0.98 : (kind === 'plaza' ? 0.76 : 0.64) + speck * 0.18;
        setPixel(y * size + x, baseLum, baseLum * 0.99, baseLum * 0.975, hVal, rVal);
      }
    }
    return {
      mapCanvas: buildRgbCanvas(albedo, size),
      normalCanvas: buildNormalCanvas(height, size, kind === 'plaza' ? 2.8 : 2.1),
      roughCanvas: buildGrayCanvas(rough, size, 0.55, 1.0),
    };
  }

  if (kind === 'fabric' || kind === 'carpet') {
    const freq = kind === 'carpet' ? 42 : 56;
    for (let y = 0; y < size; y += 1) {
      const v = y / size;
      for (let x = 0; x < size; x += 1) {
        const u = x / size;
        const warp = Math.sin(u * freq * Math.PI * 2) * 0.5 + 0.5;
        const weft = Math.sin(v * freq * Math.PI * 2) * 0.5 + 0.5;
        const checker = ((Math.floor(u * freq) + Math.floor(v * freq)) % 2) === 0 ? warp : weft;
        const fuzz = n32(u * 2, v * 2);

        let motif = 1.0;
        if (kind === 'carpet') {
          const border = Math.min(u, 1 - u, v, 1 - v);
          if (border > 0.06 && border < 0.11) motif = 1.08;
          else if (border > 0.14 && border < 0.16) motif = 0.88;
        }
        const lum = Math.min(1, (0.82 + checker * 0.12 + fuzz * 0.06) * motif);
        const hVal = 0.35 + checker * 0.45 + fuzz * 0.2;
        const rVal = 0.82 + (1 - checker) * 0.16;
        setPixel(y * size + x, lum, lum * 0.99, lum * 0.97, hVal, rVal);
      }
    }
    return {
      mapCanvas: buildRgbCanvas(albedo, size),
      normalCanvas: buildNormalCanvas(height, size, 1.9),
      roughCanvas: buildGrayCanvas(rough, size, 0.78, 1.0),
    };
  }

  if (kind === 'metal') {
    for (let y = 0; y < size; y += 1) {
      const v = y / size;
      const streak = n64(0.1, v * 8.0);
      for (let x = 0; x < size; x += 1) {
        const u = x / size;
        const micro = n32(u * 0.5, v * 6.0);
        const lum = 0.88 + streak * 0.07 + micro * 0.05;
        const hVal = 0.4 + streak * 0.4 + micro * 0.2;
        const rVal = 0.62 + streak * 0.32;
        setPixel(y * size + x, lum, lum, lum, hVal, rVal);
      }
    }
    return {
      mapCanvas: buildRgbCanvas(albedo, size),
      normalCanvas: buildNormalCanvas(height, size, 1.1),
      roughCanvas: buildGrayCanvas(rough, size, 0.58, 0.98),
    };
  }

  if (kind === 'water') {
    for (let y = 0; y < size; y += 1) {
      const v = y / size;
      for (let x = 0; x < size; x += 1) {
        const u = x / size;
        const w1 = Math.sin((u * 3 + v * 2) * Math.PI * 2);
        const w2 = Math.cos((u * 2 - v * 4) * Math.PI * 2);
        const w3 = fbmPeriodic(u * 2, v * 2, [n8, n16, n32]) * 2 - 1;
        const hVal = 0.5 + (w1 * 0.22 + w2 * 0.18 + w3 * 0.25);
        setPixel(y * size + x, 0.92, 0.97, 1.0, hVal, 0.12);
      }
    }
    return {
      mapCanvas: null,
      normalCanvas: buildNormalCanvas(height, size, 2.2),
      roughCanvas: null,
    };
  }

  // 'stone' | 'plaster' | 'sand' | 'grass'
  for (let y = 0; y < size; y += 1) {
    const v = y / size;
    for (let x = 0; x < size; x += 1) {
      const u = x / size;
      const base = fbmPeriodic(u, v, octs);
      const grain = n64(u * 2, v * 2);
      const ripple = kind === 'sand' ? Math.sin((u * 6 + base * 2) * Math.PI * 2) * 0.5 + 0.5 : 0;
      const lum = kind === 'grass'
        ? 0.78 + grain * 0.22
        : 0.84 + base * 0.1 + grain * 0.06;
      const hVal = kind === 'sand'
        ? 0.35 + ripple * 0.45 + grain * 0.15
        : base * 0.65 + grain * 0.35;
      const rVal = 0.74 + grain * 0.24;
      setPixel(y * size + x, lum, lum * 0.995, lum * 0.985, hVal, rVal);
    }
  }
  return {
    mapCanvas: buildRgbCanvas(albedo, size),
    normalCanvas: buildNormalCanvas(height, size, kind === 'sand' ? 2.4 : 1.75),
    roughCanvas: buildGrayCanvas(rough, size, 0.7, 1.0),
  };
}

const baseCanvasCache = new Map();
const textureCache = new Map();

function getBaseCanvases(kind) {
  const normKind = baseKindFor(kind);
  if (!baseCanvasCache.has(normKind)) {
    baseCanvasCache.set(normKind, synthesizeCanvases(normKind));
  }
  return baseCanvasCache.get(normKind);
}

function baseKindFor(kind) {
  switch (kind) {
    case 'wood':
    case 'deck':
    case 'marble':
    case 'tile':
    case 'terrazzo':
    case 'plaza':
    case 'fabric':
    case 'carpet':
    case 'metal':
    case 'water':
    case 'sand':
    case 'grass':
      return kind;
    case 'concrete':
    case 'plaster':
    case 'stone':
    default:
      return 'stone';
  }
}

function configureTexture(canvas, isSRGB, rx, ry) {
  const tex = new CanvasTexture(canvas);
  tex.wrapS = RepeatWrapping;
  tex.wrapT = RepeatWrapping;
  tex.repeat.set(rx, ry);
  tex.colorSpace = isSRGB ? SRGBColorSpace : NoColorSpace;
  tex.anisotropy = 8;
  tex.needsUpdate = true;
  return tex;
}

export function getPbrMaps(kind, repeat = [1, 1]) {
  if (typeof document === 'undefined' || !kind) return null;
  const rx = Math.max(0.1, Math.round((repeat[0] || 1) * 4) / 4);
  const ry = Math.max(0.1, Math.round((repeat[1] || 1) * 4) / 4);
  const normKind = baseKindFor(kind);
  const cacheKey = `${normKind}_${rx}_${ry}`;
  if (textureCache.has(cacheKey)) return textureCache.get(cacheKey);

  const canvases = getBaseCanvases(normKind);
  const set = {
    map: canvases.mapCanvas ? configureTexture(canvases.mapCanvas, true, rx, ry) : null,
    normalMap: canvases.normalCanvas ? configureTexture(canvases.normalCanvas, false, rx, ry) : null,
    roughnessMap: canvases.roughCanvas ? configureTexture(canvases.roughCanvas, false, rx, ry) : null,
  };
  textureCache.set(cacheKey, set);
  return set;
}

// Infers the best procedural PBR material family for a recipe part.
export function inferPbrKind(part, propId = '') {
  if (!part) return null;
  const opacity = part.opacity ?? 1;
  if (opacity < 0.88) return null; // Clear glass / champagne crystal / sheer fabric
  const rough = part.rough ?? 0.7;
  const metal = part.metal ?? 0.05;
  if (part.emissive && rough <= 0.35) return null; // Pure glowing bulbs / neon / LED strips

  const id = String(propId || '').toLowerCase();
  if (metal >= 0.45) return 'metal';
  if (/rug|carpet/.test(id)) return 'carpet';
  if (/marble|onyx|fountain|sculpture|reception|column|pillar|pool|podium|stone/.test(id)) return 'marble';
  if (/sofa|boucle|chesterfield|armchair|lounge|banquette|throne|ottoman|daybed|curtain|drape|sail|canopy|umbrella|awning/.test(id)) {
    return rough >= 0.75 ? 'fabric' : 'wood';
  }
  if (/wood|oak|walnut|teak|bistro|wishbone|live_edge|pergola|rattan|bamboo|partition|bookshelf|bar_counter|back_bar|slat|tray|bread/.test(id)) {
    return 'wood';
  }
  if (rough >= 0.84 && metal < 0.1) return 'fabric';
  if (rough <= 0.38 && metal < 0.35) return 'marble';
  if (rough <= 0.74 && metal < 0.25) return 'wood';
  return 'stone';
}

export function pbrRepeatForPart(part) {
  const s = part?.size || [1, 1, 1];
  if (part?.shape === 'extrude') {
    // ExtrudeGeometry uses world-meter UVs; keep grain crisp.
    return [1.5, 1.5];
  }
  const maxDim = Math.max(Math.abs(s[0] || 1), Math.abs(s[1] || 1), Math.abs(s[2] || 1));
  if (maxDim >= 3.0) return [2, 2];
  if (maxDim >= 1.5) return [1.5, 1.5];
  return [1, 1];
}

export function normalScaleForKind(kind) {
  switch (kind) {
    case 'wood':
    case 'deck':
      return [0.45, 0.45];
    case 'marble':
      return [0.22, 0.22];
    case 'tile':
    case 'terrazzo':
    case 'plaza':
      return [0.55, 0.55];
    case 'fabric':
    case 'carpet':
      return [0.5, 0.5];
    case 'metal':
      return [0.25, 0.25];
    case 'water':
      return [0.65, 0.65];
    default:
      return [0.35, 0.35];
  }
}
