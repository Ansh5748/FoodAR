import React, { useState, useEffect, useCallback } from 'react';
import { useSearchParams, Link } from 'react-router-dom';
import axios from 'axios';
import { toast } from 'sonner';
import { CalendarDays, Clock, Users, Check, ArrowLeft, Ban } from 'lucide-react';

import { Button } from '../ui/button';
import { Card, CardContent } from '../ui/card';
import { Input } from '../ui/input';
import { Label } from '../ui/label';
import { Badge } from '../ui/badge';
import { Switch } from '../ui/switch';
import { Textarea } from '../ui/textarea';
import { Select, SelectTrigger, SelectValue, SelectContent, SelectItem } from '../ui/select';
import { useConfirm } from '../ui/ConfirmDialog';
import { cn } from '../../lib/utils';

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

function formatLocal(iso, tzOffsetMinutes) {
  if (!iso) return '';
  const d = new Date(iso);
  const local = new Date(d.getTime() + (tzOffsetMinutes || 0) * 60000);
  return { date: local.toISOString().slice(0, 10), time: local.toISOString().slice(11, 16) };
}

export default function BookingManage() {
  const [params] = useSearchParams();
  const token = params.get('token') || '';

  const [booking, setBooking] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const [cancelled, setCancelled] = useState(false);
  const { confirmDialog, ConfirmDialogUI } = useConfirm();

  const [form, setForm] = useState({
    occasion: '',
    high_chair: false,
    allergy_notes: '',
    special_requests: '',
  });

  const [changeTime, setChangeTime] = useState(false);
  const [date, setDate] = useState('');
  const [availability, setAvailability] = useState(null);
  const [selectedSlot, setSelectedSlot] = useState(null);
  const [selectedTable, setSelectedTable] = useState(null);

  const tzOffset = booking?.settings?.tz_offset_minutes ?? 330;

  const loadBooking = useCallback(async () => {
    if (!token) {
      setError('No booking token provided.');
      setLoading(false);
      return;
    }
    try {
      const res = await axios.get(`${API}/v2/public/bookings/${token}`);
      setBooking(res.data);
      setForm({
        occasion: res.data.occasion || '',
        high_chair: !!res.data.high_chair,
        allergy_notes: res.data.allergy_notes || '',
        special_requests: res.data.special_requests || '',
      });
      const localDate = formatLocal(res.data.slot_start, res.data.settings?.tz_offset_minutes ?? 330).date;
      setDate(localDate);
    } catch (err) {
      setError(err.response?.data?.detail || 'This booking link is invalid or has expired.');
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    loadBooking();
  }, [loadBooking]);

  const loadAvailability = useCallback(async () => {
    if (!booking) return;
    try {
      const res = await axios.get(`${API}/v2/public/restaurants/${booking.restaurant_id}/availability`, {
        params: { date, party_size: booking.party_size },
      });
      setAvailability(res.data);
      setSelectedSlot(null);
      setSelectedTable(null);
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to load availability');
    }
  }, [booking, date]);

  useEffect(() => {
    if (changeTime && booking && date) loadAvailability();
  }, [changeTime, date]);

  const saveChanges = async () => {
    setSaving(true);
    try {
      const payload = {
        token,
        occasion: form.occasion || null,
        high_chair: form.high_chair,
        allergy_notes: form.allergy_notes || null,
        special_requests: form.special_requests || null,
      };
      if (changeTime && selectedSlot && selectedTable) {
        payload.slot_start = selectedSlot;
        payload.table_id = selectedTable.table_id;
      }
      const res = await axios.post(`${API}/v2/public/bookings/modify`, payload);
      setBooking((prev) => ({ ...prev, ...res.data }));
      setChangeTime(false);
      toast.success('Booking updated');
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Could not update booking');
    } finally {
      setSaving(false);
    }
  };

  const cancelBooking = async () => {
    try {
      await axios.post(`${API}/v2/public/bookings/cancel`, { token });
      setCancelled(true);
      toast.success('Booking cancelled');
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Could not cancel booking');
    }
  };

  const handleCancel = async () => {
    const ok = await confirmDialog({
      title: 'Cancel this booking?',
      message: 'This will free your table. You can always book again later.',
      confirmLabel: 'Yes, cancel',
    });
    if (ok) cancelBooking();
  };

  // Auto-open the cancel confirm when arriving from the "cancel" email link.
  useEffect(() => {
    if (params.get('cancel') === '1' && booking && booking.status !== 'cancelled') {
      handleCancel();
    }
  }, [booking]);

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#FFF7ED]">
        <div className="h-10 w-10 animate-spin rounded-full border-b-2 border-orange-600" />
      </div>
    );
  }

  if (error) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#FFF7ED] p-4">
        <Card className="max-w-md">
          <CardContent className="p-8 text-center">
            <Ban className="mx-auto mb-3 h-10 w-10 text-amber-500" />
            <h2 className="mb-2 text-lg font-semibold text-slate-800">Booking not found</h2>
            <p className="mb-6 text-sm text-slate-500">{error}</p>
            <Button asChild variant="outline">
              <Link to="/">Back to home</Link>
            </Button>
          </CardContent>
        </Card>
      </div>
    );
  }

  if (cancelled || booking.status === 'cancelled') {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#FFF7ED] p-4">
        <Card className="max-w-md">
          <CardContent className="p-8 text-center">
            <div className="mx-auto mb-4 flex h-16 w-16 items-center justify-center rounded-full bg-red-100">
              <Ban className="h-8 w-8 text-red-500" />
            </div>
            <h2 className="mb-2 text-xl font-semibold text-slate-800">Booking cancelled</h2>
            <p className="mb-6 text-sm text-slate-500">We hope to see you another time.</p>
            <Button asChild>
              <Link to={`/menu/${booking.restaurant_id}`}>Back to menu</Link>
            </Button>
          </CardContent>
        </Card>
      </div>
    );
  }

  const slot = formatLocal(booking.slot_start, tzOffset);

  return (
    <div className="min-h-screen bg-[#FFF7ED]">
      <div className="mx-auto max-w-2xl px-4 py-6">
        <Button variant="ghost" size="sm" asChild className="mb-4">
          <Link to={`/menu/${booking.restaurant_id}`}>
            <ArrowLeft className="h-4 w-4" /> Back to menu
          </Link>
        </Button>

        <h1 className="mb-1 font-serif text-2xl text-orange-900">Manage your booking</h1>
        <p className="mb-6 text-sm text-slate-500">{booking.restaurant_name}</p>

        <Card className="mb-4">
          <CardContent className="space-y-3 p-4">
            <div className="flex items-center justify-between">
              <span className="text-lg font-semibold text-slate-800">{booking.table_label || 'Table'}</span>
              <Badge className="bg-green-100 capitalize text-green-700 hover:bg-green-100">{booking.status}</Badge>
            </div>
            <div className="grid grid-cols-3 gap-3 text-sm text-slate-600">
              <span className="flex items-center gap-1">
                <CalendarDays className="h-4 w-4 text-orange-500" /> {slot.date}
              </span>
              <span className="flex items-center gap-1">
                <Clock className="h-4 w-4 text-orange-500" /> {slot.time}
              </span>
              <span className="flex items-center gap-1">
                <Users className="h-4 w-4 text-orange-500" /> {booking.party_size}
              </span>
            </div>
            {booking.zone && <div className="text-xs text-slate-400">Zone: {booking.zone}</div>}
            {booking.restaurant_address && (
              <div className="text-xs text-slate-400">{booking.restaurant_address}</div>
            )}
          </CardContent>
        </Card>

        <Card className="mb-4">
          <CardContent className="space-y-3 p-4">
            <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Details</p>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div className="space-y-1">
                <Label className="text-xs">Occasion</Label>
                <Select value={form.occasion || '__none'} onValueChange={(v) => setForm({ ...form, occasion: v === '__none' ? '' : v })}>
                  <SelectTrigger>
                    <SelectValue placeholder="None" />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="__none">None</SelectItem>
                    {['birthday', 'anniversary', 'date_night', 'business', 'family', 'celebration', 'other'].map((o) => (
                      <SelectItem key={o} value={o}>
                        {OCCASION_LABELS[o]}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="flex items-end">
                <div className="flex w-full items-center justify-between rounded-lg border px-3 py-2">
                  <Label className="text-sm">High chair</Label>
                  <Switch checked={form.high_chair} onCheckedChange={(v) => setForm({ ...form, high_chair: v })} />
                </div>
              </div>
            </div>
            <div className="space-y-1">
              <Label className="text-xs">Allergies / dietary notes</Label>
              <Textarea rows={2} value={form.allergy_notes} onChange={(e) => setForm({ ...form, allergy_notes: e.target.value })} />
            </div>
            <div className="space-y-1">
              <Label className="text-xs">Special requests</Label>
              <Textarea rows={2} value={form.special_requests} onChange={(e) => setForm({ ...form, special_requests: e.target.value })} />
            </div>

            <div className="rounded-lg border p-3">
              <button type="button" className="flex w-full items-center justify-between" onClick={() => setChangeTime((v) => !v)}>
                <span className="text-sm font-medium text-slate-700">Change date / time</span>
                <span className="text-xs text-orange-600">{changeTime ? 'Cancel' : 'Modify'}</span>
              </button>
              {changeTime && (
                <div className="mt-3 space-y-3">
                  <Input type="date" value={date} onChange={(e) => setDate(e.target.value)} />
                  <div className="grid grid-cols-3 gap-2">
                    {(availability?.slots || []).map((s) => (
                      <button
                        key={s.start}
                        type="button"
                        disabled={s.available_count === 0 || s.is_past}
                        onClick={() => {
                          setSelectedSlot(s.start);
                          setSelectedTable(null);
                        }}
                        className={cn(
                          'rounded-lg border px-2 py-1.5 text-center text-xs',
                          selectedSlot === s.start
                            ? 'border-orange-500 bg-orange-500 text-white'
                            : s.available_count === 0 || s.is_past
                              ? 'cursor-not-allowed border-slate-100 bg-slate-50 text-slate-300'
                              : 'border-slate-200 bg-white text-slate-700'
                        )}
                      >
                        {s.label}
                      </button>
                    ))}
                  </div>
                  {selectedSlot && (
                    <div className="grid grid-cols-2 gap-2">
                      {(availability?.slots || [])
                        .find((s) => s.start === selectedSlot)
                        ?.available_tables.map((t) => (
                          <button
                            key={t.table_id}
                            type="button"
                            onClick={() => setSelectedTable(t)}
                            className={cn(
                              'rounded-lg border px-2 py-1.5 text-left text-xs',
                              selectedTable?.table_id === t.table_id ? 'border-orange-500 bg-orange-50' : 'border-slate-200 bg-white'
                            )}
                          >
                            {t.label} · {t.zone || 'any'}
                          </button>
                        ))}
                    </div>
                  )}
                </div>
              )}
            </div>
          </CardContent>
        </Card>

        <div className="flex flex-col gap-2 sm:flex-row">
          <Button className="flex-1" onClick={saveChanges} disabled={saving}>
            <Check className="h-4 w-4" /> {saving ? 'Saving…' : 'Save changes'}
          </Button>
          <Button variant="destructive" className="flex-1" onClick={handleCancel}>
            Cancel booking
          </Button>
        </div>
      </div>

      <ConfirmDialogUI />
    </div>
  );
}
