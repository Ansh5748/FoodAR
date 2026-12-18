import React, { useState, useEffect, useCallback, useMemo, useRef } from 'react';
import { useParams, Link } from 'react-router-dom';
import axios from 'axios';
import { toast } from 'sonner';
import {
  Plus,
  Save,
  Sun,
  Moon,
  Trash2,
  Copy,
  RotateCw,
  ArrowLeft,
  QrCode,
  Flame,
  Users,
  Wrench,
  LayoutGrid,
  Boxes,
  Merge,
  Split,
  Eye,
  EyeOff,
  Grid2x2,
  Undo2,
  Redo2,
  Magnet,
  Search,
} from 'lucide-react';

import { Button } from '../ui/button';
import { Card, CardContent } from '../ui/card';
import { Input } from '../ui/input';
import { Label } from '../ui/label';
import { Badge } from '../ui/badge';
import { Switch } from '../ui/switch';
import { Tabs, TabsList, TabsTrigger, TabsContent } from '../ui/tabs';
import { Select, SelectTrigger, SelectValue, SelectContent, SelectItem } from '../ui/select';
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
} from '../ui/dialog';
import { cn } from '../../lib/utils';

import FloorCanvas from './FloorCanvas';
import Floor2DMap from './Floor2DMap';
import VenueStudio from '../scene3d/VenueStudio';
import {
  PALETTE,
  TABLE_KINDS,
  TABLE_SHAPES,
  ZONE_PRESETS,
  PERK_PRESETS,
  LIGHTING_PRESETS,
  TABLE_STATUS_META,
  defaultObjectFor,
  toNum,
} from './constants';
import { heatColor, seatCountFor } from './sceneUtils';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

const KIND_ICON = {
  circle: 'M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20Z',
  square: 'M4 4h16v16H4z',
  rect: 'M2 7h20v10H2z',
  booth: 'M3 5h18v6H3zM3 13h8v6H3zM13 13h8v6h-8z',
  counter: 'M3 8h18v3H3zM5 11h2v9H5zM17 11h2v9h-2z',
  wall: 'M3 4h18v4H3zM3 12h18v4H3z',
  pillar: 'M8 4h8v16H8z',
  plant: 'M12 3a5 5 0 0 1 3 9v9H9v-9a5 5 0 0 1 3-9Z',
  decor: 'M12 2 15 9l7 1-5 5 1 7-6-3-6 3 1-7-5-5 7-1z',
  door: 'M5 3h14v18H5zM14 12h1',
};

function KindGlyph({ icon, className = 'h-4 w-4' }) {
  return (
    <svg viewBox="0 0 24 24" className={className} fill="none" stroke="currentColor" strokeWidth="1.6">
      <path d={KIND_ICON[icon] || KIND_ICON.square} />
    </svg>
  );
}

function Chip({ active, onClick, children }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={cn(
        'rounded-full border px-3 py-1 text-xs transition-colors',
        active
          ? 'border-orange-500 bg-orange-500 text-white'
          : 'border-slate-200 bg-white text-slate-600 hover:border-orange-300'
      )}
    >
      {children}
    </button>
  );
}

