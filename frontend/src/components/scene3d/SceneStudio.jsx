import React, { useState, useEffect, useMemo, useCallback } from 'react';
import { useParams, Link } from 'react-router-dom';
import axios from 'axios';
import { toast } from 'sonner';
import {
  ArrowLeft,
  Building2,
  CheckCircle2,
  Eye,
  Layers,
  Pencil,
  Save,
  Sparkles,
  Trash2,
  Wand2,
  Grid3x3,
} from 'lucide-react';

import { Button } from '../ui/button';
import { Card, CardContent } from '../ui/card';
import { Badge } from '../ui/badge';
import { Input } from '../ui/input';
import { Label } from '../ui/label';
import { Switch } from '../ui/switch';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../ui/select';
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '../ui/dialog';
import { cn } from '../../lib/utils';
import { useConfirm } from '../ui/ConfirmDialog';

import SceneRenderer from './SceneRenderer';
import { LIGHTING_OPTIONS } from './sceneUtils';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

const ZONE_LAYOUTS = ['grid', 'rows', 'perimeter', 'booths', 'u_shape', 'club', 'mixed'];

export default function SceneStudio() {
  const { restaurantId } = useParams();
  const { confirmDialog, ConfirmDialogUI } = useConfirm();

  const [templates, setTemplates] = useState([]);
  const [slots, setSlots] = useState([]);
  const [activeSlot, setActiveSlot] = useState(null);
  const [loading, setLoading] = useState(true);

  const [category, setCategory] = useState('all');
  const [search, setSearch] = useState('');
  const [selectedTemplate, setSelectedTemplate] = useState(null);
  const [params, setParams] = useState({ floors: 1, tables: 12, seats_per_table: 4, zone_layout: 'grid' });
  const [previewScene, setPreviewScene] = useState(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [demoMode, setDemoMode] = useState(false);

  const [viewingSlot, setViewingSlot] = useState(null);
  const [renameSlot, setRenameSlot] = useState(null);
  const [renameValue, setRenameValue] = useState('');

  const fetchSlots = useCallback(async () => {
    try {
      const res = await axios.get(`${API}/v2/restaurants/${restaurantId}/scenes`);
      setSlots(res.data.slots || []);
      setActiveSlot(res.data.active_slot || null);
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to load scene slots');
    }
  }, [restaurantId]);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      setLoading(true);
      try {
        const [tplRes] = await Promise.all([
          axios.get(`${API}/v2/scene/templates`),
          fetchSlots(),
        ]);
        if (cancelled) return;
        setTemplates(tplRes.data.templates || []);
      } catch (err) {
        toast.error(err.response?.data?.detail || 'Failed to load templates');
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [fetchSlots]);

  const pickTemplate = (tpl) => {
    setSelectedTemplate(tpl);
    setParams({
      floors: tpl.defaults?.floors || 1,
      tables: tpl.defaults?.tables || 12,
      seats_per_table: tpl.defaults?.seats_per_table || 4,
      zone_layout: tpl.defaults?.zone_layout || 'grid',
    });
    setPreviewScene(null);
  };

  const loadPreview = useCallback(async () => {
    if (!selectedTemplate) return;
    setPreviewLoading(true);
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
      setPreviewScene(res.data.scene);
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Preview failed');
    } finally {
      setPreviewLoading(false);
    }
  }, [restaurantId, selectedTemplate, params]);

  const saveScene = async (slot) => {
    if (!selectedTemplate) {
      toast.error('Pick a template first');
      return;
    }
    try {
      const res = await axios.post(`${API}/v2/restaurants/${restaurantId}/scenes`, {
        template_id: selectedTemplate.id,
        params,
        name: selectedTemplate.name,
        slot: slot || undefined,
        mark_active: slots.filter((s) => !s.empty).length === 0,
      });
      toast.success(`Saved to ${res.data.scene.slot}`);
      await fetchSlots();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Could not save scene');
    }
  };

  const activate = async (slot) => {
    try {
      await axios.post(`${API}/v2/restaurants/${restaurantId}/scenes/${slot}/activate`);
      toast.success(`${slot} is now live for guests`);
      await fetchSlots();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Activate failed');
    }
  };

  const remove = async (slot) => {
    const ok = await confirmDialog({
      title: `Delete ${slot}?`,
      message: 'This removes the saved 3D model from that slot. If it was live, the other slot is promoted automatically.',
      confirmLabel: 'Delete',
      variant: 'destructive',
    });
    if (!ok) return;
    try {
      const res = await axios.delete(`${API}/v2/restaurants/${restaurantId}/scenes/${slot}`);
      toast.success(res.data.promoted ? `Deleted · ${res.data.promoted} promoted` : 'Slot deleted');
      await fetchSlots();
      if (viewingSlot === slot) setViewingSlot(null);
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Delete failed');
    }
  };

  const openRename = (slot, name) => {
    setRenameSlot(slot);
    setRenameValue(name || '');
  };

  const submitRename = async () => {
    try {
      await axios.put(`${API}/v2/restaurants/${restaurantId}/scenes/${renameSlot}/rename`, {
        name: renameValue,
      });
      toast.success('Renamed');
      setRenameSlot(null);
      await fetchSlots();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Rename failed');
    }
  };

  const viewSlot = async (slot) => {
    try {
      const res = await axios.get(`${API}/v2/restaurants/${restaurantId}/scenes/${slot}`);
      setViewingSlot(slot);
      setPreviewScene(res.data.scene);
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Could not load slot');
    }
  };

  const filtered = useMemo(() => {
    return templates.filter((t) => {
      if (category === 'restaurant' && t.category !== 'restaurant') return false;
      if (category === 'bar' && t.category !== 'bar') return false;
      if (search && !`${t.name} ${t.vibe} ${t.description}`.toLowerCase().includes(search.toLowerCase())) return false;
      return true;
    });
  }, [templates, category, search]);

  const filledSlots = slots.filter((s) => !s.empty);

  return (
    <div className="min-h-screen bg-gradient-to-br from-orange-50 via-amber-50 to-yellow-50 dark:from-background dark:via-background dark:to-muted">
      <div className="sticky top-0 z-20 border-b border-orange-100 bg-white/80 backdrop-blur-sm dark:border-border dark:bg-card/80">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-3 py-3 sm:px-6">
          <div className="flex items-center gap-3">
            <Button variant="ghost" size="sm" asChild>
              <Link to="/dashboard">
                <ArrowLeft className="h-4 w-4" />
              </Link>
            </Button>
            <div className="flex items-center gap-2">
              <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-gradient-to-br from-orange-500 to-amber-500">
                <Layers className="h-5 w-5 text-white" />
              </div>
              <div>
                <h1 className="text-lg font-semibold text-gray-900 dark:text-foreground">3D Venue Studio</h1>
                <p className="text-xs text-gray-500 dark:text-muted-foreground">2 saved model slots · 58 parametric templates</p>
              </div>
            </div>
          </div>
          <Button
            variant={demoMode ? 'default' : 'outline'}
            size="sm"
            onClick={() => setDemoMode((v) => !v)}
            className="gap-2"
          >
            <Eye className="h-4 w-4" />
            {demoMode ? 'Exit Preview as Guest' : 'Preview as Guest'}
          </Button>
        </div>
      </div>

      <div className="mx-auto max-w-7xl px-3 py-6 sm:px-6">
        {/* Slot cards */}
        <div className="mb-6 grid grid-cols-1 gap-4 lg:grid-cols-2">
          {slots.map((slot) => (
            <Card key={slot.slot} className={cn('overflow-hidden', slot.active_for_guests && 'ring-2 ring-orange-400')}>
              <CardContent className="p-4">
                <div className="flex items-start justify-between">
                  <div className="flex items-center gap-2">
                    <div className={cn('flex h-10 w-10 items-center justify-center rounded-lg', slot.empty ? 'bg-gray-100 dark:bg-muted' : 'bg-gradient-to-br from-orange-500 to-amber-500')}>
                      {slot.empty ? <Grid3x3 className="h-5 w-5 text-gray-400" /> : <Building2 className="h-5 w-5 text-white" />}
                    </div>
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="font-semibold capitalize text-gray-900 dark:text-foreground">{slot.slot.replace('_', ' ')}</span>
                        {slot.active_for_guests && (
                          <Badge className="bg-orange-100 text-orange-700 dark:bg-orange-900/30 dark:text-orange-400">
                            <CheckCircle2 className="mr-1 h-3 w-3" /> Live
                          </Badge>
                        )}
                      </div>
                      <p className="text-xs text-gray-500 dark:text-muted-foreground">
                        {slot.empty ? 'Empty — save a template to use' : slot.name}
                      </p>
                    </div>
                  </div>
                </div>

                {!slot.empty && (
                  <div className="mt-3 flex flex-wrap gap-2 text-[11px] text-gray-500 dark:text-muted-foreground">
                    <span className="rounded-full bg-gray-100 px-2 py-0.5 dark:bg-muted">{slot.template_id}</span>
                    <span className="rounded-full bg-gray-100 px-2 py-0.5 dark:bg-muted">{slot.category}</span>
                    {slot.params && <span className="rounded-full bg-gray-100 px-2 py-0.5 dark:bg-muted">{slot.params.tables} tables</span>}
                  </div>
                )}

                <div className="mt-4 flex flex-wrap gap-2">
                  {!slot.empty && (
                    <>
                      <Button size="sm" variant="outline" className="gap-1" onClick={() => viewSlot(slot.slot)}>
                        <Eye className="h-3.5 w-3.5" /> View
                      </Button>
                      {!slot.active_for_guests && (
                        <Button size="sm" className="gap-1 bg-orange-500 hover:bg-orange-600" onClick={() => activate(slot.slot)}>
                          <CheckCircle2 className="h-3.5 w-3.5" /> Set Live
                        </Button>
                      )}
                      <Button size="sm" variant="outline" className="gap-1" onClick={() => openRename(slot.slot, slot.name)}>
                        <Pencil className="h-3.5 w-3.5" /> Rename
                      </Button>
                      <Button
                        size="sm"
                        variant="outline"
                        className="gap-1 border-red-200 text-red-600 hover:bg-red-50 dark:border-red-900/50"
                        onClick={() => remove(slot.slot)}
                      >
                        <Trash2 className="h-3.5 w-3.5" /> Delete
                      </Button>
                    </>
                  )}
                  {slot.empty && (
                    <Button
                      size="sm"
                      variant="outline"
                      className="gap-1"
                      disabled={!selectedTemplate}
                      onClick={() => saveScene(slot.slot)}
                    >
                      <Save className="h-3.5 w-3.5" /> Save selected template here
                    </Button>
                  )}
                </div>
              </CardContent>
            </Card>
          ))}
        </div>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-[1fr_380px]">
          {/* Preview */}
          <Card className="overflow-hidden">
            <div className="relative h-[420px] w-full bg-slate-900 lg:h-[560px]">
              {previewScene ? (
                <SceneRenderer
                  scene={previewScene}
                  showLabels
                  showZones
                  animateNpcs={!demoMode}
                  className="h-full w-full"
                />
              ) : (
                <div className="flex h-full flex-col items-center justify-center text-center text-slate-400">
                  <Wand2 className="mb-3 h-10 w-10" />
                  <p className="text-sm">Pick a template and hit Generate Preview</p>
                </div>
              )}
              {demoMode && (
                <div className="absolute left-3 top-3 rounded-full bg-purple-600/90 px-3 py-1 text-xs font-medium text-white shadow">
                  Preview as Guest (demo)
                </div>
              )}
              {previewLoading && (
                <div className="absolute inset-0 flex items-center justify-center bg-black/40">
                  <div className="h-10 w-10 animate-spin rounded-full border-b-2 border-white" />
                </div>
              )}
            </div>
          </Card>

          {/* Controls */}
          <div className="space-y-4">
            <Card>
              <CardContent className="space-y-3 p-4">
                <div className="flex items-center gap-2">
                  <Sparkles className="h-4 w-4 text-orange-500" />
                  <p className="text-sm font-semibold text-gray-900 dark:text-foreground">Template gallery</p>
                </div>
                <div className="flex gap-2">
                  <Input placeholder="Search templates…" value={search} onChange={(e) => setSearch(e.target.value)} />
                </div>
                <div className="flex gap-1">
                  {['all', 'restaurant', 'bar'].map((c) => (
                    <button
                      key={c}
                      type="button"
                      onClick={() => setCategory(c)}
                      className={cn(
                        'rounded-full border px-3 py-1 text-xs capitalize',
                        category === c ? 'border-orange-500 bg-orange-500 text-white' : 'border-slate-200 bg-white text-slate-600 dark:border-border dark:bg-card dark:text-muted-foreground',
                      )}
                    >
                      {c === 'all' ? 'All' : c === 'restaurant' ? 'Restaurants / Cafes' : 'Bars / Clubs'}
                    </button>
                  ))}
                </div>
                <div className="max-h-64 space-y-1 overflow-y-auto pr-1">
                  {filtered.map((tpl) => (
                    <button
                      key={tpl.id}
                      type="button"
                      onClick={() => pickTemplate(tpl)}
                      className={cn(
                        'w-full rounded-lg border p-2 text-left transition-colors',
                        selectedTemplate?.id === tpl.id
                          ? 'border-orange-500 bg-orange-50 dark:bg-orange-950/20'
                          : 'border-slate-200 bg-white hover:border-orange-300 dark:border-border dark:bg-card',
                      )}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-sm font-medium text-gray-800 dark:text-foreground">{tpl.name}</span>
                        <Badge variant="secondary" className="text-[10px]">{tpl.vibe}</Badge>
                      </div>
                      <p className="mt-0.5 line-clamp-2 text-[11px] text-gray-500 dark:text-muted-foreground">{tpl.description}</p>
                    </button>
                  ))}
                  {filtered.length === 0 && <p className="py-6 text-center text-xs text-slate-400">No templates match.</p>}
                </div>
              </CardContent>
            </Card>

            {selectedTemplate && (
              <Card>
                <CardContent className="space-y-3 p-4">
                  <p className="text-sm font-semibold text-gray-900 dark:text-foreground">Scale parameters</p>
                  <div className="grid grid-cols-2 gap-3">
                    <div className="space-y-1">
                      <Label className="text-xs">Floors</Label>
                      <Select value={String(params.floors)} onValueChange={(v) => setParams({ ...params, floors: Number(v) })}>
                        <SelectTrigger><SelectValue /></SelectTrigger>
                        <SelectContent>
                          {[1, 2, 3].map((n) => <SelectItem key={n} value={String(n)}>{n}</SelectItem>)}
                        </SelectContent>
                      </Select>
                    </div>
                    <div className="space-y-1">
                      <Label className="text-xs">Seats / table</Label>
                      <Select value={String(params.seats_per_table)} onValueChange={(v) => setParams({ ...params, seats_per_table: Number(v) })}>
                        <SelectTrigger><SelectValue /></SelectTrigger>
                        <SelectContent>
                          {[1, 2, 4, 6, 8, 10].map((n) => <SelectItem key={n} value={String(n)}>{n}</SelectItem>)}
                        </SelectContent>
                      </Select>
                    </div>
                  </div>
                  <div className="space-y-1">
                    <Label className="text-xs">Tables: {params.tables}</Label>
                    <input
                      type="range"
                      min={2}
                      max={60}
                      value={params.tables}
                      onChange={(e) => setParams({ ...params, tables: Number(e.target.value) })}
                      className="w-full accent-orange-500"
                    />
                  </div>
                  <div className="space-y-1">
                    <Label className="text-xs">Zone layout</Label>
                    <Select value={params.zone_layout} onValueChange={(v) => setParams({ ...params, zone_layout: v })}>
                      <SelectTrigger><SelectValue /></SelectTrigger>
                      <SelectContent>
                        {ZONE_LAYOUTS.map((z) => <SelectItem key={z} value={z}>{z.replace('_', ' ')}</SelectItem>)}
                      </SelectContent>
                    </Select>
                  </div>
                  <p className="text-[11px] text-gray-500 dark:text-muted-foreground">
                    Lighting preset: {LIGHTING_OPTIONS.find((l) => l.id === selectedTemplate.lighting)?.label || selectedTemplate.lighting}
                  </p>

                  <div className="flex gap-2">
                    <Button variant="outline" className="flex-1 gap-1" onClick={loadPreview}>
                      <Wand2 className="h-4 w-4" /> Generate Preview
                    </Button>
                  </div>
                  <div className="flex gap-2">
                    <Button
                      className="flex-1 gap-1 bg-orange-500 hover:bg-orange-600"
                      disabled={filledSlots.length >= 2}
                      onClick={() => saveScene(undefined)}
                    >
                      <Save className="h-4 w-4" /> {filledSlots.length >= 2 ? 'Both slots full' : 'Save to free slot'}
                    </Button>
                  </div>
                </CardContent>
              </Card>
            )}
          </div>
        </div>
      </div>

      <Dialog open={Boolean(renameSlot)} onOpenChange={(o) => !o && setRenameSlot(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Rename {renameSlot}</DialogTitle>
            <DialogDescription>Give this 3D model a friendly name your staff will recognise.</DialogDescription>
          </DialogHeader>
          <Input value={renameValue} onChange={(e) => setRenameValue(e.target.value)} />
          <Button className="mt-2 w-full" onClick={submitRename}>Save name</Button>
        </DialogContent>
      </Dialog>

      <ConfirmDialogUI />
    </div>
  );
}
