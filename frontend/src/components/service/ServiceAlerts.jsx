import React, { useCallback, useEffect, useState } from 'react';
import { useParams, Link } from 'react-router-dom';
import axios from 'axios';
import { toast } from 'sonner';
import {
  ArrowLeft,
  BellRing,
  CheckCircle2,
  RefreshCw,
  Loader2,
  Sparkles,
  Users,
  Volume2,
  Armchair,
  Clock,
} from 'lucide-react';
import { Button } from '../ui/button';
import { Card, CardContent } from '../ui/card';
import { Badge } from '../ui/badge';
import { applyAuthHeader, getAuthToken } from '../../lib/auth';
import { useRealtime } from '../../lib/realtime';
import { cn } from '../../lib/utils';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

const CALL_LABELS = { waiter: 'Call waiter', bill: 'Bill requested', water: 'Water', assistance: 'Assistance' };
const CALL_ICON = { waiter: BellRing, bill: Sparkles, water: BellRing, assistance: BellRing };

function elapsedSince(iso) {
  if (!iso) return '';
  const mins = Math.floor((Date.now() - new Date(iso).getTime()) / 60000);
  if (mins < 1) return 'just now';
  if (mins < 60) return `${mins}m ago`;
  return `${Math.floor(mins / 60)}h ${mins % 60}m ago`;
}