export default function FloorBuilder() {
  const { restaurantId } = useParams();

  const [mode, setMode] = useState('studio');
  const [floors, setFloors] = useState([]);
  const [activeFloorId, setActiveFloorId] = useState(null);
  const [objects, setObjects] = useState([]);
  const [zones, setZones] = useState([]);
  const [gridSize, setGridSize] = useState(20);
  const [lightMode, setLightMode] = useState('day');
  const [background, setBackground] = useState(null);
  const [tables, setTables] = useState([]);

  const [selectedId, setSelectedId] = useState(null);
  const [markedIds, setMarkedIds] = useState([]);
  const [snap, setSnap] = useState(true);
  const [draggingId, setDraggingId] = useState(null);
  const [is2D, setIs2D] = useState(false);
  const [showLabels, setShowLabels] = useState(true);
  const [heatmap, setHeatmap] = useState(false);
  const [heatData, setHeatData] = useState({});
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [showQR, setShowQR] = useState(false);
  const [qrItems, setQrItems] = useState([]);
  const [mergeSelection, setMergeSelection] = useState([]);
  const [newZone, setNewZone] = useState('');

  // Shared 241+ Venue Studio object catalog available directly inside Layout mode.
  const [propCatalog, setPropCatalog] = useState([]);
  const [propGroups, setPropGroups] = useState([]);
  const [propSearch, setPropSearch] = useState('');
  const [propCategory, setPropCategory] = useState('all');
  const [paletteTab, setPaletteTab] = useState('studio');

  // Undo / redo stack over the layout's editable objects.
  const objectsRef = useRef(objects);
  const historyRef = useRef([]);
  const futureRef = useRef([]);
  const [canUndo, setCanUndo] = useState(false);
  const [canRedo, setCanRedo] = useState(false);

  useEffect(() => {
    objectsRef.current = objects;
  }, [objects]);

  const snapshot = useCallback(() => {
    historyRef.current.push(objectsRef.current);
    if (historyRef.current.length > 60) historyRef.current.shift();
    futureRef.current = [];
    setCanUndo(true);
    setCanRedo(false);
  }, []);

  const undo = useCallback(() => {
    const prev = historyRef.current.pop();
    if (!prev) return;
    futureRef.current.push(objectsRef.current);
    setObjects(prev);
    setSelectedId(null);
    setMarkedIds([]);
    setCanUndo(historyRef.current.length > 0);
    setCanRedo(true);
  }, []);

  const redo = useCallback(() => {
    const next = futureRef.current.pop();
    if (!next) return;
    historyRef.current.push(objectsRef.current);
    setObjects(next);
    setSelectedId(null);
    setMarkedIds([]);
    setCanUndo(true);
    setCanRedo(futureRef.current.length > 0);
  }, []);

  const gridStep = useMemo(() => Math.max(0.25, gridSize / 40), [gridSize]);
  const snapValue = useCallback(
    (v) => (snap ? Math.round(v / gridStep) * gridStep : Math.round(v * 100) / 100),
    [snap, gridStep]
  );

  const selected = useMemo(() => objects.find((o) => o.id === selectedId) || null, [objects, selectedId]);
  const statusById = useMemo(() => {
    const map = {};
    tables.forEach((t) => {
      map[t.id] = t.status;
    });
    return map;
  }, [tables]);

  const lighting = LIGHTING_PRESETS[lightMode];

  // ---- data loading ----------------------------------------------------------
  const loadTables = useCallback(
    async (floorId) => {
      try {
        const res = await axios.get(`${API}/v2/restaurants/${restaurantId}/tables`, { params: { floor_id: floorId } });
        setTables(res.data);
      } catch (err) {
        setTables([]);
      }
    },
    [restaurantId]
  );

  const loadFloor = useCallback(
    async (floorId) => {
      try {
        const res = await axios.get(`${API}/v2/floors/${floorId}`);
        setObjects(res.data.objects || []);
        setZones(res.data.zones || []);
        setGridSize(res.data.grid_size || 20);
        setLightMode(res.data.lighting?.mode === 'evening' ? 'evening' : 'day');
        setBackground(res.data.background_color || null);
        setSelectedId(null);
        await loadTables(floorId);
      } catch (err) {
        toast.error(err.response?.data?.detail || 'Failed to load floor');
      }
    },
    [loadTables]
  );

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [floorsRes, propsRes] = await Promise.allSettled([
          axios.get(`${API}/v2/restaurants/${restaurantId}/floors`),
          axios.get(`${API}/v2/scene/props`, { params: { include_parts: true } }),
        ]);
        if (cancelled) return;
        if (floorsRes.status === 'fulfilled') {
          setFloors(floorsRes.value.data);
          if (floorsRes.value.data.length) {
            setActiveFloorId(floorsRes.value.data[0].id);
          }
        } else {
          toast.error(floorsRes.reason?.response?.data?.detail || 'Failed to load floors');
        }
        if (propsRes.status === 'fulfilled') {
          setPropCatalog(propsRes.value.data.props || []);
          setPropGroups(propsRes.value.data.groups || []);
        }
      } catch (err) {
        toast.error('Failed to load floor builder data');
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [restaurantId]);

  useEffect(() => {
    if (activeFloorId) loadFloor(activeFloorId);
  }, [activeFloorId, loadFloor]);

  useEffect(() => {
    if (!draggingId) return undefined;
    const end = () => setDraggingId(null);
    window.addEventListener('pointerup', end);
    return () => window.removeEventListener('pointerup', end);
  }, [draggingId]);

  useEffect(() => {
    if (!heatmap || !activeFloorId) return;
    (async () => {
      try {
        const res = await axios.get(`${API}/v2/restaurants/${restaurantId}/tables/heatmap`, { params: { days: 30 } });
        const map = {};
        res.data.tables.forEach((t) => {
          map[t.table_id] = { intensity: t.intensity, bookings: t.bookings, guests: t.guests };
        });
        setHeatData(map);
      } catch (err) {
        toast.error('Failed to load heatmap (needs analytics permission)');
        setHeatmap(false);
      }
    })();
  }, [heatmap, activeFloorId, restaurantId]);

  const propCatalogById = useMemo(() => {
    const map = {};
    propCatalog.forEach((p) => { map[p.id] = p; });
    return map;
  }, [propCatalog]);

  const filteredProps = useMemo(
    () =>
      propCatalog.filter((p) => {
        if (propCategory !== 'all' && p.category !== propCategory) return false;
        if (propSearch && !`${p.name} ${p.id} ${(p.tags || []).join(' ')}`.toLowerCase().includes(propSearch.toLowerCase())) return false;
        return true;
      }),
    [propCatalog, propCategory, propSearch],
  );

  // Maps any of the 241+ Venue Studio props into a LayoutObject that persists
  // its `meta.prop_id` and renders its real multi-part 3D recipe in FloorCanvas.
  const addStudioProp = (prop) => {
    snapshot();
    const cat = prop.category || '';
    let kind = 'decor';
    let shape = null;
    if (cat === 'tables' && (prop.seats || 0) > 0) {
      kind = 'table';
      shape = /round|bistro|cocktail|high_top/i.test(prop.id) ? 'round' : 'rect';
    } else if ((cat === 'sofa' || /booth|banquette/i.test(prop.id)) && (prop.seats || 0) > 0) {
      kind = 'booth';
      shape = 'booth';
    } else if (cat === 'bar') {
      kind = 'bar';
    } else if (cat === 'wayfinding' && /reception|podium/i.test(prop.id)) {
      kind = 'counter';
    } else if (cat === 'nature') {
      kind = 'plant';
    } else if (/gate|arch/i.test(prop.id)) {
      kind = 'entrance';
    } else if (/wall|screen|jaali|partition/i.test(prop.id)) {
      kind = 'wall';
    } else if (/column|pillar/i.test(prop.id)) {
      kind = 'pillar';
    }

    const n = objects.length;
    const fp = prop.footprint || { w: 1.2, d: 1.2, h: 1.0 };
    const seats = Number(prop.seats) || 0;
    const item = {
      id: `obj_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 7)}`,
      kind,
      label: prop.name,
      table_id: null,
      position: { x: snapValue(((n % 5) - 2) * 2.2), y: 0, z: snapValue((Math.floor(n / 5) % 5 - 2) * 2.2) },
      rotation: { x: 0, y: 0, z: 0 },
      scale: { x: 1, y: 1, z: 1 },
      geometry: { width: Number(fp.w) || 1.2, depth: Number(fp.d) || 1.2, height: Number(fp.h) || 1.0 },
      color: kind === 'table' ? '#f59e0b' : kind === 'booth' ? '#8b5cf6' : '#64748b',
      zone: null,
      tags: prop.tags || [],
      shape,
      min_seats: seats > 0 ? Math.max(1, seats - 2) : null,
      max_seats: seats > 0 ? seats : null,
      combinable_with: [],
      perks: [],
      meta: { prop_id: prop.id, category: cat },
    };
    setObjects((prev) => [...prev, item]);
    setSelectedId(item.id);
    toast.success(`Added ${prop.name}`);
  };

  // ---- object mutations ------------------------------------------------------
  const addObject = (paletteItem) => {
    snapshot();
    const item = defaultObjectFor(
      paletteItem,
      objects.filter((o) => o.kind === paletteItem.kind).length
    );
    // stagger placements so new objects do not stack on the origin
    const n = objects.length;
    item.position = { x: snapValue(((n % 5) - 2) * 2), y: 0, z: snapValue((Math.floor(n / 5) % 5 - 2) * 2) };
    setObjects((prev) => [...prev, item]);
    setSelectedId(item.id);
  };

  const updateObject = (id, patch) => {
    setObjects((prev) => prev.map((o) => (o.id === id ? { ...o, ...patch } : o)));
  };

  const deleteObject = (id) => {
    snapshot();
    setObjects((prev) => prev.filter((o) => o.id !== id));
    if (selectedId === id) setSelectedId(null);
    setMarkedIds((prev) => prev.filter((x) => x !== id));
  };

  const deleteMarked = () => {
    if (!markedIds.length) return;
    snapshot();
    setObjects((prev) => prev.filter((o) => !markedIds.includes(o.id)));
    if (markedIds.includes(selectedId)) setSelectedId(null);
    setMarkedIds([]);
    toast.success(`Deleted ${markedIds.length} object${markedIds.length === 1 ? '' : 's'}`);
  };

  // Shift-click toggles an object into the multi-select "marked" set.
  const handleSelect = (id, event) => {
    if (event?.shiftKey) {
      setMarkedIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
      return;
    }
    setMarkedIds([]);
    setSelectedId(id);
  };

  const beginDrag = (id) => {
    snapshot();
    setDraggingId(id);
  };

  const duplicateObject = (id) => {
    const src = objects.find((o) => o.id === id);
    if (!src) return;
    snapshot();
    const copy = JSON.parse(JSON.stringify(src));
    copy.id = `obj_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 6)}`;
    copy.table_id = null;
    copy.label = `${src.label} copy`;
    copy.position = { ...src.position, x: snapValue(toNum(src.position?.x) + 1.5) };
    setObjects((prev) => [...prev, copy]);
    setSelectedId(copy.id);
  };

  const rotateObject = (id, deg, { record = true } = {}) => {
    const obj = objects.find((o) => o.id === id);
    if (!obj) return;
    if (record) snapshot();
    const rad = ((obj.rotation?.y || 0) + (deg * Math.PI) / 180) % (Math.PI * 2);
    updateObject(id, { rotation: { ...obj.rotation, y: rad } });
  };

  const moveObject = (x, z) => {
    if (!draggingId) return;
    updateObject(draggingId, {
      position: { ...(objects.find((o) => o.id === draggingId)?.position || {}), x: snapValue(x), z: snapValue(z) },
    });
  };

  const patchSelected = (patch) => selected && updateObject(selected.id, patch);

  const togglePerk = (perk) => {
    if (!selected) return;
    const perks = selected.perks || [];
    patchSelected({ perks: perks.includes(perk) ? perks.filter((p) => p !== perk) : [...perks, perk] });
  };

  // Keyboard: Q/E rotate · Delete removes selection · ⌘/Ctrl+Z / Shift+Z history.
  useEffect(() => {
    const onKey = (e) => {
      const tag = (e.target?.tagName || '').toLowerCase();
      if (tag === 'input' || tag === 'textarea' || e.target?.isContentEditable) return;
      const mod = e.ctrlKey || e.metaKey;
      if (mod && e.key.toLowerCase() === 'z') {
        e.preventDefault();
        if (e.shiftKey) redo();
        else undo();
        return;
      }
      if (mod && e.key.toLowerCase() === 'y') {
        e.preventDefault();
        redo();
        return;
      }
      if (!selectedId) return;
      if (e.key === 'q' || e.key === 'Q') {
        e.preventDefault();
        rotateObject(selectedId, -15);
      } else if (e.key === 'e' || e.key === 'E') {
        e.preventDefault();
        rotateObject(selectedId, 15);
      } else if (e.key === 'Delete' || e.key === 'Backspace') {
        e.preventDefault();
        if (markedIds.length) deleteMarked();
        else deleteObject(selectedId);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [selectedId, markedIds, undo, redo]);

  // ---- floors ----------------------------------------------------------------
  const createFloor = async () => {
    try {
      const res = await axios.post(`${API}/v2/restaurants/${restaurantId}/floors`, {
        restaurant_id: restaurantId,
        name: `Floor ${floors.length + 1}`,
        level: floors.length,
        grid_size: 20,
        lighting: { mode: 'day' },
      });
      setFloors((prev) => [...prev, res.data]);
      setActiveFloorId(res.data.id);
      toast.success('Floor created');
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to create floor');
    }
  };

  const addZone = () => {
    const name = newZone.trim();
    if (!name || zones.some((z) => z.name.toLowerCase() === name.toLowerCase())) return;
    setZones((prev) => [...prev, { id: name.toLowerCase().replace(/\s+/g, '_'), name, tags: [], color: null }]);
    setNewZone('');
  };

  const saveLayout = async () => {
    if (!activeFloorId) return;
    setSaving(true);
    try {
      const res = await axios.put(`${API}/v2/floors/${activeFloorId}/layout`, {
        objects,
        grid_size: gridSize,
        lighting: {
          mode: lightMode,
          ambient_intensity: lighting.ambient_intensity,
          sun_intensity: lighting.sun_intensity,
          fog: lighting.fog,
        },
        background_color: background,
        zones,
      });
      const fresh = res.data.floor;
      setObjects(fresh.objects || objects);
      await loadTables(activeFloorId);
      const sync = res.data.sync || {};
      toast.success(`Layout saved · ${sync.created || 0} new, ${sync.updated || 0} updated tables`);
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to save layout');
    } finally {
      setSaving(false);
    }
  };

  // ---- table ops -------------------------------------------------------------
  const toggleMaintenance = async (table) => {
    try {
      const res = await axios.post(`${API}/v2/tables/${table.id}/maintenance`, null, {
        params: { enabled: !table.maintenance },
      });
      setTables((prev) => prev.map((t) => (t.id === table.id ? res.data : t)));
      toast.success(res.data.maintenance ? 'Table blocked for maintenance' : 'Table released');
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to update table');
    }
  };

  const mergeTables = async () => {
    if (mergeSelection.length < 2) {
      toast.error('Select at least two tables to merge');
      return;
    }
    const [primary, ...others] = mergeSelection;
    try {
      const res = await axios.post(`${API}/v2/restaurants/${restaurantId}/tables/merge`, {
        restaurant_id: restaurantId,
        primary_table_id: primary,
        table_ids: others,
      });
      toast.success(`Merged into ${res.data.label}`);
      setMergeSelection([]);
      await loadTables(activeFloorId);
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Merge failed');
    }
  };

  const splitTable = async (tableId) => {
    try {
      await axios.post(`${API}/v2/tables/${tableId}/split`);
      toast.success('Table split');
      await loadTables(activeFloorId);
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Split failed');
    }
  };

  const openQRSheet = async () => {
    try {
      const res = await axios.get(`${API}/v2/restaurants/${restaurantId}/tables/qr-sheet`, {
        params: { floor_id: activeFloorId },
      });
      setQrItems(res.data.tables || []);
      setShowQR(true);
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to build QR sheet');
    }
  };

  const printQRSheet = () => {
    const win = window.open('', '_blank');
    if (!win) return;
    const cards = qrItems
      .map(
        (t) => `
      <div class="card">
        <img src="${t.qr_image}" alt="${t.label}" />
        <div class="label">${t.label}</div>
        <div class="sub">${t.zone || ''} ${t.max_seats ? `· ${t.max_seats} seats` : ''}</div>
      </div>`
      )
      .join('');
    win.document.write(`<html><head><title>Table QR Sheet</title>
      <style>
        body{font-family:system-ui,sans-serif;padding:24px}
        h1{font-size:18px;margin-bottom:16px}
        .grid{display:grid;grid-template-columns:repeat(3,1fr);gap:16px}
        .card{border:1px solid #e2e8f0;border-radius:12px;padding:12px;text-align:center}
        .card img{width:100%;max-width:200px}
        .label{font-weight:700;margin-top:8px}
        .sub{color:#64748b;font-size:12px}
      </style></head><body>
      <h1>DishLook · Table QR Sheet</h1>
      <div class="grid">${cards}</div>
      </body></html>`);
    win.document.close();
    win.focus();
    win.print();
  };

  const viewPreset = useMemo(() => {
    if (!selected || !['table', 'booth'].includes(selected.kind)) return null;
    return { target: [selected.position?.x || 0, 0.8, selected.position?.z || 0], position: [selected.position?.x || 0, 1.6, (selected.position?.z || 0) + 2.4] };
  }, [selected]);

  // ---- render ----------------------------------------------------------------
  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50">
        <div className="h-10 w-10 animate-spin rounded-full border-b-2 border-orange-600" />
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-100">
      <div className="mx-auto max-w-[1600px] px-4 py-4">
        {/* Header: identity + mode switcher */}
        <div className="mb-4 flex flex-wrap items-center gap-3 rounded-2xl bg-white p-3 shadow-sm">
          <Button variant="ghost" size="sm" asChild>
            <Link to={`/restaurant/${restaurantId}/analytics`}>
              <ArrowLeft className="h-4 w-4" /> Back
            </Link>
          </Button>
          <div className="flex items-center gap-2">
            <LayoutGrid className="h-4 w-4 text-orange-600" />
            <span className="text-sm font-semibold text-slate-700">3D Floor Builder</span>
          </div>

          <div className="flex items-center rounded-lg border bg-white p-0.5">
            <Button variant={mode === 'layout' ? 'default' : 'ghost'} size="sm" onClick={() => setMode('layout')}>
              <LayoutGrid className="h-4 w-4" /> Layout
            </Button>
            <Button variant={mode === 'studio' ? 'default' : 'ghost'} size="sm" onClick={() => setMode('studio')}>
              <Boxes className="h-4 w-4" /> Venue Studio
            </Button>
          </div>
          <span className="hidden text-xs text-slate-400 lg:inline">
            {mode === 'layout'
              ? 'Operational floor plan · tables, QR codes & zones'
              : 'Immersive 3D world · 2 slots, parametric templates & props'}
          </span>
        </div>

        {mode === 'studio' ? (
          <VenueStudio restaurantId={restaurantId} />
        ) : (
          <>
            {/* Toolbar */}
            <div className="mb-4 flex flex-wrap items-center gap-3 rounded-2xl bg-white p-3 shadow-sm">
              <Select value={activeFloorId || ''} onValueChange={setActiveFloorId}>
                <SelectTrigger className="w-[160px]">
                  <SelectValue placeholder="Select floor" />
                </SelectTrigger>
                <SelectContent>
                  {floors.map((f) => (
                    <SelectItem key={f.id} value={f.id}>
                      {f.name} (L{f.level})
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <Button variant="outline" size="sm" onClick={createFloor}>
                <Plus className="h-4 w-4" /> Floor
              </Button>

              <div className="ml-auto flex flex-wrap items-center gap-2">
                <div className="flex items-center rounded-lg border bg-white p-0.5">
                  <Button variant="ghost" size="sm" onClick={undo} disabled={!canUndo} title="Undo (Ctrl+Z)">
                    <Undo2 className="h-4 w-4" />
                  </Button>
                  <Button variant="ghost" size="sm" onClick={redo} disabled={!canRedo} title="Redo (Ctrl+Shift+Z)">
                    <Redo2 className="h-4 w-4" />
                  </Button>
                </div>
                <Button
                  variant={snap ? 'default' : 'outline'}
                  size="sm"
                  onClick={() => setSnap((v) => !v)}
                  title="Snap to grid / walls / tables"
                >
                  <Magnet className="h-4 w-4" /> Snap
                </Button>
                {markedIds.length > 0 && (
                  <Button variant="destructive" size="sm" onClick={deleteMarked}>
                    <Trash2 className="h-4 w-4" /> Delete {markedIds.length}
                  </Button>
                )}

                <div className="flex items-center rounded-lg border bg-white p-0.5">
                  <Button
                    variant={lightMode === 'day' ? 'default' : 'ghost'}
                    size="sm"
                    onClick={() => setLightMode('day')}
                  >
                    <Sun className="h-4 w-4" /> Day
                  </Button>
                  <Button
                    variant={lightMode === 'evening' ? 'default' : 'ghost'}
                    size="sm"
                    onClick={() => setLightMode('evening')}
                  >
                    <Moon className="h-4 w-4" /> Evening
                  </Button>
                </div>

                <Button variant={is2D ? 'default' : 'outline'} size="sm" onClick={() => setIs2D((v) => !v)}>
                  <Grid2x2 className="h-4 w-4" /> {is2D ? '3D view' : '2D map'}
                </Button>
                <Button
                  variant={showLabels ? 'outline' : 'ghost'}
                  size="sm"
                  onClick={() => setShowLabels((v) => !v)}
                  title="Toggle labels"
                >
                  {showLabels ? <Eye className="h-4 w-4" /> : <EyeOff className="h-4 w-4" />}
                </Button>
                <Button variant={heatmap ? 'default' : 'outline'} size="sm" onClick={() => setHeatmap((v) => !v)}>
                  <Flame className="h-4 w-4" /> Heatmap
                </Button>
                <Button variant="outline" size="sm" onClick={openQRSheet} disabled={!activeFloorId}>
                  <QrCode className="h-4 w-4" /> QR sheet
                </Button>
                <Button size="sm" onClick={saveLayout} disabled={saving || !activeFloorId}>
                  <Save className="h-4 w-4" /> {saving ? 'Saving…' : 'Save layout'}
                </Button>
              </div>
            </div>

        <div className="grid grid-cols-1 gap-4 lg:grid-cols-[280px_1fr_320px]">
          {/* Palette: All 241+ Venue Studio Objects + Classic 11 Quick-Draft */}
          <Card className="h-fit">
            <CardContent className="p-3">
              <div className="mb-2 flex items-center justify-between">
                <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Add object</p>
                <span className="text-[10px] font-medium text-orange-600">
                  {propCatalog.length > 0 ? `${propCatalog.length} items` : '11 items'}
                </span>
              </div>

              <Tabs value={paletteTab} onValueChange={setPaletteTab}>
                <TabsList className="mb-2 grid w-full grid-cols-2">
                  <TabsTrigger value="studio" className="text-[11px]">
                    All ({propCatalog.length || 0})
                  </TabsTrigger>
                  <TabsTrigger value="basic" className="text-[11px]">
                    Basic (11)
                  </TabsTrigger>
                </TabsList>

                <TabsContent value="studio" className="space-y-2">
                  <div className="relative">
                    <Search className="absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-400" />
                    <Input
                      placeholder="Search sofa, bar, jaali, NPC…"
                      value={propSearch}
                      onChange={(e) => setPropSearch(e.target.value)}
                      className="h-8 pl-8 text-xs"
                    />
                  </div>
                  <div className="flex max-h-24 flex-wrap gap-1 overflow-y-auto pr-0.5">
                    <button
                      type="button"
                      onClick={() => setPropCategory('all')}
                      className={cn(
                        'rounded-full border px-2 py-0.5 text-[10px]',
                        propCategory === 'all' ? 'border-orange-500 bg-orange-500 text-white' : 'border-slate-200 text-slate-600'
                      )}
                    >
                      All
                    </button>
                    {propGroups.map((g) => (
                      <button
                        key={g.id}
                        type="button"
                        onClick={() => setPropCategory(g.id)}
                        className={cn(
                          'rounded-full border px-2 py-0.5 text-[10px]',
                          propCategory === g.id ? 'border-orange-500 bg-orange-500 text-white' : 'border-slate-200 text-slate-600 hover:border-orange-300'
                        )}
                      >
                        {g.name}
                      </button>
                    ))}
                  </div>
                  <div className="grid max-h-[42vh] grid-cols-2 gap-1.5 overflow-y-auto pr-1">
                    {filteredProps.map((prop) => (
                      <button
                        key={prop.id}
                        type="button"
                        onClick={() => addStudioProp(prop)}
                        className="group flex flex-col items-start rounded-lg border border-slate-200 bg-white p-1.5 text-left transition-colors hover:border-orange-400 hover:bg-orange-50/40"
                      >
                        <div className="flex w-full items-center justify-between gap-1">
                          <span className="truncate text-[10px] font-medium text-slate-800">{prop.name}</span>
                          <Plus className="h-3 w-3 shrink-0 text-orange-500 opacity-60 group-hover:opacity-100" />
                        </div>
                        <span className="text-[9px] text-slate-400">
                          {prop.part_count || 0}p{prop.seats ? ` · ${prop.seats} seats` : ''}
                        </span>
                      </button>
                    ))}
                    {filteredProps.length === 0 && (
                      <p className="col-span-2 py-6 text-center text-[11px] text-slate-400">
                        {propCatalog.length === 0 ? 'Loading catalog…' : 'No matching objects.'}
                      </p>
                    )}
                  </div>
                </TabsContent>

                <TabsContent value="basic">
                  <div className="grid grid-cols-2 gap-2">
                    {PALETTE.map((item) => (
                      <button
                        key={item.label}
                        type="button"
                        onClick={() => addObject(item)}
                        className="flex flex-col items-center gap-1 rounded-lg border border-slate-200 bg-white p-2 text-[11px] text-slate-600 transition-colors hover:border-orange-400 hover:text-orange-700"
                      >
                        <KindGlyph icon={item.icon} className="h-5 w-5" />
                        {item.label}
                      </button>
                    ))}
                  </div>
                </TabsContent>
              </Tabs>

              <div className="mt-4 border-t pt-3">
                <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">Zones</p>
                <div className="flex gap-1">
                  <Input
                    value={newZone}
                    onChange={(e) => setNewZone(e.target.value)}
                    onKeyDown={(e) => e.key === 'Enter' && addZone()}
                    placeholder="Add zone"
                    className="h-8 text-xs"
                  />
                  <Button size="sm" variant="outline" onClick={addZone}>
                    <Plus className="h-3 w-3" />
                  </Button>
                </div>
                <div className="mt-2 flex flex-wrap gap-1">
                  {zones.map((z) => (
                    <Badge key={z.id} variant="secondary" className="text-[10px]">
                      {z.name}
                    </Badge>
                  ))}
                  {ZONE_PRESETS.filter((p) => !zones.some((z) => z.name === p))
                    .slice(0, 4)
                    .map((p) => (
                      <button
                        key={p}
                        type="button"
                        onClick={() => {
                          setNewZone(p);
                          setTimeout(addZone, 0);
                        }}
                        className="rounded-full border border-dashed px-2 py-0.5 text-[10px] text-slate-400 hover:text-orange-600"
                      >
                        + {p}
                      </button>
                    ))}
                </div>
              </div>
            </CardContent>
          </Card>

          {/* Canvas */}
          <Card className="overflow-hidden">
            <div className="relative h-[62vh] min-h-[420px] w-full bg-slate-900">
              {!activeFloorId && (
                <div className="absolute inset-0 z-10 flex flex-col items-center justify-center bg-slate-900/75 p-6 text-center backdrop-blur-sm">
                  <LayoutGrid className="mb-3 h-10 w-10 text-orange-400" />
                  <p className="text-sm font-semibold text-white">No operational floor created yet</p>
                  <p className="mt-1 max-w-xs text-xs text-slate-300">
                    Create your Ground Floor to place any of the {propCatalog.length || 241} 3D objects, assign QR tables, and save layouts.
                  </p>
                  <Button size="sm" className="mt-4 gap-1 bg-orange-500 hover:bg-orange-600" onClick={createFloor}>
                    <Plus className="h-4 w-4" /> Create Ground Floor
                  </Button>
                </div>
              )}
              {is2D ? (
                <Floor2DMap
                  objects={objects}
                  gridSize={gridSize}
                  selectedId={selectedId}
                  markedIds={markedIds}
                  interactive
                  draggingId={draggingId}
                  showLabels={showLabels}
                  statusById={statusById}
                  heatById={heatmap ? heatData : {}}
                  onSelect={handleSelect}
                  onBeginDrag={beginDrag}
                  onDragMove={moveObject}
                  onEndDrag={() => setDraggingId(null)}
                  onMissed={() => {
                    setSelectedId(null);
                    setMarkedIds([]);
                  }}
                />
              ) : (
                <FloorCanvas
                  objects={objects}
                  propCatalogById={propCatalogById}
                  lighting={lighting}
                  backgroundColor={background}
                  gridSize={gridSize}
                  selectedId={selectedId}
                  markedIds={markedIds}
                  interactive
                  draggingId={draggingId}
                  showLabels={showLabels}
                  statusById={statusById}
                  heatById={heatmap ? heatData : {}}
                  onSelect={handleSelect}
                  onBeginDrag={beginDrag}
                  onDragMove={moveObject}
                  onMissed={() => {
                    setSelectedId(null);
                    setMarkedIds([]);
                  }}
                />
              )}
              <div className="pointer-events-none absolute bottom-3 left-3 rounded-lg bg-white/85 px-3 py-1.5 text-[11px] text-slate-600 shadow">
                Drag to move · click to select · Shift-click to multi-select · Q/E rotate
              </div>
              {markedIds.length > 0 && (
                <div className="pointer-events-none absolute left-3 top-3 rounded-lg bg-orange-600/90 px-3 py-1.5 text-[11px] font-medium text-white shadow">
                  {markedIds.length} selected · Delete to remove
                </div>
              )}
              {heatmap && (
                <div className="pointer-events-none absolute bottom-3 right-3 rounded-lg bg-white/90 px-3 py-2 text-[10px] shadow">
                  <div className="mb-1 font-semibold text-slate-600">Bookings (30d)</div>
                  <div className="h-2 w-32 rounded-full" style={{ background: `linear-gradient(90deg, ${heatColor(0)}, ${heatColor(0.5)}, ${heatColor(1)})` }} />
                  <div className="mt-1 flex justify-between text-slate-400">
                    <span>low</span>
                    <span>high</span>
                  </div>
                </div>
              )}
            </div>
          </Card>

          {/* Inspector / Tables */}
          <Card className="h-fit">
            <CardContent className="p-3">
              <Tabs defaultValue="inspector">
                <TabsList className="mb-3 w-full">
                  <TabsTrigger value="inspector" className="flex-1">
                    Object
                  </TabsTrigger>
                  <TabsTrigger value="tables" className="flex-1">
                    Tables
                  </TabsTrigger>
                </TabsList>

                <TabsContent value="inspector">
                  {!selected ? (
                    <p className="py-8 text-center text-sm text-slate-400">
                      Select an object on the floor to edit it.
                    </p>
                  ) : (
                    <div className="space-y-3">
                      <div className="flex items-center justify-between">
                        <Badge className="bg-orange-100 text-orange-700 hover:bg-orange-100">{selected.kind}</Badge>
                        <div className="flex gap-1">
                          <Button size="icon" variant="ghost" onClick={() => rotateObject(selected.id, -45)} title="Rotate left">
                            <RotateCw className="h-4 w-4 -scale-x-100" />
                          </Button>
                          <Button size="icon" variant="ghost" onClick={() => rotateObject(selected.id, 45)} title="Rotate right">
                            <RotateCw className="h-4 w-4" />
                          </Button>
                          <Button size="icon" variant="ghost" onClick={() => duplicateObject(selected.id)} title="Duplicate">
                            <Copy className="h-4 w-4" />
                          </Button>
                          <Button size="icon" variant="ghost" onClick={() => deleteObject(selected.id)} title="Delete">
                            <Trash2 className="h-4 w-4 text-red-500" />
                          </Button>
                        </div>
                      </div>

                      <div className="space-y-1">
                        <Label className="text-xs">Label</Label>
                        <Input
                          value={selected.label || ''}
                          onChange={(e) => patchSelected({ label: e.target.value })}
                          className="h-8 text-sm"
                        />
                      </div>

                      <div className="grid grid-cols-2 gap-2">
                        <div className="space-y-1">
                          <Label className="text-xs">X</Label>
                          <Input
                            type="number"
                            value={toNum(selected.position?.x)}
                            onChange={(e) => patchSelected({ position: { ...selected.position, x: toNum(e.target.value) } })}
                            className="h-8 text-sm"
                          />
                        </div>
                        <div className="space-y-1">
                          <Label className="text-xs">Z</Label>
                          <Input
                            type="number"
                            value={toNum(selected.position?.z)}
                            onChange={(e) => patchSelected({ position: { ...selected.position, z: toNum(e.target.value) } })}
                            className="h-8 text-sm"
                          />
                        </div>
                      </div>

                      <div className="space-y-1">
                        <Label className="text-xs">Rotation ({Math.round(((selected.rotation?.y || 0) * 180) / Math.PI)}°)</Label>
                        <input
                          type="range"
                          min="0"
                          max="360"
                          value={Math.round((((selected.rotation?.y || 0) * 180) / Math.PI + 360) % 360)}
                          onChange={(e) => patchSelected({ rotation: { ...selected.rotation, y: (toNum(e.target.value) * Math.PI) / 180 } })}
                          className="w-full accent-orange-600"
                        />
                      </div>

                      {TABLE_KINDS.includes(selected.kind) && (
                        <>
                          <div className="space-y-1">
                            <Label className="text-xs">Shape</Label>
                            <Select value={selected.shape || (selected.kind === 'booth' ? 'booth' : 'round')} onValueChange={(v) => patchSelected({ shape: v })}>
                              <SelectTrigger className="h-8">
                                <SelectValue />
                              </SelectTrigger>
                              <SelectContent>
                                {TABLE_SHAPES.map((s) => (
                                  <SelectItem key={s} value={s}>
                                    {s}
                                  </SelectItem>
                                ))}
                              </SelectContent>
                            </Select>
                          </div>

                          <div className="grid grid-cols-2 gap-2">
                            <div className="space-y-1">
                              <Label className="text-xs">Min seats</Label>
                              <Input
                                type="number"
                                value={selected.min_seats ?? 2}
                                onChange={(e) => patchSelected({ min_seats: toNum(e.target.value, 2) })}
                                className="h-8 text-sm"
                              />
                            </div>
                            <div className="space-y-1">
                              <Label className="text-xs">Max seats</Label>
                              <Input
                                type="number"
                                value={selected.max_seats ?? 4}
                                onChange={(e) => patchSelected({ max_seats: toNum(e.target.value, 4) })}
                                className="h-8 text-sm"
                              />
                            </div>
                          </div>

                          <div className="space-y-1">
                            <Label className="text-xs">Zone</Label>
                            <Select value={selected.zone || '__none'} onValueChange={(v) => patchSelected({ zone: v === '__none' ? null : v })}>
                              <SelectTrigger className="h-8">
                                <SelectValue placeholder="Unassigned" />
                              </SelectTrigger>
                              <SelectContent>
                                <SelectItem value="__none">Unassigned</SelectItem>
                                {zones.map((z) => (
                                  <SelectItem key={z.id} value={z.name}>
                                    {z.name}
                                  </SelectItem>
                                ))}
                              </SelectContent>
                            </Select>
                          </div>

                          <div className="space-y-1">
                            <Label className="text-xs">Perks</Label>
                            <div className="flex flex-wrap gap-1">
                              {PERK_PRESETS.map((p) => (
                                <Chip key={p} active={(selected.perks || []).includes(p)} onClick={() => togglePerk(p)}>
                                  {p}
                                </Chip>
                              ))}
                            </div>
                          </div>
                        </>
                      )}

                      <div className="space-y-1">
                        <Label className="text-xs">Colour</Label>
                        <div className="flex items-center gap-2">
                          <input
                            type="color"
                            value={selected.color || '#f59e0b'}
                            onChange={(e) => patchSelected({ color: e.target.value })}
                            className="h-8 w-12 rounded border"
                          />
                          <span className="text-xs text-slate-500">{selected.color || 'default'}</span>
                        </div>
                      </div>

                      {selected.table_id && viewPreset && (
                        <p className="rounded-lg bg-orange-50 p-2 text-[11px] text-orange-700">
                          <Users className="mr-1 inline h-3 w-3" /> Table synced · {seatCountFor(selected)} covers
                        </p>
                      )}
                      {!selected.table_id && TABLE_KINDS.includes(selected.kind) && (
                        <p className="rounded-lg bg-amber-50 p-2 text-[11px] text-amber-700">
                          Save the layout to generate this table + its QR code.
                        </p>
                      )}
                    </div>
                  )}
                </TabsContent>

                <TabsContent value="tables">
                  <div className="space-y-3">
                    <p className="text-xs text-slate-500">
                      {tables.length} table{tables.length === 1 ? '' : 's'} on this floor. Save the layout first so
                      tables &amp; QR codes exist.
                    </p>

                    <div className="max-h-[320px] space-y-2 overflow-y-auto pr-1">
                      {tables.map((t) => (
                        <div key={t.id} className="flex items-center justify-between rounded-lg border p-2">
                          <div>
                            <div className="flex items-center gap-2">
                              <span className="text-sm font-semibold text-slate-700">{t.label}</span>
                              <span
                                className="h-2.5 w-2.5 rounded-full"
                                style={{ background: TABLE_STATUS_META[t.status]?.color || '#94a3b8' }}
                                title={t.status}
                              />
                              {t.merged_table_ids?.length > 0 && (
                                <Badge variant="secondary" className="text-[10px]">
                                  merged
                                </Badge>
                              )}
                            </div>
                            <div className="text-[11px] text-slate-400">
                              {t.zone || 'unassigned'} · {t.min_seats}-{t.max_seats} seats
                            </div>
                          </div>
                          <div className="flex items-center gap-1">
                            <label className="flex cursor-pointer items-center gap-1 text-[11px] text-slate-500">
                              <Switch checked={!!t.maintenance} onCheckedChange={() => toggleMaintenance(t)} />
                              <Wrench className="h-3 w-3" />
                            </label>
                            {t.merged_table_ids?.length > 0 && (
                              <Button size="icon" variant="ghost" title="Split" onClick={() => splitTable(t.id)}>
                                <Split className="h-4 w-4" />
                              </Button>
                            )}
                          </div>
                        </div>
                      ))}
                      {tables.length === 0 && (
                        <p className="py-6 text-center text-xs text-slate-400">No tables yet.</p>
                      )}
                    </div>

                    <div className="border-t pt-3">
                      <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
                        Merge tables
                      </p>
                      <div className="mb-2 flex flex-wrap gap-1">
                        {tables.map((t) => {
                          const idx = mergeSelection.indexOf(t.id);
                          return (
                            <button
                              key={t.id}
                              type="button"
                              onClick={() =>
                                setMergeSelection((prev) =>
                                  prev.includes(t.id) ? prev.filter((x) => x !== t.id) : [...prev, t.id]
                                )
                              }
                              className={cn(
                                'rounded-full border px-2.5 py-1 text-xs',
                                idx === 0
                                  ? 'border-orange-600 bg-orange-600 text-white'
                                  : idx > 0
                                    ? 'border-orange-300 bg-orange-100 text-orange-700'
                                    : 'border-slate-200 bg-white text-slate-600'
                              )}
                            >
                              {idx === 0 ? `${t.label} (primary)` : t.label}
                            </button>
                          );
                        })}
                      </div>
                      <div className="flex gap-2">
                        <Button size="sm" className="flex-1" onClick={mergeTables} disabled={mergeSelection.length < 2}>
                          <Merge className="h-4 w-4" /> Merge
                        </Button>
                        <Button size="sm" variant="outline" onClick={() => setMergeSelection([])} disabled={!mergeSelection.length}>
                          Clear
                        </Button>
                      </div>
                      <p className="mt-2 text-[10px] text-slate-400">
                        The first selected table becomes the primary (keeps its label &amp; seats).
                      </p>
                    </div>
                  </div>
                </TabsContent>
              </Tabs>
            </CardContent>
          </Card>
        </div>
          </>
        )}
      </div>

      {/* QR sheet dialog */}
      <Dialog open={showQR} onOpenChange={setShowQR}>
        <DialogContent className="max-w-3xl">
          <DialogHeader>
            <DialogTitle>Table QR sheet</DialogTitle>
            <DialogDescription>{qrItems.length} tables · print and place on each table</DialogDescription>
          </DialogHeader>
          <div className="grid max-h-[55vh] grid-cols-2 gap-3 overflow-y-auto sm:grid-cols-3">
            {qrItems.map((t) => (
              <div key={t.table_id} className="rounded-xl border p-3 text-center">
                <img src={t.qr_image} alt={t.label} className="mx-auto w-full max-w-[140px]" />
                <div className="mt-2 text-sm font-semibold">{t.label}</div>
                <div className="text-[11px] text-slate-400">
                  {t.zone || 'unassigned'} {t.max_seats ? `· ${t.max_seats} seats` : ''}
                </div>
              </div>
            ))}
            {qrItems.length === 0 && <p className="col-span-full py-8 text-center text-sm text-slate-400">No tables to print.</p>}
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" onClick={() => setShowQR(false)}>
              Close
            </Button>
            <Button onClick={printQRSheet} disabled={!qrItems.length}>
              Print sheet
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
