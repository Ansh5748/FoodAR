import React, { useState, useEffect, useMemo, useCallback, useRef } from 'react';
import axios from 'axios';
import { toast } from 'sonner';
import {
  Building2,
  CheckCircle2,
  Copy,
  Eye,
  Grid3x3,
  Layers,
  Pencil,
  Plus,
  Redo2,
  RotateCcw,
  Save,
  Search,
  SlidersHorizontal,
  Sparkles,
  Trash2,
  Undo2,
  Wand2,
} from 'lucide-react';

import { Button } from '../ui/button';
import { Card, CardContent } from '../ui/card';
import { Badge } from '../ui/badge';
import { Input } from '../ui/input';
import { Label } from '../ui/label';
import { Tabs, TabsList, TabsTrigger, TabsContent } from '../ui/tabs';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../ui/select';
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '../ui/dialog';
import { cn } from '../../lib/utils';

import SceneRenderer from './SceneRenderer';
import { DEFAULT_GRAPHICS_SETTINGS, LIGHTING_OPTIONS } from './sceneUtils';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

const ZONE_LAYOUTS = ['grid', 'rows', 'perimeter', 'booths', 'u_shape', 'club', 'mixed'];
const SLOT_IDS = ['slot_1', 'slot_2'];

const slotLabel = (slot) => (slot || '').replace('_', ' ').replace(/\b\w/g, (c) => c.toUpperCase());

function unwrapSceneDoc(payload) {
  if (!payload) return null;
  if (payload.props || payload.tables || payload.npcs) return payload;
  return payload.scene || payload;
}

