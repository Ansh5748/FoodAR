import React, { useState, useEffect, useMemo, useCallback } from 'react';
import { useParams, Link } from 'react-router-dom';
import axios from 'axios';
import { toast } from 'sonner';
import {
  ArrowLeft,
  Clock,
  Users,
  CalendarDays,
  UtensilsCrossed,
  Check,
  Eye,
  Grid2x2,
  Plus,
  Minus,
  Ban,
} from 'lucide-react';

import { Button } from '../ui/button';
import { Card, CardContent } from '../ui/card';
import { Input } from '../ui/input';
import { Label } from '../ui/label';
import { Badge } from '../ui/badge';
import { Switch } from '../ui/switch';
import { Textarea } from '../ui/textarea';
import { Select, SelectTrigger, SelectValue, SelectContent, SelectItem } from '../ui/select';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from '../ui/dialog';
import { cn } from '../../lib/utils';

import FloorCanvas from '../floor3d/FloorCanvas';
import Floor2DMap from '../floor3d/Floor2DMap';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

const OCCASION_LABELS = {
  birthday: 'Birthday',
  anniversary: 'Anniversary',
  date_night: 'Date night',
  business: 'Business',
  family: 'Family',
  celebration: 'Celebration',
  other: 'Other',
};

function Countdown({ expiresAt, onExpire }) {
  const [remaining, setRemaining] = useState(0);

  useEffect(() => {
    if (!expiresAt) return undefined;
    const target = new Date(expiresAt).getTime();
    const tick = () => {
      const diff = Math.max(0, Math.floor((target - Date.now()) / 1000));
      setRemaining(diff);
      if (diff <= 0 && onExpire) onExpire();
    };
    tick();
    const id = setInterval(tick, 1000);
    return () => clearInterval(id);
  }, [expiresAt]);

  const mm = String(Math.floor(remaining / 60)).padStart(2, '0');
  const ss = String(remaining % 60).padStart(2, '0');
  return (
    <span className={cn('font-mono font-semibold', remaining <= 30 ? 'text-red-600' : 'text-orange-700')}>
      {mm}:{ss}
    </span>
  );
}

