import React, { useState, useEffect, useCallback } from 'react';
import { useParams, Link } from 'react-router-dom';
import axios from 'axios';
import { toast } from 'sonner';
import { ArrowLeft, LayoutGrid, Plus, Users, CalendarDays, Clock, Check, X, Ban, UserCheck } from 'lucide-react';

import { Button } from '../ui/button';
import { Card, CardContent } from '../ui/card';
import { Input } from '../ui/input';
import { Label } from '../ui/label';
import { Badge } from '../ui/badge';
import { Switch } from '../ui/switch';
import { Tabs, TabsList, TabsTrigger, TabsContent } from '../ui/tabs';
import { Select, SelectTrigger, SelectValue, SelectContent, SelectItem } from '../ui/select';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '../ui/dialog';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

const STATUS_STYLES = {
  held: 'bg-amber-100 text-amber-700',
  confirmed: 'bg-blue-100 text-blue-700',
  seated: 'bg-green-100 text-green-700',
  completed: 'bg-slate-100 text-slate-600',
  cancelled: 'bg-red-100 text-red-600',
  no_show: 'bg-rose-100 text-rose-700',
  expired: 'bg-slate-100 text-slate-500',
};

function formatLocal(iso, tzOffsetMinutes) {
  if (!iso) return { date: '', time: '' };
  const d = new Date(iso);
  const local = new Date(d.getTime() + (tzOffsetMinutes || 0) * 60000);
  return { date: local.toISOString().slice(0, 10), time: local.toISOString().slice(11, 16) };
}