export default function ServiceAlerts() {
  const { restaurantId } = useParams();
  const [calls, setCalls] = useState([]);
  const [openCount, setOpenCount] = useState(0);
  const [cleaning, setCleaning] = useState([]);
  const [waitlist, setWaitlist] = useState([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState('');
  const [autoRefresh, setAutoRefresh] = useState(true);

  const load = useCallback(async () => {
    if (!getAuthToken()) return;
    try {
      const [callsRes, cleanRes, waitRes] = await Promise.allSettled([
        axios.get(`${API}/v2/restaurants/${restaurantId}/service-calls`, { params: { open_only: false } }),
        axios.get(`${API}/v2/restaurants/${restaurantId}/tables/awaiting-clean`),
        axios.get(`${API}/v2/restaurants/${restaurantId}/waitlist`, { params: { status: 'waiting,notified' } }),
      ]);
      if (callsRes.status === 'fulfilled') {
        setCalls(callsRes.value.data?.calls || []);
        setOpenCount(callsRes.value.data?.open_count || 0);
      }
      if (cleanRes.status === 'fulfilled') setCleaning(cleanRes.value.data?.tables || []);
      if (waitRes.status === 'fulfilled') setWaitlist(waitRes.value.data || []);
    } catch (err) {
      console.error('Service alerts load failed', err);
    } finally {
      setLoading(false);
    }
  }, [restaurantId]);

  useEffect(() => {
    applyAuthHeader();
    load();
  }, [load]);

  useEffect(() => {
    if (!autoRefresh) return undefined;
    const timer = setInterval(load, 10000);
    return () => clearInterval(timer);
  }, [autoRefresh, load]);

  // Live updates: push events replace/augment the 10s poll (which stays as a
  // fallback). Auto-reconnects and queues are handled by the RealtimeClient.
  const { status: wsStatus, client } = useRealtime(restaurantId, {
    channels: ['ops', 'floor', 'waitlist'],
    enabled: !!getAuthToken(),
    onEvent: (message) => {
      const type = message?.type || '';
      if (type.startsWith('service_call') || type === 'table.status' || type.startsWith('waitlist') || type === 'presence') {
        load();
      }
    },
  });

  const handleCall = async (call, action) => {
    const nextStatus = action === 'ack' ? 'acknowledged' : 'resolved';
    const key = `call:${call.id}:${action}`;
    // Optimistic: drop the call out of the open list immediately; the poll /
    // realtime event will reconcile, and we roll back by reloading on failure.
    setCalls((list) => list.map((c) => (c.id === call.id ? { ...c, status: nextStatus } : c)));
    setOpenCount((n) => Math.max(0, n - 1));
    client?.optimistic(key, { revert: () => load(), timeout: 8000 });

    setBusy(call.id + action);
    try {
      await axios.post(`${API}/v2/service-calls/${call.id}/${action}`);
      client?.settle(key);
      toast.success(action === 'ack' ? 'Call acknowledged' : 'Call resolved');
      await load();
    } catch (err) {
      client?.settle(key);
      await load();
      toast.error(err.response?.data?.detail || 'Action failed');
    } finally {
      setBusy('');
    }
  };

  const markClean = async (table) => {
    setBusy('clean:' + table.id);
    try {
      await axios.post(`${API}/v2/tables/${table.id}/clean`);
      toast.success(`Table ${table.label || ''} marked clean`);
      await load();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Could not update table');
    } finally {
      setBusy('');
    }
  };

  const notifyWait = async (entry) => {
    setBusy('notify:' + entry.id);
    try {
      await axios.post(`${API}/v2/waitlist/${entry.id}/notify`);
      toast.success(`Pinged ${entry.guest_name || 'guest'}`);
      await load();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Could not notify guest');
    } finally {
      setBusy('');
    }
  };

  const seatWait = async (entry) => {
    setBusy('seat:' + entry.id);
    try {
      await axios.post(`${API}/v2/waitlist/${entry.id}/seat`);
      toast.success(`Seated ${entry.guest_name || 'guest'}`);
      await load();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Could not seat guest');
    } finally {
      setBusy('');
    }
  };

  const openCalls = calls.filter((c) => c.status === 'pending' || c.status === 'acknowledged');
  const history = calls.filter((c) => c.status !== 'pending' && c.status !== 'acknowledged').slice(0, 20);

  return (
    <div className="min-h-screen bg-gradient-to-br from-orange-50 via-amber-50 to-yellow-50 dark:from-slate-950 dark:via-slate-950 dark:to-slate-900">
      <div className="mx-auto w-full max-w-5xl px-4 py-6">
        <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <Link to="/dashboard">
              <Button variant="outline" size="sm" className="gap-1 text-xs">
                <ArrowLeft className="w-4 h-4" /> Dashboard
              </Button>
            </Link>
            <div>
              <h1 className="flex items-center gap-2 text-2xl font-bold text-slate-900 dark:text-slate-100">
                <BellRing className="w-6 h-6 text-orange-500" /> Service Alerts
              </h1>
              <p className="text-xs text-slate-500 dark:text-slate-400">Live waiter calls, table cleaning and the walk-in waitlist pager.</p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <Button
              variant="outline"
              size="sm"
              className={cn('gap-1 text-xs', wsStatus === 'open' && 'border-emerald-300 text-emerald-700')}
              onClick={() => setAutoRefresh((v) => !v)}
              title={`Realtime link: ${wsStatus}`}
            >
              <RefreshCw className={cn('w-3.5 h-3.5', wsStatus === 'open' && 'animate-spin')} />
              {wsStatus === 'open' ? 'Live' : wsStatus === 'reconnecting' ? 'Reconnecting' : autoRefresh ? 'Polling' : 'Paused'}
            </Button>
            <Button variant="outline" size="sm" className="gap-1 text-xs" onClick={load}>
              <RefreshCw className="w-3.5 h-3.5" /> Refresh
            </Button>
          </div>
        </div>

        <div className="mb-5 grid grid-cols-2 gap-3 sm:grid-cols-4">
          <StatTile label="Open Calls" value={openCount} tone="text-red-600" icon={BellRing} />
          <StatTile label="Tables to Clean" value={cleaning.length} tone="text-amber-600" icon={Armchair} />
          <StatTile label="Waitlist" value={waitlist.length} tone="text-sky-600" icon={Users} />
          <StatTile label="Resolved Today" value={history.length} tone="text-emerald-600" icon={CheckCircle2} />
        </div>

        {loading ? (
          <div className="flex items-center justify-center py-16 text-slate-500">
            <Loader2 className="mr-2 w-5 h-5 animate-spin" /> Loading live state…
          </div>
        ) : (
          <div className="space-y-6">
            {/* Open calls */}
            <Card>
              <CardContent className="p-4">
                <h2 className="mb-3 flex items-center gap-2 text-sm font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                  <BellRing className="w-4 h-4" /> Open calls
                  {openCount > 0 && <Badge className="bg-red-500 text-white">{openCount}</Badge>}
                </h2>
                {openCalls.length === 0 ? (
                  <p className="py-6 text-center text-sm text-slate-400">All clear — no pending calls.</p>
                ) : (
                  <div className="space-y-2">
                    {openCalls.map((call) => {
                      const Icon = CALL_ICON[call.type] || BellRing;
                      return (
                        <div
                          key={call.id}
                          className={cn(
                            'flex flex-wrap items-center justify-between gap-3 rounded-lg border p-3',
                            call.escalated ? 'border-red-300 bg-red-50/70 dark:border-red-900/50 dark:bg-red-950/20' : 'border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900'
                          )}
                        >
                          <div className="flex items-center gap-3">
                            <Icon className={cn('w-5 h-5', call.escalated ? 'text-red-500' : 'text-orange-500')} />
                            <div>
                              <p className="text-sm font-medium text-slate-900 dark:text-slate-100">
                                {CALL_LABELS[call.type] || call.type}
                                {call.table_label ? ` · Table ${call.table_label}` : ''}
                                {call.escalated && <span className="ml-2 rounded bg-red-500 px-1.5 py-0.5 text-[10px] font-semibold text-white">ESCALATED</span>}
                              </p>
                              <p className="text-xs text-slate-500 dark:text-slate-400">
                                {call.zone ? `${call.zone} · ` : ''}{call.note ? `“${call.note}” · ` : ''}
                                <Clock className="inline w-3 h-3" /> {elapsedSince(call.created_at)}
                              </p>
                            </div>
                          </div>
                          <div className="flex gap-2">
                            {call.status === 'pending' && (
                              <Button size="sm" variant="outline" className="text-xs" disabled={busy === call.id + 'ack'} onClick={() => handleCall(call, 'ack')}>
                                {busy === call.id + 'ack' ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : 'Acknowledge'}
                              </Button>
                            )}
                            <Button size="sm" className="bg-emerald-600 text-xs text-white hover:bg-emerald-700" disabled={busy === call.id + 'resolve'} onClick={() => handleCall(call, 'resolve')}>
                              {busy === call.id + 'resolve' ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : 'Resolve'}
                            </Button>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </CardContent>
            </Card>

            {/* Cleaning */}
            <Card>
              <CardContent className="p-4">
                <h2 className="mb-3 flex items-center gap-2 text-sm font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                  <Armchair className="w-4 h-4" /> Tables awaiting cleaning
                </h2>
                {cleaning.length === 0 ? (
                  <p className="py-6 text-center text-sm text-slate-400">No tables in cleaning.</p>
                ) : (
                  <div className="flex flex-wrap gap-2">
                    {cleaning.map((table) => (
                      <div key={table.id} className="flex items-center gap-2 rounded-lg border border-amber-200 bg-amber-50/70 px-3 py-2 dark:border-amber-900/50 dark:bg-amber-950/20">
                        <span className="text-sm font-medium text-slate-800 dark:text-slate-100">{table.label || 'Table'}</span>
                        {table.zone && <span className="text-xs text-slate-500">{table.zone}</span>}
                        <Button size="sm" variant="outline" className="h-7 text-xs" disabled={busy === 'clean:' + table.id} onClick={() => markClean(table)}>
                          {busy === 'clean:' + table.id ? <Loader2 className="w-3 h-3 animate-spin" /> : 'Mark Clean'}
                        </Button>
                      </div>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>

            {/* Waitlist pager */}
            <Card>
              <CardContent className="p-4">
                <h2 className="mb-3 flex items-center gap-2 text-sm font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                  <Users className="w-4 h-4" /> Walk-in waitlist
                </h2>
                {waitlist.length === 0 ? (
                  <p className="py-6 text-center text-sm text-slate-400">No guests waiting.</p>
                ) : (
                  <div className="space-y-2">
                    {waitlist.map((entry) => (
                      <div key={entry.id} className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 bg-white p-3 dark:border-slate-800 dark:bg-slate-900">
                        <div>
                          <p className="text-sm font-medium text-slate-900 dark:text-slate-100">
                            #{entry.position} · {entry.guest_name || 'Walk-in'} · {entry.party_size} pax
                          </p>
                          <p className="text-xs text-slate-500 dark:text-slate-400">
                            {entry.status === 'notified' ? 'Notified — table ready' : 'Waiting'} · joined {elapsedSince(entry.created_at)}
                          </p>
                        </div>
                        <div className="flex gap-2">
                          <Button size="sm" variant="outline" className="gap-1 text-xs" disabled={busy === 'notify:' + entry.id} onClick={() => notifyWait(entry)}>
                            {busy === 'notify:' + entry.id ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <><Volume2 className="w-3.5 h-3.5" /> Notify</>}
                          </Button>
                          <Button size="sm" className="bg-orange-500 text-xs text-white hover:bg-orange-600" disabled={busy === 'seat:' + entry.id} onClick={() => seatWait(entry)}>
                            {busy === 'seat:' + entry.id ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : 'Seat now'}
                          </Button>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>

            {/* History */}
            {history.length > 0 && (
              <Card>
                <CardContent className="p-4">
                  <h2 className="mb-3 flex items-center gap-2 text-sm font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                    <CheckCircle2 className="w-4 h-4" /> Recent history
                  </h2>
                  <div className="space-y-1.5">
                    {history.map((call) => (
                      <div key={call.id} className="flex items-center justify-between rounded border border-slate-100 px-3 py-2 text-xs text-slate-500 dark:border-slate-800 dark:text-slate-400">
                        <span>{CALL_LABELS[call.type] || call.type}{call.table_label ? ` · Table ${call.table_label}` : ''}</span>
                        <span>{call.status} · {elapsedSince(call.created_at)}</span>
                      </div>
                    ))}
                  </div>
                </CardContent>
              </Card>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

function StatTile({ label, value, tone, icon: Icon }) {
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