export default function BookingFlow() {
  const { restaurantId } = useParams();

  const [settings, setSettings] = useState(null);
  const [floorView, setFloorView] = useState({ floors: [], table_count: 0 });
  const [menuItems, setMenuItems] = useState([]);
  const [availability, setAvailability] = useState(null);
  const [loading, setLoading] = useState(true);
  const [loadAvail, setLoadAvail] = useState(false);

  const [date, setDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [partySize, setPartySize] = useState(2);
  const [zone, setZone] = useState('all');

  const [selectedSlot, setSelectedSlot] = useState(null);
  const [selectedTable, setSelectedTable] = useState(null);
  const [hold, setHold] = useState(null);
  const [holdExpired, setHoldExpired] = useState(false);

  const [is2D, setIs2D] = useState(false);
  const [viewFromTable, setViewFromTable] = useState(false);

  const [form, setForm] = useState({
    guest_name: '',
    guest_email: '',
    guest_phone: '',
    occasion: '',
    high_chair: false,
    allergy_notes: '',
    special_requests: '',
  });
  const [preorder, setPreorder] = useState({});
  const [submitting, setSubmitting] = useState(false);
  const [confirmed, setConfirmed] = useState(null);

  const [waitlistOpen, setWaitlistOpen] = useState(false);
  const [waitlistForm, setWaitlistForm] = useState({ guest_name: '', guest_email: '', guest_phone: '', notes: '' });

  // ---- initial load ----------------------------------------------------------
  useEffect(() => {
    let cancelled = false;
    (async () => {
      setLoading(true);
      try {
        const [settingsRes, floorRes, menuRes] = await Promise.all([
          axios.get(`${API}/v2/public/restaurants/${restaurantId}/booking-settings`),
          axios.get(`${API}/v2/public/restaurants/${restaurantId}/floor-view`),
          axios.get(`${API}/public/restaurants/${restaurantId}/food-items`).catch(() => ({ data: [] })),
        ]);
        if (cancelled) return;
        setSettings(settingsRes.data);
        setFloorView(floorRes.data);
        setMenuItems(menuRes.data || []);
        setPartySize(Math.max(2, settingsRes.data.min_party_size || 1));
      } catch (err) {
        toast.error(err.response?.data?.detail || 'Failed to load booking info');
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [restaurantId]);

  const loadAvailability = useCallback(async () => {
    setLoadAvail(true);
    setSelectedSlot(null);
    setSelectedTable(null);
    try {
      const res = await axios.get(`${API}/v2/public/restaurants/${restaurantId}/availability`, {
        params: { date, party_size: partySize, zone: zone === 'all' ? undefined : zone },
      });
      setAvailability(res.data);
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to load availability');
    } finally {
      setLoadAvail(false);
    }
  }, [restaurantId, date, partySize, zone]);

  useEffect(() => {
    if (!loading) loadAvailability();
  }, [loading, loadAvailability]);

  // ---- derived scene ---------------------------------------------------------
  const floorObjects = useMemo(() => {
    const floors = floorView.floors || [];
    return floors.flatMap((f) => f.objects || []);
  }, [floorView]);

  const availableIds = useMemo(() => {
    if (!selectedSlot) return null;
    const slot = (availability?.slots || []).find((s) => s.start === selectedSlot);
    return new Set((slot?.available_tables || []).map((t) => t.table_id));
  }, [availability, selectedSlot]);

  const statusById = useMemo(() => {
    const map = {};
    floorObjects.forEach((o) => {
      if (!o.table_id) return;
      if (!availableIds) {
        map[o.table_id] = o.maintenance ? 'blocked' : 'free';
      } else {
        map[o.table_id] = availableIds.has(o.table_id) ? 'free' : 'occupied';
      }
    });
    return map;
  }, [floorObjects, availableIds]);

  const selectedSlotData = (availability?.slots || []).find((s) => s.start === selectedSlot) || null;

  const seatedByTable = useMemo(() => {
    if (!selectedTable) return {};
    return { [selectedTable.table_id]: partySize };
  }, [selectedTable, partySize]);

  const viewPreset = useMemo(() => {
    if (!viewFromTable || !selectedTable) return null;
    const p = selectedTable.position || { x: 0, z: 0 };
    return { target: [p.x || 0, 0.75, p.z || 0], position: [p.x || 0, 1.45, (p.z || 0) + 1.9] };
  }, [viewFromTable, selectedTable]);

  // ---- actions ---------------------------------------------------------------
  const createHold = async () => {
    if (!selectedSlot || !selectedTable) {
      toast.error('Pick a time and a table first');
      return;
    }
    try {
      const res = await axios.post(`${API}/v2/public/restaurants/${restaurantId}/bookings/hold`, {
        party_size: partySize,
        slot_start: selectedSlot,
        table_id: selectedTable.table_id,
        zone: zone === 'all' ? null : zone,
        guest_name: form.guest_name || null,
      });
      setHold(res.data);
      setHoldExpired(false);
      toast.success('Table held for 4 minutes — complete your booking');
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Could not hold that table');
    }
  };

  const submitBooking = async () => {
    if (!hold) return;
    if (!form.guest_name.trim() || !form.guest_email.trim()) {
      toast.error('Name and email are required');
      return;
    }
    setSubmitting(true);
    try {
      const preorderItems = Object.entries(preorder)
        .filter(([, qty]) => qty > 0)
        .map(([id, qty]) => {
          const item = menuItems.find((m) => m.id === id);
          return {
            food_item_id: id,
            name: item?.name || 'Item',
            quantity: qty,
            price: Number(item?.price) || 0,
          };
        });
      const res = await axios.post(`${API}/v2/public/bookings/confirm`, {
        token: hold.token,
        guest_name: form.guest_name,
        guest_email: form.guest_email,
        guest_phone: form.guest_phone || null,
        occasion: form.occasion || null,
        high_chair: form.high_chair,
        allergy_notes: form.allergy_notes || null,
        special_requests: form.special_requests || null,
        preorder_items: preorderItems,
      });
      setConfirmed(res.data);
      toast.success('Booking confirmed! Check your email for the confirmation.');
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Could not confirm booking');
    } finally {
      setSubmitting(false);
    }
  };

  const joinWaitlist = async () => {
    if (!waitlistForm.guest_name.trim()) {
      toast.error('Please enter your name');
      return;
    }
    try {
      const res = await axios.post(`${API}/v2/public/restaurants/${restaurantId}/waitlist`, {
        guest_name: waitlistForm.guest_name,
        guest_email: waitlistForm.guest_email || null,
        guest_phone: waitlistForm.guest_phone || null,
        party_size: partySize,
        desired_time: selectedSlot || null,
        notes: waitlistForm.notes || null,
      });
      toast.success(`Added to waitlist · position ${res.data.position} (~${res.data.estimated_wait_minutes} min)`);
      setWaitlistOpen(false);
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Could not join waitlist');
    }
  };

  const setPreorderQty = (id, qty) => setPreorder((prev) => ({ ...prev, [id]: Math.max(0, qty) }));

  // ---- render ----------------------------------------------------------------
  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#FFF7ED]">
        <div className="h-10 w-10 animate-spin rounded-full border-b-2 border-orange-600" />
      </div>
    );
  }

  const currencySymbol = settings?.currency_symbol || '₹';
  const minParty = settings?.min_party_size || 1;
  const maxParty = settings?.max_party_size || 12;

  if (confirmed) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#FFF7ED] p-4">
        <Card className="w-full max-w-lg">
          <CardContent className="p-8 text-center">
            <div className="mx-auto mb-4 flex h-16 w-16 items-center justify-center rounded-full bg-green-100">
              <Check className="h-8 w-8 text-green-600" />
            </div>
            <h2 className="mb-1 text-2xl font-semibold text-slate-800">Table booked!</h2>
            <p className="mb-6 text-sm text-slate-500">
              {confirmed.table_label || confirmed.table?.label} · {confirmed.slot_label || ''} · Party of{' '}
              {confirmed.party_size || partySize}
            </p>
            <p className="mb-6 text-xs text-slate-400">
              A confirmation email has been sent. Use the link below in the email to modify or cancel.
            </p>
            <div className="flex flex-col gap-2">
              <Button asChild>
                <Link to={`/booking/manage?token=${confirmed.status_token || hold?.token || ''}`}>
                  Manage this booking
                </Link>
              </Button>
              <Button variant="outline" asChild>
                <Link to={`/menu/${restaurantId}`}>Back to menu</Link>
              </Button>
            </div>
          </CardContent>
        </Card>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#FFF7ED]">
      <div className="mx-auto max-w-6xl px-4 py-6">
        <Button variant="ghost" size="sm" asChild className="mb-4">
          <Link to={`/menu/${restaurantId}`}>
            <ArrowLeft className="h-4 w-4" /> Back to menu
          </Link>
        </Button>

        <div className="mb-6">
          <h1 className="font-serif text-3xl text-orange-900">Book a table</h1>
          <p className="text-sm text-slate-500">
            {settings?.restaurant_name} · {settings?.open_time}–{settings?.close_time}
            {settings?.tax_label ? ` · ${settings.tax_label} ${settings.tax_rate || 0}%` : ''}
          </p>
        </div>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-[380px_1fr]">
          {/* Left: controls */}
          <div className="space-y-4">
            <Card>
              <CardContent className="space-y-4 p-4">
                <div className="grid grid-cols-2 gap-3">
                  <div className="space-y-1">
                    <Label className="flex items-center gap-1 text-xs">
                      <CalendarDays className="h-3.5 w-3.5" /> Date
                    </Label>
                    <Input type="date" value={date} onChange={(e) => setDate(e.target.value)} />
                  </div>
                  <div className="space-y-1">
                    <Label className="flex items-center gap-1 text-xs">
                      <Users className="h-3.5 w-3.5" /> Party size
                    </Label>
                    <Select value={String(partySize)} onValueChange={(v) => setPartySize(Number(v))}>
                      <SelectTrigger>
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        {Array.from({ length: maxParty - minParty + 1 }, (_, i) => minParty + i).map((n) => (
                          <SelectItem key={n} value={String(n)}>
                            {n} {n === 1 ? 'guest' : 'guests'}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  </div>
                </div>

                {availability?.zones?.length > 0 && (
                  <div className="space-y-1">
                    <Label className="text-xs">Zone</Label>
                    <div className="flex flex-wrap gap-1">
                      <button
                        type="button"
                        onClick={() => setZone('all')}
                        className={cn(
                          'rounded-full border px-3 py-1 text-xs',
                          zone === 'all' ? 'border-orange-500 bg-orange-500 text-white' : 'border-slate-200 bg-white text-slate-600'
                        )}
                      >
                        All
                      </button>
                      {availability.zones.map((z) => (
                        <button
                          key={z}
                          type="button"
                          onClick={() => setZone(z)}
                          className={cn(
                            'rounded-full border px-3 py-1 text-xs',
                            zone === z ? 'border-orange-500 bg-orange-500 text-white' : 'border-slate-200 bg-white text-slate-600'
                          )}
                        >
                          {z}
                        </button>
                      ))}
                    </div>
                  </div>
                )}

                <div className="flex gap-2">
                  <Button variant="outline" size="sm" className="flex-1" onClick={() => setWaitlistOpen(true)}>
                    <Clock className="h-4 w-4" /> Join waitlist
                  </Button>
                  <Button variant={is2D ? 'default' : 'outline'} size="sm" onClick={() => setIs2D((v) => !v)}>
                    <Grid2x2 className="h-4 w-4" /> {is2D ? '3D' : '2D'}
                  </Button>
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardContent className="p-4">
                <p className="mb-3 flex items-center gap-1 text-xs font-semibold uppercase tracking-wide text-slate-500">
                  <Clock className="h-3.5 w-3.5" /> Available times
                </p>
                {loadAvail ? (
                  <div className="py-8 text-center text-sm text-slate-400">Loading…</div>
                ) : (
                  <div className="grid grid-cols-3 gap-2">
                    {(availability?.slots || []).map((slot) => {
                      const disabled = slot.available_count === 0 || slot.is_past;
                      return (
                        <button
                          key={slot.start}
                          type="button"
                          disabled={disabled}
                          onClick={() => {
                            setSelectedSlot(slot.start);
                            setSelectedTable(null);
                            setHold(null);
                          }}
                          className={cn(
                            'rounded-lg border px-2 py-2 text-center text-sm transition-colors',
                            selectedSlot === slot.start
                              ? 'border-orange-500 bg-orange-500 text-white'
                              : disabled
                                ? 'cursor-not-allowed border-slate-100 bg-slate-50 text-slate-300'
                                : 'border-slate-200 bg-white text-slate-700 hover:border-orange-400'
                          )}
                        >
                          <div className="font-medium">{slot.label}</div>
                          <div className="text-[10px] opacity-80">
                            {slot.is_past ? 'past' : slot.status_label || (slot.available_count === 0 ? 'Full' : `${slot.available_count} free`)}
                          </div>
                        </button>
                      );
                    })}
                    {(availability?.slots || []).length === 0 && (
                      <p className="col-span-3 py-6 text-center text-xs text-slate-400">
                        No open slots for this date.
                      </p>
                    )}
                  </div>
                )}
              </CardContent>
            </Card>
          </div>

          {/* Right: floor + tables + confirm */}
          <div className="space-y-4">
            <Card className="overflow-hidden">
              <div className="relative h-[360px] w-full bg-slate-900">
                {is2D ? (
                  <Floor2DMap
                    objects={floorObjects}
                    gridSize={floorView.floors?.[0]?.grid_size || 20}
                    selectedId={selectedTable?.objectId || null}
                    statusById={statusById}
                    showLabels
                    onSelect={null}
                  />
                ) : (
                  <FloorCanvas
                    objects={floorObjects}
                    lighting={floorView.floors?.[0]?.lighting || { mode: 'day' }}
                    gridSize={floorView.floors?.[0]?.grid_size || 20}
                    showLabels
                    statusById={statusById}
                    seatedByTable={seatedByTable}
                    viewPreset={viewPreset}
                  />
                )}
                {selectedTable && (
                  <div className="absolute right-3 top-3 flex gap-2">
                    <Button size="sm" variant={viewFromTable ? 'default' : 'outline'} onClick={() => setViewFromTable((v) => !v)}>
                      <Eye className="h-4 w-4" /> View from table
                    </Button>
                  </div>
                )}
                {!selectedSlot && (
                  <div className="pointer-events-none absolute inset-x-0 bottom-3 mx-auto w-fit rounded-full bg-white/90 px-4 py-1.5 text-xs text-slate-600 shadow">
                    Pick a time to see which tables are free
                  </div>
                )}
              </div>
            </Card>

            {selectedSlotData && (
              <Card>
                <CardContent className="p-4">
                  <p className="mb-3 text-xs font-semibold uppercase tracking-wide text-slate-500">
                    Tables free at {selectedSlotData.label}
                  </p>
                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                    {selectedSlotData.available_tables.map((t) => (
                      <button
                        key={t.table_id}
                        type="button"
                        onClick={() => {
                          setSelectedTable({ ...t, objectId: t.table_id });
                          setHold(null);
                        }}
                        className={cn(
                          'rounded-xl border p-3 text-left transition-colors',
                          selectedTable?.table_id === t.table_id
                            ? 'border-orange-500 bg-orange-50'
                            : 'border-slate-200 bg-white hover:border-orange-300'
                        )}
                      >
                        <div className="flex items-center justify-between">
                          <span className="font-semibold text-slate-800">{t.label}</span>
                          <Badge variant="secondary" className="text-[10px]">
                            {t.shape || 'table'}
                          </Badge>
                        </div>
                        <div className="mt-1 text-[11px] text-slate-500">
                          {t.zone || 'unassigned'} · seats {t.min_seats}-{t.max_seats}
                        </div>
                        {t.perks?.length > 0 && (
                          <div className="mt-2 flex flex-wrap gap-1">
                            {t.perks.map((p) => (
                              <span key={p} className="rounded-full bg-orange-100 px-2 py-0.5 text-[10px] text-orange-700">
                                {p}
                              </span>
                            ))}
                          </div>
                        )}
                      </button>
                    ))}
                    {selectedSlotData.available_tables.length === 0 && (
                      <p className="col-span-2 py-4 text-center text-xs text-slate-400">
                        No tables big enough for {partySize} guests.
                      </p>
                    )}
                  </div>
                </CardContent>
              </Card>
            )}

            {selectedTable && !hold && (
              <Button className="w-full" size="lg" onClick={createHold}>
                Hold {selectedTable.label} for 4 minutes
              </Button>
            )}

            {hold && (
              <Card className={cn(holdExpired && 'opacity-60')}>
                <CardContent className="space-y-4 p-4">
                  <div className="flex items-center justify-between rounded-lg bg-orange-50 px-3 py-2">
                    <div className="text-sm text-orange-800">
                      Holding <strong>{hold.table?.label}</strong> at {selectedSlotData?.label}
                    </div>
                    <div className="text-sm">
                      {holdExpired ? <span className="font-semibold text-red-600">expired</span> : <Countdown expiresAt={hold.hold_expires_at} onExpire={() => setHoldExpired(true)} />}
                    </div>
                  </div>

                  {holdExpired ? (
                    <Button className="w-full" onClick={createHold}>
                      Re-hold this table
                    </Button>
                  ) : (
                    <>
                      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                        <div className="space-y-1">
                          <Label className="text-xs">Name *</Label>
                          <Input value={form.guest_name} onChange={(e) => setForm({ ...form, guest_name: e.target.value })} />
                        </div>
                        <div className="space-y-1">
                          <Label className="text-xs">Email *</Label>
                          <Input type="email" value={form.guest_email} onChange={(e) => setForm({ ...form, guest_email: e.target.value })} />
                        </div>
                        <div className="space-y-1">
                          <Label className="text-xs">Phone</Label>
                          <Input value={form.guest_phone} onChange={(e) => setForm({ ...form, guest_phone: e.target.value })} />
                        </div>
                        <div className="space-y-1">
                          <Label className="text-xs">Occasion</Label>
                          <Select value={form.occasion || '__none'} onValueChange={(v) => setForm({ ...form, occasion: v === '__none' ? '' : v })}>
                            <SelectTrigger>
                              <SelectValue placeholder="None" />
                            </SelectTrigger>
                            <SelectContent>
                              <SelectItem value="__none">None</SelectItem>
                              {(settings?.occasions || []).map((o) => (
                                <SelectItem key={o} value={o}>
                                  {OCCASION_LABELS[o] || o}
                                </SelectItem>
                              ))}
                            </SelectContent>
                          </Select>
                        </div>
                      </div>

                      <div className="flex items-center justify-between rounded-lg border px-3 py-2">
                        <Label className="text-sm">High chair needed</Label>
                        <Switch checked={form.high_chair} onCheckedChange={(v) => setForm({ ...form, high_chair: v })} />
                      </div>

                      <div className="space-y-1">
                        <Label className="text-xs">Allergies / dietary notes</Label>
                        <Textarea
                          rows={2}
                          value={form.allergy_notes}
                          onChange={(e) => setForm({ ...form, allergy_notes: e.target.value })}
                          placeholder="e.g. nut allergy, vegan"
                        />
                      </div>
                      <div className="space-y-1">
                        <Label className="text-xs">Special requests</Label>
                        <Textarea
                          rows={2}
                          value={form.special_requests}
                          onChange={(e) => setForm({ ...form, special_requests: e.target.value })}
                          placeholder="Window seat, birthday cake, etc."
                        />
                      </div>

                      {settings?.accept_preorders && menuItems.length > 0 && (
                        <div className="space-y-2 rounded-lg border p-3">
                          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                            Pre-order (optional)
                          </p>
                          <div className="max-h-52 space-y-2 overflow-y-auto pr-1">
                            {menuItems.map((item) => (
                              <div key={item.id} className="flex items-center justify-between gap-2">
                                <div className="min-w-0">
                                  <div className="truncate text-sm text-slate-700">{item.name}</div>
                                  <div className="text-[11px] text-slate-400">
                                    {currencySymbol}
                                    {Number(item.price || 0).toFixed(0)}
                                  </div>
                                </div>
                                <div className="flex items-center gap-1">
                                  <Button size="icon" variant="outline" className="h-7 w-7" onClick={() => setPreorderQty(item.id, (preorder[item.id] || 0) - 1)}>
                                    <Minus className="h-3 w-3" />
                                  </Button>
                                  <span className="w-6 text-center text-sm">{preorder[item.id] || 0}</span>
                                  <Button size="icon" variant="outline" className="h-7 w-7" onClick={() => setPreorderQty(item.id, (preorder[item.id] || 0) + 1)}>
                                    <Plus className="h-3 w-3" />
                                  </Button>
                                </div>
                              </div>
                            ))}
                          </div>
                        </div>
                      )}

                      <Button className="w-full" size="lg" onClick={submitBooking} disabled={submitting}>
                        {submitting ? 'Confirming…' : 'Confirm booking'}
                      </Button>
                    </>
                  )}
                </CardContent>
              </Card>
            )}
          </div>
        </div>
      </div>

      {/* Waitlist dialog */}
      <Dialog open={waitlistOpen} onOpenChange={setWaitlistOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Join the waitlist</DialogTitle>
            <DialogDescription>
              We&apos;ll text you when a table for {partySize} opens up.
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-3">
            <div className="space-y-1">
              <Label className="text-xs">Name *</Label>
              <Input value={waitlistForm.guest_name} onChange={(e) => setWaitlistForm({ ...waitlistForm, guest_name: e.target.value })} />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div className="space-y-1">
                <Label className="text-xs">Email</Label>
                <Input value={waitlistForm.guest_email} onChange={(e) => setWaitlistForm({ ...waitlistForm, guest_email: e.target.value })} />
              </div>
              <div className="space-y-1">
                <Label className="text-xs">Phone</Label>
                <Input value={waitlistForm.guest_phone} onChange={(e) => setWaitlistForm({ ...waitlistForm, guest_phone: e.target.value })} />
              </div>
            </div>
            <div className="space-y-1">
              <Label className="text-xs">Notes</Label>
              <Textarea rows={2} value={waitlistForm.notes} onChange={(e) => setWaitlistForm({ ...waitlistForm, notes: e.target.value })} />
            </div>
            <Button className="w-full" onClick={joinWaitlist}>
              Join waitlist
            </Button>
          </div>
        </DialogContent>
      </Dialog>

      {!availability?.table_count && availability && (
        <div className="mx-auto mt-6 flex max-w-6xl items-center gap-2 rounded-xl bg-amber-50 p-3 text-xs text-amber-700">
          <Ban className="h-4 w-4" />
          No tables are configured yet. Ask the restaurant to build their 3D floor.
        </div>
      )}
    </div>
  );
}