export default function BookingsManager() {
  const { restaurantId } = useParams();

  const [tab, setTab] = useState('bookings');
  const [bookings, setBookings] = useState([]);
  const [waitlist, setWaitlist] = useState([]);
  const [tables, setTables] = useState([]);
  const [settings, setSettings] = useState(null);
  const [statusFilter, setStatusFilter] = useState('active');
  const [dateFilter, setDateFilter] = useState('');
  const [loading, setLoading] = useState(true);

  const [showCreate, setShowCreate] = useState(false);
  const [createForm, setCreateForm] = useState({
    slot_start: '',
    party_size: 2,
    guest_name: '',
    guest_email: '',
    guest_phone: '',
    zone: '',
    occasion: '',
    high_chair: false,
    special_requests: '',
  });
  const [seatTarget, setSeatTarget] = useState(null);

  const tz = settings?.tz_offset_minutes ?? 330;

  const loadBookings = useCallback(async () => {
    try {
      const params = {};
      if (statusFilter === 'active') params.status = 'held,confirmed,seated';
      else if (statusFilter !== 'all') params.status = statusFilter;
      if (dateFilter) params.date = dateFilter;
      const res = await axios.get(`${API}/v2/restaurants/${restaurantId}/bookings`, { params });
      setBookings(res.data);
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to load bookings');
    }
  }, [restaurantId, statusFilter, dateFilter]);

  const loadWaitlist = useCallback(async () => {
    try {
      const res = await axios.get(`${API}/v2/restaurants/${restaurantId}/waitlist`, { params: { status: 'waiting,notified' } });
      setWaitlist(res.data);
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to load waitlist');
    }
  }, [restaurantId]);

  const loadSettings = useCallback(async () => {
    try {
      const res = await axios.get(`${API}/v2/restaurants/${restaurantId}/booking-settings`);
      setSettings(res.data);
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to load settings');
    }
  }, [restaurantId]);

  useEffect(() => {
    (async () => {
      setLoading(true);
      await Promise.all([loadBookings(), loadWaitlist(), loadSettings()]);
      try {
        const t = await axios.get(`${API}/v2/restaurants/${restaurantId}/tables`);
        setTables(t.data);
      } catch (err) {
        setTables([]);
      }
      setLoading(false);
    })();
  }, [restaurantId]);

  useEffect(() => {
    if (!loading) loadBookings();
  }, [statusFilter, dateFilter]);

  const changeStatus = async (bookingId, status) => {
    try {
      const res = await axios.patch(`${API}/v2/bookings/${bookingId}/status`, { status });
      setBookings((prev) => prev.map((b) => (b.id === bookingId ? res.data : b)));
      toast.success(`Booking marked ${status.replace('_', ' ')}`);
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to update booking');
    }
  };

  const createBooking = async () => {
    if (!createForm.guest_name || !createForm.slot_start) {
      toast.error('Guest name and time are required');
      return;
    }
    try {
      const res = await axios.post(`${API}/v2/restaurants/${restaurantId}/bookings`, {
        restaurant_id: restaurantId,
        slot_start: new Date(createForm.slot_start).toISOString(),
        party_size: Number(createForm.party_size) || 2,
        guest_name: createForm.guest_name,
        guest_email: createForm.guest_email || null,
        guest_phone: createForm.guest_phone || null,
        zone: createForm.zone || null,
        occasion: createForm.occasion || null,
        high_chair: createForm.high_chair,
        special_requests: createForm.special_requests || null,
      });
      setBookings((prev) => [res.data, ...prev]);
      setShowCreate(false);
      toast.success(`Booked ${res.data.table_label || 'table'}`);
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to create booking');
    }
  };

  const seatWaitlist = async (tableId) => {
    if (!seatTarget) return;
    try {
      await axios.post(`${API}/v2/waitlist/${seatTarget.id}/seat`, null, {
        params: tableId ? { table_id: tableId } : {},
      });
      toast.success('Guest seated');
      setSeatTarget(null);
      await Promise.all([loadWaitlist(), loadBookings()]);
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to seat guest');
    }
  };

  const saveSettings = async () => {
    try {
      const res = await axios.put(`${API}/v2/restaurants/${restaurantId}/booking-settings`, settings);
      setSettings(res.data);
      toast.success('Booking policy saved');
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to save settings');
    }
  };

  const setSetting = (key, value) => setSettings((prev) => ({ ...prev, [key]: value }));

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50">
        <div className="h-10 w-10 animate-spin rounded-full border-b-2 border-orange-600" />
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-50">
      <div className="mx-auto max-w-6xl px-4 py-6">
        <div className="mb-4 flex flex-wrap items-center gap-3">
          <Button variant="ghost" size="sm" asChild>
            <Link to={`/restaurant/${restaurantId}/analytics`}>
              <ArrowLeft className="h-4 w-4" /> Back
            </Link>
          </Button>
          <h1 className="text-xl font-semibold text-slate-800">Bookings &amp; Floor</h1>
          <div className="ml-auto flex gap-2">
            <Button variant="outline" size="sm" asChild>
              <Link to={`/restaurant/${restaurantId}/floor`}>
                <LayoutGrid className="h-4 w-4" /> 3D floor builder
              </Link>
            </Button>
            <Button size="sm" onClick={() => setShowCreate(true)}>
              <Plus className="h-4 w-4" /> New booking
            </Button>
          </div>
        </div>

        <Tabs value={tab} onValueChange={setTab}>
          <TabsList className="mb-4">
            <TabsTrigger value="bookings">Bookings</TabsTrigger>
            <TabsTrigger value="waitlist">
              Waitlist {waitlist.length > 0 && <Badge className="ml-2 bg-orange-500 text-white hover:bg-orange-500">{waitlist.length}</Badge>}
            </TabsTrigger>
            <TabsTrigger value="policy">Policy</TabsTrigger>
          </TabsList>

          {/* Bookings */}
          <TabsContent value="bookings">
            <div className="mb-3 flex flex-wrap items-center gap-2">
              <Select value={statusFilter} onValueChange={setStatusFilter}>
                <SelectTrigger className="w-[160px]">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="active">Active</SelectItem>
                  <SelectItem value="all">All</SelectItem>
                  <SelectItem value="confirmed">Confirmed</SelectItem>
                  <SelectItem value="seated">Seated</SelectItem>
                  <SelectItem value="completed">Completed</SelectItem>
                  <SelectItem value="no_show">No-show</SelectItem>
                  <SelectItem value="cancelled">Cancelled</SelectItem>
                </SelectContent>
              </Select>
              <Input type="date" value={dateFilter} onChange={(e) => setDateFilter(e.target.value)} className="w-[170px]" />
              {dateFilter && (
                <Button variant="ghost" size="sm" onClick={() => setDateFilter('')}>
                  Clear
                </Button>
              )}
            </div>

            <div className="space-y-2">
              {bookings.map((b) => {
                const slot = formatLocal(b.slot_start, tz);
                return (
                  <Card key={b.id}>
                    <CardContent className="flex flex-wrap items-center gap-3 p-3">
                      <div className="flex min-w-[130px] items-center gap-2 text-sm font-medium text-slate-700">
                        <Clock className="h-4 w-4 text-orange-500" /> {slot.time}
                        <span className="text-xs text-slate-400">{slot.date}</span>
                      </div>
                      <div className="flex items-center gap-2 text-sm">
                        <Users className="h-4 w-4 text-slate-400" /> {b.party_size}
                      </div>
                      <div className="min-w-[140px]">
                        <div className="text-sm font-semibold text-slate-800">{b.table_label || 'Unassigned'}</div>
                        <div className="text-[11px] text-slate-400">{b.zone || 'any zone'}</div>
                      </div>
                      <div className="min-w-[160px]">
                        <div className="text-sm text-slate-700">{b.guest_name || 'Guest'}</div>
                        <div className="text-[11px] text-slate-400">{b.guest_phone || b.guest_email || '—'}</div>
                      </div>
                      <Badge className={`${STATUS_STYLES[b.status] || 'bg-slate-100 text-slate-600'} capitalize`}>
                        {b.status}
                      </Badge>
                      <div className="ml-auto flex flex-wrap gap-1">
                        {b.status === 'held' && (
                          <Button size="sm" variant="outline" onClick={() => changeStatus(b.id, 'confirmed')}>
                            <Check className="h-3.5 w-3.5" /> Confirm
                          </Button>
                        )}
                        {(b.status === 'confirmed' || b.status === 'held') && (
                          <Button size="sm" variant="outline" onClick={() => changeStatus(b.id, 'seated')}>
                            <UserCheck className="h-3.5 w-3.5" /> Seat
                          </Button>
                        )}
                        {b.status === 'seated' && (
                          <Button size="sm" variant="outline" onClick={() => changeStatus(b.id, 'completed')}>
                            <Check className="h-3.5 w-3.5" /> Complete
                          </Button>
                        )}
                        {['held', 'confirmed', 'seated'].includes(b.status) && (
                          <>
                            <Button size="sm" variant="ghost" title="No-show" onClick={() => changeStatus(b.id, 'no_show')}>
                              <Ban className="h-3.5 w-3.5 text-amber-600" />
                            </Button>
                            <Button size="sm" variant="ghost" title="Cancel" onClick={() => changeStatus(b.id, 'cancelled')}>
                              <X className="h-3.5 w-3.5 text-red-500" />
                            </Button>
                          </>
                        )}
                      </div>
                    </CardContent>
                  </Card>
                );
              })}
              {bookings.length === 0 && (
                <p className="py-10 text-center text-sm text-slate-400">No bookings match this filter.</p>
              )}
            </div>
          </TabsContent>

          {/* Waitlist */}
          <TabsContent value="waitlist">
            <div className="space-y-2">
              {waitlist.map((w, i) => (
                <Card key={w.id}>
                  <CardContent className="flex flex-wrap items-center gap-3 p-3">
                    <span className="flex h-8 w-8 items-center justify-center rounded-full bg-orange-100 text-sm font-semibold text-orange-700">
                      {i + 1}
                    </span>
                    <div className="text-sm font-medium text-slate-700">{w.guest_name}</div>
                    <div className="flex items-center gap-1 text-sm text-slate-500">
                      <Users className="h-4 w-4" /> {w.party_size}
                    </div>
                    <div className="text-[11px] text-slate-400">{w.guest_phone || w.guest_email || '—'}</div>
                    <Badge variant="secondary" className="capitalize">
                      {w.status}
                    </Badge>
                    <Button size="sm" className="ml-auto" onClick={() => setSeatTarget(w)}>
                      Seat guest
                    </Button>
                  </CardContent>
                </Card>
              ))}
              {waitlist.length === 0 && <p className="py-10 text-center text-sm text-slate-400">Waitlist is empty.</p>}
            </div>
          </TabsContent>

          {/* Policy */}
          <TabsContent value="policy">
            {settings && (
              <Card>
                <CardContent className="space-y-4 p-4">
                  <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
                    {[
                      ['slot_duration_minutes', 'Avg booking duration (min)'],
                      ['turnover_buffer_minutes', 'Turnover buffer (min)'],
                      ['no_show_grace_minutes', 'No-show grace (min)'],
                      ['walkin_reserve_percent', 'Walk-in reserve (%)'],
                      ['hold_seconds', 'Hold time (sec)'],
                      ['min_party_size', 'Min party size'],
                      ['max_party_size', 'Max party size'],
                      ['last_seating_offset_minutes', 'Last seating offset (min)'],
                      ['tz_offset_minutes', 'TZ offset (min)'],
                      ['tax_rate', 'Tax rate (%)'],
                    ].map(([key, label]) => (
                      <div key={key} className="space-y-1">
                        <Label className="text-xs">{label}</Label>
                        <Input
                          type="number"
                          value={settings[key] ?? ''}
                          onChange={(e) => setSetting(key, e.target.value === '' ? null : Number(e.target.value))}
                        />
                      </div>
                    ))}
                    <div className="space-y-1">
                      <Label className="text-xs">Slot step (min)</Label>
                      <select
                        value={String(settings.step_minutes ?? 60)}
                        onChange={(e) => setSetting('step_minutes', Number(e.target.value))}
                        className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
                      >
                        <option value="30">30 min</option>
                        <option value="60">60 min (1 hr)</option>
                        <option value="90">90 min (1.5 hr)</option>
                      </select>
                    </div>
                    <div className="space-y-1">
                      <Label className="text-xs">Opening time</Label>
                      <Input type="time" value={settings.open_time || '10:00'} onChange={(e) => setSetting('open_time', e.target.value)} />
                    </div>
                    <div className="space-y-1">
                      <Label className="text-xs">Closing time</Label>
                      <Input type="time" value={settings.close_time || '22:00'} onChange={(e) => setSetting('close_time', e.target.value)} />
                    </div>
                    <div className="space-y-1">
                      <Label className="text-xs">Currency</Label>
                      <Input value={settings.currency || ''} onChange={(e) => setSetting('currency', e.target.value)} />
                    </div>
                    <div className="space-y-1">
                      <Label className="text-xs">Currency symbol</Label>
                      <Input value={settings.currency_symbol || ''} onChange={(e) => setSetting('currency_symbol', e.target.value)} />
                    </div>
                    <div className="space-y-1">
                      <Label className="text-xs">Tax label</Label>
                      <Input value={settings.tax_label || ''} onChange={(e) => setSetting('tax_label', e.target.value)} />
                    </div>
                    <div className="space-y-1">
                      <Label className="text-xs">Confirmation sender</Label>
                      <Input value={settings.confirmation_sender_name || ''} onChange={(e) => setSetting('confirmation_sender_name', e.target.value)} />
                    </div>
                  </div>

                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                    <div className="flex items-center justify-between rounded-lg border px-3 py-2">
                      <Label className="text-sm">Auto-release no-shows</Label>
                      <Switch checked={!!settings.auto_release_no_show} onCheckedChange={(v) => setSetting('auto_release_no_show', v)} />
                    </div>
                    <div className="flex items-center justify-between rounded-lg border px-3 py-2">
                      <Label className="text-sm">Accept pre-orders</Label>
                      <Switch checked={!!settings.accept_preorders} onCheckedChange={(v) => setSetting('accept_preorders', v)} />
                    </div>
                  </div>

                  <Button onClick={saveSettings} className="w-full sm:w-auto">
                    Save policy
                  </Button>
                </CardContent>
              </Card>
            )}
          </TabsContent>
        </Tabs>
      </div>

      {/* New booking dialog */}
      <Dialog open={showCreate} onOpenChange={setShowCreate}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>New booking (counter / phone)</DialogTitle>
          </DialogHeader>
          <div className="space-y-3">
            <div className="grid grid-cols-2 gap-3">
              <div className="space-y-1">
                <Label className="text-xs">Time *</Label>
                <Input
                  type="datetime-local"
                  value={createForm.slot_start}
                  onChange={(e) => setCreateForm({ ...createForm, slot_start: e.target.value })}
                />
              </div>
              <div className="space-y-1">
                <Label className="text-xs">Party size</Label>
                <Input
                  type="number"
                  value={createForm.party_size}
                  onChange={(e) => setCreateForm({ ...createForm, party_size: e.target.value })}
                />
              </div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div className="space-y-1">
                <Label className="text-xs">Guest name *</Label>
                <Input value={createForm.guest_name} onChange={(e) => setCreateForm({ ...createForm, guest_name: e.target.value })} />
              </div>
              <div className="space-y-1">
                <Label className="text-xs">Phone</Label>
                <Input value={createForm.guest_phone} onChange={(e) => setCreateForm({ ...createForm, guest_phone: e.target.value })} />
              </div>
            </div>
            <div className="space-y-1">
              <Label className="text-xs">Email</Label>
              <Input value={createForm.guest_email} onChange={(e) => setCreateForm({ ...createForm, guest_email: e.target.value })} />
            </div>
            <div className="flex items-center justify-between rounded-lg border px-3 py-2">
              <Label className="text-sm">High chair</Label>
              <Switch checked={createForm.high_chair} onCheckedChange={(v) => setCreateForm({ ...createForm, high_chair: v })} />
            </div>
            <Button className="w-full" onClick={createBooking}>
              <Plus className="h-4 w-4" /> Create booking
            </Button>
            <p className="text-[11px] text-slate-400">A best-fit free table will be assigned automatically.</p>
          </div>
        </DialogContent>
      </Dialog>

      {/* Seat waitlist dialog */}
      <Dialog open={!!seatTarget} onOpenChange={(o) => !o && setSeatTarget(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Seat {seatTarget?.guest_name}</DialogTitle>
          </DialogHeader>
          <div className="space-y-3">
            <p className="text-sm text-slate-500">Party of {seatTarget?.party_size}. Pick a table or let us auto-assign.</p>
            <div className="grid max-h-64 grid-cols-2 gap-2 overflow-y-auto">
              {tables
                .filter((t) => t.status === 'free' && !t.maintenance)
                .map((t) => (
                  <button
                    key={t.id}
                    type="button"
                    onClick={() => seatWaitlist(t.id)}
                    className="rounded-lg border border-slate-200 px-3 py-2 text-left text-sm hover:border-orange-400"
                  >
                    <div className="font-medium">{t.label}</div>
                    <div className="text-[11px] text-slate-400">
                      {t.zone || 'any'} · {t.max_seats} seats
                    </div>
                  </button>
                ))}
            </div>
            <Button variant="outline" className="w-full" onClick={() => seatWaitlist(null)}>
              Auto-assign a table
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