export default function VenueStudio({ restaurantId }) {
  const [templates, setTemplates] = useState([]);
  const [propGroups, setPropGroups] = useState([]);
  const [propCatalog, setPropCatalog] = useState([]);
  const [slots, setSlots] = useState([]);
  const [activeSlot, setActiveSlot] = useState(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);

  const [viewingSlot, setViewingSlot] = useState('slot_1');
  const [scene, setScene] = useState(null);
  const [activeFloor, setActiveFloor] = useState('all');
  const [inspectAsGuest, setInspectAsGuest] = useState(false);
  const [lightingOverride, setLightingOverride] = useState('');
  const [graphicsSettings, setGraphicsSettings] = useState(DEFAULT_GRAPHICS_SETTINGS);
  const [showGraphics, setShowGraphics] = useState(false);
  const [dirty, setDirty] = useState(false);

  // Undo / redo stacks for placed props
  const historyRef = useRef([]);
  const futureRef = useRef([]);
  const [canUndo, setCanUndo] = useState(false);
  const [canRedo, setCanRedo] = useState(false);

  // Right sidebar tabs: 'templates' | 'props'
  const [panelTab, setPanelTab] = useState('props');
  const [propCategory, setPropCategory] = useState('all');
  const [propSearch, setPropSearch] = useState('');
  const [snapGrid, setSnapGrid] = useState(true);

  const [category, setCategory] = useState('all');
  const [search, setSearch] = useState('');
  const [selectedTemplate, setSelectedTemplate] = useState(null);
  const [params, setParams] = useState({ floors: 2, tables: 14, seats_per_table: 4, zone_layout: 'mixed' });
  const [renaming, setRenaming] = useState(false);
  const [renameValue, setRenameValue] = useState('');

  const slotById = useMemo(() => {
    const map = {};
    slots.forEach((s) => { map[s.slot] = s; });
    SLOT_IDS.forEach((id) => {
      if (!map[id]) map[id] = { slot: id, empty: true, active_for_guests: false };
    });
    return map;
  }, [slots]);

  const currentSlot = slotById[viewingSlot] || { slot: viewingSlot, empty: true };
  const floorLevels = useMemo(() => scene?.floors || [{ level: 0, name: 'Ground Floor', y: 0 }], [scene]);

  const pushHistory = useCallback((snapshotScene) => {
    if (!snapshotScene) return;
    historyRef.current.push(JSON.stringify({ ...snapshotScene, catalog: undefined }));
    if (historyRef.current.length > 40) historyRef.current.shift();
    futureRef.current = [];
    setCanUndo(true);
    setCanRedo(false);
  }, []);

  const undo = () => {
    const raw = historyRef.current.pop();
    if (!raw || !scene) return;
    futureRef.current.push(JSON.stringify({ ...scene, catalog: undefined }));
    const parsed = JSON.parse(raw);
    setScene({ ...parsed, catalog: scene.catalog });
    setCanUndo(historyRef.current.length > 0);
    setCanRedo(true);
    setDirty(true);
  };

  const redo = () => {
    const raw = futureRef.current.pop();
    if (!raw || !scene) return;
    historyRef.current.push(JSON.stringify({ ...scene, catalog: undefined }));
    const parsed = JSON.parse(raw);
    setScene({ ...parsed, catalog: scene.catalog });
    setCanUndo(true);
    setCanRedo(futureRef.current.length > 0);
    setDirty(true);
  };

  const loadSlotScene = useCallback(
    async (slot) => {
      try {
        const res = await axios.get(`${API}/v2/restaurants/${restaurantId}/scenes/${slot}`);
        const graph = unwrapSceneDoc(res.data.scene);
        setScene(graph);
        setActiveFloor('all');
        setDirty(false);
        historyRef.current = [];
        futureRef.current = [];
        setCanUndo(false);
        setCanRedo(false);
      } catch (err) {
        setScene(null);
        toast.error(err.response?.data?.detail || `Could not load ${slotLabel(slot)}`);
      }
    },
    [restaurantId],
  );

  const refresh = useCallback(
    async ({ loadActive = false } = {}) => {
      try {
        const res = await axios.get(`${API}/v2/restaurants/${restaurantId}/scenes`);
        const nextSlots = res.data.slots || [];
        const liveSlot = res.data.active_slot || (nextSlots.find((s) => !s.empty)?.slot ?? 'slot_1');
        setSlots(nextSlots);
        setActiveSlot(res.data.active_slot || null);
        if (loadActive) {
          setViewingSlot(liveSlot);
          await loadSlotScene(liveSlot);
        }
        return nextSlots;
      } catch (err) {
        toast.error(err.response?.data?.detail || 'Failed to load venue slots');
        return [];
      }
    },
    [restaurantId, loadSlotScene],
  );

  useEffect(() => {
    let cancelled = false;
    (async () => {
      setLoading(true);
      try {
        const [tplRes, propRes] = await Promise.all([
          axios.get(`${API}/v2/scene/templates`),
          axios.get(`${API}/v2/scene/props`, { params: { include_parts: true } }),
          refresh({ loadActive: true }),
        ]);
        if (cancelled) return;
        setTemplates(tplRes.data.templates || []);
        setPropGroups(propRes.data.groups || []);
        setPropCatalog(propRes.data.props || []);
      } catch (err) {
        if (!cancelled) toast.error(err.response?.data?.detail || 'Failed to load studio catalogs');
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => { cancelled = true; };
  }, [refresh]);

  const switchSlot = async (slot) => {
    setViewingSlot(slot);
    const rec = slotById[slot];
    if (rec && !rec.empty) {
      if (rec.template_id) {
        const tpl = templates.find((t) => t.id === rec.template_id);
        if (tpl) {
          setSelectedTemplate(tpl);
          setParams({
            floors: rec.params?.floors ?? tpl.defaults?.floors ?? 1,
            tables: rec.params?.tables ?? tpl.defaults?.tables ?? 12,
            seats_per_table: rec.params?.seats_per_table ?? tpl.defaults?.seats_per_table ?? 4,
            zone_layout: rec.params?.zone_layout ?? tpl.defaults?.zone_layout ?? 'grid',
          });
        }
      }
      await loadSlotScene(slot);
    } else {
      setScene(null);
      setDirty(false);
    }
  };

  const pickTemplate = (tpl) => {
    setSelectedTemplate(tpl);
    setParams({
      floors: tpl.defaults?.floors || 2,
      tables: tpl.defaults?.tables || 14,
      seats_per_table: tpl.defaults?.seats_per_table || 4,
      zone_layout: tpl.defaults?.zone_layout || 'mixed',
    });
  };

  const generatePreview = async () => {
    if (!selectedTemplate) {
      toast.error('Pick a template first');
      return;
    }
    setBusy(true);
    try {
      const res = await axios.get(`${API}/v2/restaurants/${restaurantId}/scenes/preview`, {
        params: {
          template_id: selectedTemplate.id,
          floors: params.floors,
          tables: params.tables,
          seats_per_table: params.seats_per_table,
          zone_layout: params.zone_layout,
        },
      });
      setScene(res.data.scene);
      setActiveFloor('all');
      setDirty(true);
      toast.success(`Preview ready (${params.floors} floor${params.floors > 1 ? 's' : ''}) — save to keep it`);
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Preview failed');
    } finally {
      setBusy(false);
    }
  };

  const saveToSlot = async (slot) => {
    if (!selectedTemplate) {
      toast.error('Pick a template first');
      return;
    }
    setBusy(true);
    try {
      const res = await axios.post(`${API}/v2/restaurants/${restaurantId}/scenes`, {
        template_id: selectedTemplate.id,
        params,
        name: selectedTemplate.name,
        slot,
        mark_active: !activeSlot,
      });
      toast.success(`Saved to ${slotLabel(res.data.scene.slot)}`);
      await refresh({ loadActive: false });
      await switchSlot(res.data.scene.slot);
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Could not save scene');
    } finally {
      setBusy(false);
    }
  };

  const saveCustomGraph = async () => {
    if (!scene || !currentSlot || currentSlot.empty) {
      toast.error('Save a template to this slot first');
      return;
    }
    setBusy(true);
    try {
      const res = await axios.put(`${API}/v2/restaurants/${restaurantId}/scenes/${viewingSlot}/graph`, {
        scene,
      });
      setScene(unwrapSceneDoc(res.data.scene));
      setDirty(false);
      toast.success(`Saved object edits to ${slotLabel(viewingSlot)}`);
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Could not save edits');
    } finally {
      setBusy(false);
    }
  };

  // Place a prop from the 240+ catalog onto the current floor level.
  const placeProp = (prop) => {
    if (!scene) {
      toast.error('Load or generate a scene first');
      return;
    }
    pushHistory(scene);
    const lvl = activeFloor === 'all' ? 0 : Number(activeFloor);
    const floorHeight = scene.floor_height || 4.0;
    const rawX = (Math.random() - 0.5) * 6;
    const rawZ = (Math.random() - 0.5) * 6;
    const x = snapGrid ? Math.round(rawX * 2) / 2 : Number(rawX.toFixed(2));
    const z = snapGrid ? Math.round(rawZ * 2) / 2 : Number(rawZ.toFixed(2));
    const newItem = {
      id: `prop_custom_${Date.now().toString(36)}`,
      prop_id: prop.id,
      floor_level: lvl,
      position: { x, y: lvl * floorHeight, z },
      rotation: { x: 0, y: 0, z: 0 },
      scale: { x: 1, y: 1, z: 1 },
      zone: 'Custom',
    };
    const nextCatalog = { ...(scene.catalog || {}) };
    if (!nextCatalog[prop.id] && prop.parts) {
      nextCatalog[prop.id] = prop;
    }
    setScene({
      ...scene,
      props: [...(scene.props || []), newItem],
      catalog: nextCatalog,
    });
    setDirty(true);
    toast.success(`Placed ${prop.name} on ${lvl === 0 ? 'Ground' : `Floor ${lvl}`}`);
  };

  const removeLastProp = () => {
    if (!scene?.props?.length) return;
    pushHistory(scene);
    setScene({ ...scene, props: scene.props.slice(0, -1) });
    setDirty(true);
  };

  const activate = async (slot) => {
    try {
      await axios.post(`${API}/v2/restaurants/${restaurantId}/scenes/${slot}/activate`);
      toast.success(`${slotLabel(slot)} is now live for guests`);
      await refresh();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Activate failed');
    }
  };

  const duplicate = async (slot) => {
    try {
      const res = await axios.post(`${API}/v2/restaurants/${restaurantId}/scenes/${slot}/duplicate`);
      toast.success(`Copied to ${slotLabel(res.data.scene.slot)}`);
      await refresh();
      await switchSlot(res.data.scene.slot);
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Duplicate failed');
    }
  };

  const resetToTemplate = async (slot) => {
    try {
      const res = await axios.post(`${API}/v2/restaurants/${restaurantId}/scenes/${slot}/reset`);
      toast.success(`${slotLabel(slot)} reset to its template`);
      await refresh();
      await loadSlotScene(res.data.scene.slot);
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Reset failed');
    }
  };

  const submitRename = async () => {
    try {
      await axios.put(`${API}/v2/restaurants/${restaurantId}/scenes/${viewingSlot}/rename`, {
        name: renameValue,
      });
      toast.success('Renamed');
      setRenaming(false);
      await refresh();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Rename failed');
    }
  };

  const filteredTemplates = useMemo(
    () =>
      templates.filter((t) => {
        if (category === 'restaurant' && t.category !== 'restaurant') return false;
        if (category === 'bar' && t.category !== 'bar') return false;
        if (search && !`${t.name} ${t.vibe} ${t.footprint || ''} ${t.description}`.toLowerCase().includes(search.toLowerCase())) return false;
        return true;
      }),
    [templates, category, search],
  );

  const filteredProps = useMemo(
    () =>
      propCatalog.filter((p) => {
        if (propCategory !== 'all' && p.category !== propCategory) return false;
        if (propSearch && !`${p.name} ${p.id} ${(p.tags || []).join(' ')}`.toLowerCase().includes(propSearch.toLowerCase())) return false;
        return true;
      }),
    [propCatalog, propCategory, propSearch],
  );

  if (loading) {
    return (
      <div className="flex h-[62vh] min-h-[420px] items-center justify-center rounded-2xl bg-slate-900">
        <div className="h-10 w-10 animate-spin rounded-full border-b-2 border-orange-500" />
      </div>
    );
  }

  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-[1fr_360px]">
      <div className="space-y-3">
        {/* Docked 2-slot manager + Floor cutaway switcher */}
        <div className="flex flex-wrap items-center gap-2 rounded-2xl bg-white p-2.5 shadow-sm">
          <div className="flex items-center gap-1.5 pl-1 pr-1">
            <Layers className="h-4 w-4 text-orange-600" />
            <span className="text-xs font-semibold uppercase tracking-wide text-slate-500">Slots</span>
          </div>
          {SLOT_IDS.map((id) => {
            const rec = slotById[id];
            return (
              <button
                key={id}
                type="button"
                onClick={() => switchSlot(id)}
                className={cn(
                  'flex items-center gap-2 rounded-xl border px-3 py-1.5 text-xs transition-colors',
                  viewingSlot === id
                    ? 'border-orange-500 bg-orange-50 text-orange-700'
                    : 'border-slate-200 bg-white text-slate-600 hover:border-orange-300',
                )}
              >
                {rec.empty ? <Grid3x3 className="h-3.5 w-3.5 text-slate-400" /> : <Building2 className="h-3.5 w-3.5" />}
                <span className="font-medium">{slotLabel(id)}</span>
                {rec.active_for_guests && (
                  <Badge className="bg-orange-100 px-1.5 py-0 text-[10px] text-orange-700 hover:bg-orange-100">
                    <CheckCircle2 className="mr-0.5 h-3 w-3" /> Live
                  </Badge>
                )}
                {rec.empty && <span className="text-[10px] text-slate-400">empty</span>}
              </button>
            );
          })}

          <div className="flex items-center gap-1 border-l pl-2">
            <Button size="icon" variant="ghost" className="h-7 w-7" onClick={undo} disabled={!canUndo} title="Undo">
              <Undo2 className="h-3.5 w-3.5" />
            </Button>
            <Button size="icon" variant="ghost" className="h-7 w-7" onClick={redo} disabled={!canRedo} title="Redo">
              <Redo2 className="h-3.5 w-3.5" />
            </Button>
            <Button size="icon" variant="ghost" className="h-7 w-7" onClick={removeLastProp} disabled={!scene?.props?.length} title="Remove last placed prop">
              <Trash2 className="h-3.5 w-3.5 text-rose-500" />
            </Button>
          </div>

          <div className="ml-auto flex flex-wrap items-center gap-1.5">
            {dirty && !currentSlot.empty && (
              <Button size="sm" className="h-8 gap-1 bg-emerald-600 hover:bg-emerald-700" disabled={busy} onClick={saveCustomGraph}>
                <Save className="h-3.5 w-3.5" /> Save Edits
              </Button>
            )}
            <Button
              size="sm"
              variant={inspectAsGuest ? 'default' : 'outline'}
              className="h-8 gap-1"
              onClick={() => setInspectAsGuest((v) => !v)}
            >
              <Eye className="h-3.5 w-3.5" /> {inspectAsGuest ? 'Exit Guest View' : 'Guest View'}
            </Button>
            <Button
              size="sm"
              variant="outline"
              className="h-8 gap-1"
              disabled={!currentSlot || currentSlot.empty}
              onClick={() => { setRenameValue(currentSlot.name || ''); setRenaming(true); }}
            >
              <Pencil className="h-3.5 w-3.5" /> Rename
            </Button>
            <Button
              size="sm"
              className="h-8 gap-1 bg-orange-500 hover:bg-orange-600"
              disabled={!currentSlot || currentSlot.empty || currentSlot.active_for_guests}
              onClick={() => activate(viewingSlot)}
            >
              <CheckCircle2 className="h-3.5 w-3.5" /> Go Live
            </Button>
            <Button
              size="sm"
              variant="outline"
              className="h-8 gap-1"
              disabled={!currentSlot || currentSlot.empty}
              onClick={() => duplicate(viewingSlot)}
            >
              <Copy className="h-3.5 w-3.5" /> Copy
            </Button>
            <Button
              size="sm"
              variant="outline"
              className="h-8 gap-1"
              disabled={!currentSlot || currentSlot.empty}
              onClick={() => resetToTemplate(viewingSlot)}
            >
              <RotateCcw className="h-3.5 w-3.5" /> Reset
            </Button>
          </div>
        </div>

        {/* Live 3D Studio Canvas */}
        <Card className="overflow-hidden">
          <div className="relative h-[64vh] min-h-[460px] w-full bg-slate-950">
            {scene ? (
              <SceneRenderer
                scene={scene}
                lightingOverride={lightingOverride || null}
                graphicsSettings={graphicsSettings}
                showLabels={!inspectAsGuest}
                showZones={false}
                showNpcNames
                interactive
                animateNpcs
                activeFloor={activeFloor}
                className="h-full w-full"
              />
            ) : (
              <div className="flex h-full flex-col items-center justify-center text-center text-slate-400">
                <Wand2 className="mb-3 h-10 w-10" />
                <p className="text-sm">
                  {slotLabel(viewingSlot)} is empty — pick a template and click Generate Preview.
                </p>
              </div>
            )}

            {/* Floating Floor Cutaway Switcher */}
            {scene && (
              <div className="absolute left-3 top-3 flex items-center gap-1 rounded-xl border border-white/15 bg-slate-950/75 p-1 backdrop-blur">
                <span className="px-1.5 text-[10px] font-semibold uppercase text-slate-300">Floor</span>
                <button
                  type="button"
                  onClick={() => setActiveFloor('all')}
                  className={cn(
                    'rounded-lg px-2 py-1 text-[11px] font-medium transition',
                    activeFloor === 'all' ? 'bg-orange-500 text-white' : 'text-slate-300 hover:bg-white/10',
                  )}
                >
                  All ({floorLevels.length})
                </button>
                {floorLevels.map((f) => (
                  <button
                    key={f.level}
                    type="button"
                    onClick={() => setActiveFloor(f.level)}
                    className={cn(
                      'rounded-lg px-2 py-1 text-[11px] font-medium transition',
                      activeFloor === f.level ? 'bg-orange-500 text-white' : 'text-slate-300 hover:bg-white/10',
                    )}
                  >
                    {f.level === 0 ? 'Ground' : `Floor ${f.level}`}
                  </button>
                ))}
              </div>
            )}

            {scene && (
              <div className="pointer-events-auto absolute right-3 top-3 flex items-center gap-1.5">
                <select
                  value={lightingOverride || scene?.lighting || 'warm_evening'}
                  onChange={(e) => setLightingOverride(e.target.value)}
                  className="rounded-xl border border-white/15 bg-slate-950/80 px-2 py-1 text-[10px] text-slate-200 backdrop-blur focus:outline-none"
                  title="Preview Lighting Mood"
                >
                  {LIGHTING_OPTIONS.map((o) => (
                    <option key={o.id} value={o.id}>{o.label}</option>
                  ))}
                </select>
                <div className="relative">
                  <button
                    type="button"
                    onClick={() => setShowGraphics((v) => !v)}
                    className={cn(
                      'rounded-xl border border-white/15 bg-slate-950/80 p-1.5 backdrop-blur transition',
                      showGraphics ? 'text-amber-300' : 'text-slate-200 hover:text-white',
                    )}
                    title="3D Realism Engine Controls"
                  >
                    <SlidersHorizontal className="h-3.5 w-3.5" />
                  </button>
                  {showGraphics && (
                    <div className="absolute right-0 top-9 z-20 w-52 rounded-2xl border border-white/15 bg-slate-950/92 p-3 text-xs text-slate-200 shadow-2xl backdrop-blur-xl">
                      <p className="mb-1.5 text-[10px] font-semibold uppercase tracking-wider text-amber-300">
                        Realism Engine
                      </p>
                      {[
                        ['pbrTextures', 'PBR Textures'],
                        ['instancing', 'Procedural Instancing'],
                        ['reflections', 'Planar Reflections'],
                        ['bloom', 'Emissive Bloom'],
                        ['volumetrics', 'Volumetric Light'],
                        ['colorGrading', 'Color Grading'],
                        ['particles', 'Atmosphere Particles'],
                      ].map(([key, label]) => (
                        <label key={key} className="flex cursor-pointer items-center justify-between py-1">
                          <span className="text-[11px]">{label}</span>
                          <input
                            type="checkbox"
                            checked={Boolean(graphicsSettings[key])}
                            onChange={(e) => setGraphicsSettings((g) => ({ ...g, [key]: e.target.checked }))}
                            className="accent-amber-500"
                          />
                        </label>
                      ))}
                    </div>
                  )}
                </div>
                <div className="pointer-events-none rounded-xl border border-white/15 bg-slate-950/75 px-2.5 py-1 text-[10px] text-amber-200 backdrop-blur">
                  {scene.footprint?.replace(/_/g, ' ')} · {scene.tables?.length || 0} tables · {scene.props?.length || 0} objects
                </div>
              </div>
            )}

            {busy && (
              <div className="absolute inset-0 flex items-center justify-center bg-black/40">
                <div className="h-10 w-10 animate-spin rounded-full border-b-2 border-white" />
              </div>
            )}
          </div>
        </Card>
      </div>

      {/* Right Rail: 240+ Modern Objects Catalog + Parametric Templates */}
      <Card className="h-fit">
        <CardContent className="p-3">
          <Tabs value={panelTab} onValueChange={setPanelTab}>
            <TabsList className="mb-3 grid w-full grid-cols-2">
              <TabsTrigger value="props" className="text-xs">
                Objects ({propCatalog.length})
              </TabsTrigger>
              <TabsTrigger value="templates" className="text-xs">
                Templates ({templates.length})
              </TabsTrigger>
            </TabsList>

            {/* 240+ PROCEDURAL OBJECTS CATALOG */}
            <TabsContent value="props" className="space-y-2.5">
              <div className="relative">
                <Search className="absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-400" />
                <Input
                  placeholder="Search sofas, jaali, marble, pool, NPC…"
                  value={propSearch}
                  onChange={(e) => setPropSearch(e.target.value)}
                  className="h-8 pl-8 text-xs"
                />
              </div>

              <div className="flex flex-wrap gap-1">
                <button
                  type="button"
                  onClick={() => setPropCategory('all')}
                  className={cn(
                    'rounded-full border px-2 py-0.5 text-[10px]',
                    propCategory === 'all' ? 'border-orange-500 bg-orange-500 text-white' : 'border-slate-200 text-slate-600',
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
                      propCategory === g.id ? 'border-orange-500 bg-orange-500 text-white' : 'border-slate-200 text-slate-600 hover:border-orange-300',
                    )}
                  >
                    {g.name}
                  </button>
                ))}
              </div>

              <label className="flex items-center justify-between rounded-lg bg-slate-50 px-2.5 py-1.5 text-[11px] text-slate-600">
                <span>Snap to 0.5m grid when placing</span>
                <input type="checkbox" checked={snapGrid} onChange={(e) => setSnapGrid(e.target.checked)} />
              </label>

              <div className="grid max-h-[50vh] grid-cols-2 gap-1.5 overflow-y-auto pr-1">
                {filteredProps.map((prop) => (
                  <button
                    key={prop.id}
                    type="button"
                    onClick={() => placeProp(prop)}
                    className="group flex flex-col items-start rounded-xl border border-slate-200 bg-white p-2 text-left transition hover:border-orange-400 hover:bg-orange-50/40"
                  >
                    <div className="flex w-full items-center justify-between">
                      <span className="truncate text-[11px] font-medium text-slate-800">{prop.name}</span>
                      <Plus className="h-3 w-3 shrink-0 text-orange-500 opacity-70 group-hover:opacity-100" />
                    </div>
                    <span className="mt-0.5 text-[9px] text-slate-400">
                      {prop.category} · {prop.part_count || 0} parts{prop.seats ? ` · ${prop.seats}p` : ''}
                    </span>
                  </button>
                ))}
                {filteredProps.length === 0 && (
                  <p className="col-span-2 py-8 text-center text-xs text-slate-400">No objects match.</p>
                )}
              </div>
            </TabsContent>

            {/* PARAMETRIC MULTI-FLOOR TEMPLATES */}
            <TabsContent value="templates" className="space-y-3">
              <div className="flex items-center gap-1.5">
                <Sparkles className="h-4 w-4 text-orange-500" />
                <p className="text-xs font-semibold text-slate-700">Non-Square Multi-Floor Templates</p>
              </div>
              <Input placeholder="Search templates…" value={search} onChange={(e) => setSearch(e.target.value)} className="h-8 text-xs" />
              <div className="flex gap-1">
                {['all', 'restaurant', 'bar'].map((c) => (
                  <button
                    key={c}
                    type="button"
                    onClick={() => setCategory(c)}
                    className={cn(
                      'rounded-full border px-2.5 py-1 text-[11px]',
                      category === c ? 'border-orange-500 bg-orange-500 text-white' : 'border-slate-200 bg-white text-slate-600',
                    )}
                  >
                    {c === 'all' ? 'All' : c === 'restaurant' ? 'Restaurants / Cafes' : 'Bars / Clubs'}
                  </button>
                ))}
              </div>

              <div className="max-h-52 space-y-1.5 overflow-y-auto pr-1">
                {filteredTemplates.map((tpl) => (
                  <button
                    key={tpl.id}
                    type="button"
                    onClick={() => pickTemplate(tpl)}
                    className={cn(
                      'w-full rounded-xl border p-2 text-left transition-colors',
                      selectedTemplate?.id === tpl.id
                        ? 'border-orange-500 bg-orange-50'
                        : 'border-slate-200 bg-white hover:border-orange-300',
                    )}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="truncate text-xs font-semibold text-slate-800">{tpl.name}</span>
                      <Badge variant="secondary" className="text-[9px]">{tpl.vibe}</Badge>
                    </div>
                    <p className="mt-0.5 text-[10px] font-medium text-orange-600">
                      {(tpl.footprint || 'l_shape').replace(/_/g, ' ')}
                    </p>
                    <p className="mt-0.5 line-clamp-2 text-[10px] text-slate-500">{tpl.description}</p>
                  </button>
                ))}
              </div>

              {selectedTemplate && (
                <div className="space-y-2.5 rounded-xl border border-slate-200 bg-slate-50/70 p-3">
                  <div className="grid grid-cols-2 gap-2">
                    <div>
                      <Label className="text-[11px]">Floors</Label>
                      <Select value={String(params.floors)} onValueChange={(v) => setParams({ ...params, floors: Number(v) })}>
                        <SelectTrigger className="h-8 text-xs"><SelectValue /></SelectTrigger>
                        <SelectContent>
                          <SelectItem value="1">1 Floor</SelectItem>
                          <SelectItem value="2">2 Floors + Stairs</SelectItem>
                          <SelectItem value="3">3 Floors + Elevator</SelectItem>
                        </SelectContent>
                      </Select>
                    </div>
                    <div>
                      <Label className="text-[11px]">Seats / table</Label>
                      <Select value={String(params.seats_per_table)} onValueChange={(v) => setParams({ ...params, seats_per_table: Number(v) })}>
                        <SelectTrigger className="h-8 text-xs"><SelectValue /></SelectTrigger>
                        <SelectContent>
                          {[1, 2, 4, 6, 8, 10].map((n) => <SelectItem key={n} value={String(n)}>{n}</SelectItem>)}
                        </SelectContent>
                      </Select>
                    </div>
                  </div>
                  <div>
                    <Label className="text-[11px]">Tables: {params.tables}</Label>
                    <input
                      type="range"
                      min={2}
                      max={60}
                      value={params.tables}
                      onChange={(e) => setParams({ ...params, tables: Number(e.target.value) })}
                      className="w-full accent-orange-500"
                    />
                  </div>
                  <div>
                    <Label className="text-[11px]">Zone layout</Label>
                    <Select value={params.zone_layout} onValueChange={(v) => setParams({ ...params, zone_layout: v })}>
                      <SelectTrigger className="h-8 text-xs"><SelectValue /></SelectTrigger>
                      <SelectContent>
                        {ZONE_LAYOUTS.map((z) => <SelectItem key={z} value={z}>{z.replace('_', ' ')}</SelectItem>)}
                      </SelectContent>
                    </Select>
                  </div>
                  <p className="text-[10px] text-slate-500">
                    Lighting: {LIGHTING_OPTIONS.find((l) => l.id === selectedTemplate.lighting)?.label || selectedTemplate.lighting}
                  </p>
                  <Button variant="outline" size="sm" className="w-full gap-1" onClick={generatePreview} disabled={busy}>
                    <Wand2 className="h-3.5 w-3.5" /> Generate Preview
                  </Button>
                  <div className="grid grid-cols-2 gap-1.5">
                    <Button size="sm" className="gap-1 bg-orange-500 text-xs hover:bg-orange-600" disabled={busy} onClick={() => saveToSlot('slot_1')}>
                      <Save className="h-3.5 w-3.5" /> {slotById.slot_1?.empty ? 'Save Slot 1' : 'Replace 1'}
                    </Button>
                    <Button size="sm" variant="outline" className="gap-1 text-xs" disabled={busy} onClick={() => saveToSlot('slot_2')}>
                      <Save className="h-3.5 w-3.5" /> {slotById.slot_2?.empty ? 'Save Slot 2' : 'Replace 2'}
                    </Button>
                  </div>
                </div>
              )}
            </TabsContent>
          </Tabs>
        </CardContent>
      </Card>

      <Dialog open={renaming} onOpenChange={(o) => !o && setRenaming(false)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Rename {slotLabel(viewingSlot)}</DialogTitle>
            <DialogDescription>Give this 3D venue a name your team will recognise.</DialogDescription>
          </DialogHeader>
          <Input value={renameValue} onChange={(e) => setRenameValue(e.target.value)} />
          <Button className="mt-2 w-full" onClick={submitRename}>Save name</Button>
        </DialogContent>
      </Dialog>
    </div>
  );
}
