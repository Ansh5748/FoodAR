// Shared constants for the DishLook v2 3D floor builder and booking preview.
// Object "kinds" mirror backend `models/floor.py` LAYOUT_KINDS.

export const LAYOUT_KINDS = [
  'table',
  'booth',
  'wall',
  'counter',
  'bar',
  'decor',
  'entrance',
  'pillar',
  'plant',
];

// Kinds that become bookable tables (mirror backend TABLE_KINDS).
export const TABLE_KINDS = ['table', 'booth'];

export const TABLE_SHAPES = ['round', 'square', 'rect', 'booth'];

// Palette shown in the builder's left rail.
export const PALETTE = [
  { kind: 'table', label: 'Round Table', shape: 'round', icon: 'circle', min_seats: 2, max_seats: 4, color: '#f59e0b' },
  { kind: 'table', label: 'Square Table', shape: 'square', icon: 'square', min_seats: 2, max_seats: 4, color: '#f59e0b' },
  { kind: 'table', label: 'Long Table', shape: 'rect', icon: 'rect', min_seats: 4, max_seats: 8, color: '#f59e0b' },
  { kind: 'booth', label: 'Booth', shape: 'booth', icon: 'booth', min_seats: 4, max_seats: 6, color: '#8b5cf6' },
  { kind: 'counter', label: 'Counter', icon: 'counter', color: '#a16207' },
  { kind: 'bar', label: 'Bar', icon: 'counter', color: '#0e7490' },
  { kind: 'wall', label: 'Wall', icon: 'wall', color: '#94a3b8' },
  { kind: 'pillar', label: 'Pillar', icon: 'pillar', color: '#cbd5e1' },
  { kind: 'plant', label: 'Plant', icon: 'plant', color: '#16a34a' },
  { kind: 'decor', label: 'Decor', icon: 'decor', color: '#ec4899' },
  { kind: 'entrance', label: 'Entrance', icon: 'door', color: '#22c55e' },
];

export const ZONE_PRESETS = ['Window', 'Patio', 'VIP', 'AC', 'Bar', 'Garden', 'Rooftop', 'Main Hall'];

export const PERK_PRESETS = ['Window view', 'Quiet corner', 'Near bar', 'Birthday friendly', 'Wheelchair access', 'Sunset view', 'Private'];

export const TABLE_STATUS_META = {
  free: { label: 'Free', color: '#22c55e' },
  held: { label: 'Held', color: '#f59e0b' },
  reserved: { label: 'Reserved', color: '#3b82f6' },
  occupied: { label: 'Occupied', color: '#ef4444' },
  cleaning: { label: 'Cleaning', color: '#eab308' },
  blocked: { label: 'Blocked', color: '#64748b' },
};

// Default dimensions used by both the 3D scene graph and the 2D map (in metres).
export const DEFAULTS = {
  table: { width: 1.2, depth: 1.2, height: 0.74, seatHeight: 0.45 },
  booth: { width: 2.2, depth: 1.6, height: 1.1 },
  counter: { width: 3.2, depth: 0.8, height: 1.05 },
  bar: { width: 4.0, depth: 0.9, height: 1.1 },
  wall: { width: 3.0, depth: 0.2, height: 2.6 },
  pillar: { width: 0.6, depth: 0.6, height: 2.6 },
  plant: { width: 0.7, depth: 0.7, height: 1.2 },
  decor: { width: 1.0, depth: 1.0, height: 1.0 },
  entrance: { width: 1.8, depth: 0.4, height: 0.1 },
};

// Lighting presets (day / evening) applied on both the client canvas and stored
// per floor so the backend can replay the same look.
export const LIGHTING_PRESETS = {
  day: { mode: 'day', ambient_intensity: 0.85, sun_intensity: 1.1, color: '#fff7ed', fog: false, bg: '#dbeafe' },
  evening: { mode: 'evening', ambient_intensity: 0.35, sun_intensity: 0.45, color: '#f59e0b', fog: true, bg: '#0f172a' },
};

export function defaultObjectFor(paletteItem, index = 0) {
  const dims = DEFAULTS[paletteItem.kind] || DEFAULTS.decor;
  return {
    id: `obj_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 7)}`,
    kind: paletteItem.kind,
    label: `${paletteItem.label} ${index + 1}`,
    table_id: null,
    position: { x: 0, y: 0, z: 0 },
    rotation: { x: 0, y: 0, z: 0 },
    scale: { x: 1, y: 1, z: 1 },
    geometry: { ...dims },
    color: paletteItem.color,
    zone: null,
    tags: [],
    shape: paletteItem.shape || null,
    min_seats: paletteItem.min_seats ?? null,
    max_seats: paletteItem.max_seats ?? null,
    combinable_with: [],
    perks: [],
  };
}

// Utility to clamp number inputs coming from the builder inspector.
export function toNum(value, fallback = 0) {
  const n = Number(value);
  return Number.isFinite(n) ? n : fallback;
}
