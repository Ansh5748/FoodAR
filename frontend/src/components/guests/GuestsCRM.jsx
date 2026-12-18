import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { useParams, Link } from 'react-router-dom';
import axios from 'axios';
import { toast } from 'sonner';
import {
  ArrowLeft,
  Users,
  Search,
  RefreshCw,
  Loader2,
  Crown,
  Mail,
  Phone,
  MapPin,
  IndianRupee,
  CalendarClock,
  Send,
  Star,
  X,
} from 'lucide-react';
import { Button } from '../ui/button';
import { Card, CardContent } from '../ui/card';
import { Badge } from '../ui/badge';
import { Input } from '../ui/input';
import { applyAuthHeader, getAuthToken } from '../../lib/auth';
import { cn } from '../../lib/utils';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

function formatINR(value) {
  return `₹${Number(value || 0).toLocaleString('en-IN', { maximumFractionDigits: 0 })}`;
}

function relativeDate(iso) {
  if (!iso) return '—';
  const days = Math.floor((Date.now() - new Date(iso).getTime()) / 86400000);
  if (days <= 0) return 'today';
  if (days === 1) return 'yesterday';
  if (days < 30) return `${days}d ago`;
  return new Date(iso).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' });
}

export default function GuestsCRM() {
  const { restaurantId } = useParams();
  const [guests, setGuests] = useState([]);
  const [loading, setLoading] = useState(true);
  const [query, setQuery] = useState('');
  const [vipOnly, setVipOnly] = useState(false);
  const [selected, setSelected] = useState(null);
  const [sendingTo, setSendingTo] = useState('');

  const load = useCallback(async () => {
    if (!getAuthToken()) return;
    setLoading(true);
    try {
      const res = await axios.get(`${API}/v2/restaurants/${restaurantId}/guests`, { params: { limit: 300 } });
      setGuests(res.data?.guests || []);
    } catch (err) {
      console.error('Guests load failed', err);
      toast.error(err.response?.data?.detail || 'Could not load guests');
    } finally {
      setLoading(false);
    }
  }, [restaurantId]);

  useEffect(() => {
    applyAuthHeader();
    load();
  }, [load]);

  const stats = useMemo(() => {
    const vips = guests.filter((g) => g.is_vip).length;
    const lifetime = guests.reduce((sum, g) => sum + Number(g.lifetime_spend || 0), 0);
    const visits = guests.reduce((sum, g) => sum + Number(g.visit_count || 0), 0);
    return { total: guests.length, vips, lifetime, visits };
  }, [guests]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return guests.filter((g) => {
      if (vipOnly && !g.is_vip) return false;
      if (!q) return true;
      return [g.name, g.email, g.phone, g.favourite_zone].some((v) => (v || '').toLowerCase().includes(q));
    });
  }, [guests, query, vipOnly]);

  const sendThankYou = async (guest) => {
    if (!guest.email) {
      toast.error('Guest has no email on file');
      return;
    }
    setSendingTo(guest.id);
    try {
      const res = await axios.post(`${API}/v2/guests/${guest.id}/thank-you`);
      if (res.data?.sent) toast.success(`Thank-you email sent to ${guest.email}`);
      else toast.error('Email could not be sent — check SMTP settings');
      await load();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Could not send email');
    } finally {
      setSendingTo('');
    }
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-orange-50 via-amber-50 to-yellow-50 dark:from-slate-950 dark:via-slate-950 dark:to-slate-900">
      <div className="mx-auto w-full max-w-6xl px-4 py-6">
        <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <Link to="/dashboard">
              <Button variant="outline" size="sm" className="gap-1 text-xs">
                <ArrowLeft className="w-4 h-4" /> Dashboard
              </Button>
            </Link>
            <div>
              <h1 className="flex items-center gap-2 text-2xl font-bold text-slate-900 dark:text-slate-100">
                <Users className="w-6 h-6 text-orange-500" /> Guests &amp; CRM
              </h1>
              <p className="text-xs text-slate-500 dark:text-slate-400">Repeat-guest loyalty, VIPs and post-visit thank-you emails.</p>
            </div>
          </div>
          <Button variant="outline" size="sm" className="gap-1 text-xs" onClick={load}>
            <RefreshCw className="w-3.5 h-3.5" /> Refresh
          </Button>
        </div>

        <div className="mb-5 grid grid-cols-2 gap-3 sm:grid-cols-4">
          <StatTile label="Guests" value={stats.total} icon={Users} tone="text-sky-600" />
          <StatTile label="VIPs" value={stats.vips} icon={Crown} tone="text-amber-500" />
          <StatTile label="Total Visits" value={stats.visits} icon={CalendarClock} tone="text-emerald-600" />
          <StatTile label="Lifetime Spend" value={formatINR(stats.lifetime)} icon={IndianRupee} tone="text-orange-600" />
        </div>

        <div className="mb-4 flex flex-wrap items-center gap-2">
          <div className="relative flex-1 min-w-[220px]">
            <Search className="absolute left-3 top-1/2 w-4 h-4 -translate-y-1/2 text-slate-400" />
            <Input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search by name, email, phone or favourite zone…"
              className="pl-9"
            />
          </div>
          <Button
            variant="outline"
            size="sm"
            className={cn('gap-1 text-xs', vipOnly && 'border-amber-300 text-amber-700')}
            onClick={() => setVipOnly((v) => !v)}
          >
            <Star className={cn('w-3.5 h-3.5', vipOnly && 'fill-amber-400 text-amber-500')} /> VIP only
          </Button>
        </div>

        {loading ? (
          <div className="flex items-center justify-center py-16 text-slate-500">
            <Loader2 className="mr-2 w-5 h-5 animate-spin" /> Loading guests…
          </div>
        ) : filtered.length === 0 ? (
          <Card>
            <CardContent className="py-16 text-center text-sm text-slate-400">
              {guests.length === 0 ? 'No guest profiles yet — they are created as guests dine and pay.' : 'No guests match your filters.'}
            </CardContent>
          </Card>
        ) : (
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {filtered.map((guest) => (
              <Card key={guest.id} className="transition hover:shadow-md">
                <CardContent className="p-4">
                  <div className="flex items-start justify-between">
                    <div className="flex items-center gap-2">
                      <div className="flex h-9 w-9 items-center justify-center rounded-full bg-orange-100 text-sm font-bold text-orange-600 dark:bg-orange-950/40">
                        {(guest.name || 'G').charAt(0).toUpperCase()}
                      </div>
                      <div>
                        <p className="flex items-center gap-1 text-sm font-semibold text-slate-900 dark:text-slate-100">
                          {guest.name || 'Guest'}
                          {guest.is_vip && <Crown className="w-3.5 h-3.5 text-amber-500" />}
                        </p>
                        <p className="text-xs text-slate-500 dark:text-slate-400">{guest.email || guest.phone || 'No contact on file'}</p>
                      </div>
                    </div>
                    {guest.is_vip && <Badge className="bg-amber-100 text-amber-700 dark:bg-amber-950/40 dark:text-amber-400">VIP</Badge>}
                  </div>

                  <div className="mt-3 grid grid-cols-3 gap-2 text-center">
                    <MiniStat label="Visits" value={guest.visit_count || 0} />
                    <MiniStat label="Spend" value={formatINR(guest.lifetime_spend)} />
                    <MiniStat label="Zone" value={guest.favourite_zone || '—'} />
                  </div>

                  <p className="mt-3 text-xs text-slate-400">Last visit {relativeDate(guest.last_visit_at)}</p>

                  <div className="mt-3 flex gap-2">
                    <Button variant="outline" size="sm" className="flex-1 text-xs" onClick={() => setSelected(guest)}>
                      Profile
                    </Button>
                    <Button
                      size="sm"
                      className="flex-1 gap-1 bg-orange-500 text-xs text-white hover:bg-orange-600"
                      disabled={sendingTo === guest.id || !guest.email}
                      onClick={() => sendThankYou(guest)}
                    >
                      {sendingTo === guest.id ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <><Send className="w-3.5 h-3.5" /> Thank</>}
                    </Button>
                  </div>
                </CardContent>
              </Card>
            ))}
          </div>
        )}
      </div>

      {selected && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4" onClick={() => setSelected(null)}>
          <div className="w-full max-w-md rounded-xl bg-white p-5 shadow-xl dark:bg-slate-900" onClick={(e) => e.stopPropagation()}>
            <div className="mb-4 flex items-start justify-between">
              <div className="flex items-center gap-3">
                <div className="flex h-12 w-12 items-center justify-center rounded-full bg-orange-100 text-lg font-bold text-orange-600 dark:bg-orange-950/40">
                  {(selected.name || 'G').charAt(0).toUpperCase()}
                </div>
                <div>
                  <p className="flex items-center gap-1 text-lg font-semibold text-slate-900 dark:text-slate-100">
                    {selected.name || 'Guest'}
                    {selected.is_vip && <Crown className="w-4 h-4 text-amber-500" />}
                  </p>
                  <p className="text-xs text-slate-500">Loyalty profile</p>
                </div>
              </div>
              <button onClick={() => setSelected(null)} className="text-slate-400 hover:text-slate-600">
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="space-y-2 text-sm">
              <DetailRow icon={Mail} label="Email" value={selected.email || '—'} />
              <DetailRow icon={Phone} label="Phone" value={selected.phone || '—'} />
              <DetailRow icon={MapPin} label="Favourite zone" value={selected.favourite_zone || '—'} />
              <DetailRow icon={CalendarClock} label="Visits" value={`${selected.visit_count || 0} · ${selected.covers_total || 0} covers`} />
              <DetailRow icon={IndianRupee} label="Lifetime spend" value={formatINR(selected.lifetime_spend)} />
              <DetailRow icon={CalendarClock} label="Last visit" value={`${relativeDate(selected.last_visit_at)}${selected.last_table_label ? ` · Table ${selected.last_table_label}` : ''}`} />
            </div>

            <Button
              className="mt-4 w-full gap-1 bg-orange-500 text-white hover:bg-orange-600"
              disabled={sendingTo === selected.id || !selected.email}
              onClick={() => sendThankYou(selected)}
            >
              {sendingTo === selected.id ? <Loader2 className="w-4 h-4 animate-spin" /> : <><Send className="w-4 h-4" /> Send thank-you email</>}
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}

function StatTile({ label, value, icon: Icon, tone }) {
  return (
    <Card>
      <CardContent className="flex items-center gap-3 p-3">
        <Icon className={cn('w-5 h-5', tone)} />
        <div>
          <p className="text-lg font-bold text-slate-900 dark:text-slate-100">{value}</p>
          <p className="text-[11px] uppercase tracking-wide text-slate-400">{label}</p>
        </div>
      </CardContent>
    </Card>
  );
}

function MiniStat({ label, value }) {
  return (
    <div className="rounded-lg bg-slate-50 py-1.5 dark:bg-slate-800/60">
      <p className="truncate px-1 text-xs font-semibold text-slate-800 dark:text-slate-100">{value}</p>
      <p className="text-[10px] uppercase tracking-wide text-slate-400">{label}</p>
    </div>
  );
}

function DetailRow({ icon: Icon, label, value }) {
  return (
    <div className="flex items-center gap-2 border-b border-slate-100 pb-2 dark:border-slate-800">
      <Icon className="w-4 h-4 text-slate-400" />
      <span className="text-xs text-slate-500 dark:text-slate-400">{label}</span>
      <span className="ml-auto text-right font-medium text-slate-800 dark:text-slate-100">{value}</span>
    </div>
  );
}
