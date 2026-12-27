import React, { useState, useEffect, useCallback, useMemo } from 'react';
import { useParams, Link } from 'react-router-dom';
import axios from 'axios';
import { toast } from 'sonner';
import {
  ArrowLeft,
  Flame,
  ChefHat,
  Clock,
  Bell,
  CheckCircle2,
  XCircle,
  RefreshCw,
  Loader2,
  Ban,
  Sun,
  Moon,
  ChevronDown,
  ChevronUp,
  StickyNote,
  AlertTriangle,
  Plus,
  Trash2,
} from 'lucide-react';
import { Button } from '../ui/button';
import { Card, CardContent } from '../ui/card';
import { Badge } from '../ui/badge';
import { applyAuthHeader, getAuthToken, hasPermission } from '../../lib/auth';
import { cn } from '../../lib/utils';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

const NEXT_STATUS = {
  pending: 'accepted',
  accepted: 'preparing',
  preparing: 'ready',
  ready: 'served',
};

const STATUS_META = {
  pending: { label: 'New', color: 'bg-amber-100 text-amber-700 border-amber-200', icon: Bell },
  accepted: { label: 'Accepted', color: 'bg-sky-100 text-sky-700 border-sky-200', icon: CheckCircle2 },
  preparing: { label: 'Preparing', color: 'bg-indigo-100 text-indigo-700 border-indigo-200', icon: Flame },
  ready: { label: 'Ready', color: 'bg-emerald-100 text-emerald-700 border-emerald-200', icon: ChefHat },
  served: { label: 'Served', color: 'bg-slate-100 text-slate-600 border-slate-200', icon: CheckCircle2 },
};

const CALL_LABELS = { waiter: 'Call waiter', bill: 'Bill requested', water: 'Water', assistance: 'Assistance' };

function elapsedSince(iso) {
  if (!iso) return '';
  const mins = Math.floor((Date.now() - new Date(iso).getTime()) / 60000);
  if (mins < 1) return 'just now';
  if (mins < 60) return `${mins}m`;
  return `${Math.floor(mins / 60)}h ${mins % 60}m`;
}

export default function KDSBoard() {
  const { restaurantId } = useParams();
  const [orders, setOrders] = useState([]);
  const [calls, setCalls] = useState([]);
  const [permissions, setPermissions] = useState([]);
  const [loading, setLoading] = useState(true);
  const [, setTick] = useState(0);

  // Scoped KDS dark mode
  const [dark, setDark] = useState(() => {
    try {
      return localStorage.getItem('kds_dark_mode') === '1';
    } catch {
      return false;
    }
  });

  // Ops strip: shift handover notes + low-stock alerts
  const [panelOpen, setPanelOpen] = useState(true);
  const [notes, setNotes] = useState([]);
  const [notesAvailable, setNotesAvailable] = useState(true);
  const [lowStock, setLowStock] = useState([]);
  const [stockAvailable, setStockAvailable] = useState(true);
  const [noteText, setNoteText] = useState('');
  const [noteSaving, setNoteSaving] = useState(false);

  const canVoid = hasPermission(permissions, 'void_items');
  const canCalls = hasPermission(permissions, 'accept_waiter_calls') || hasPermission(permissions, 'view_orders');

  useEffect(() => {
    try {
      localStorage.setItem('kds_dark_mode', dark ? '1' : '0');
    } catch {
      /* ignore storage errors */
    }
  }, [dark]);

  const load = useCallback(async () => {
    try {
      const [kdsRes, callsRes] = await Promise.all([
        axios.get(`${API}/v2/restaurants/${restaurantId}/kds`),
        axios.get(`${API}/v2/restaurants/${restaurantId}/service-calls`, { params: { open_only: true } }),
      ]);
      setOrders(kdsRes.data || []);
      setCalls(callsRes.data?.calls || []);
    } catch (err) {
      if (err.response?.status === 401 || err.response?.status === 403) {
        toast.error('Please sign in with a staff account');
      } else {
        toast.error(err.response?.data?.detail || 'Failed to load the kitchen board');
      }
    } finally {
      setLoading(false);
    }
  }, [restaurantId]);

  const loadNotes = useCallback(async () => {
    if (!getAuthToken()) return;
    try {
      const res = await axios.get(`${API}/v2/restaurants/${restaurantId}/shift-notes`);
      setNotes(res.data?.notes || []);
      setNotesAvailable(true);
    } catch {
      setNotesAvailable(false);
    }
  }, [restaurantId]);

  const loadLowStock = useCallback(async () => {
    if (!getAuthToken()) return;
    try {
      const res = await axios.get(`${API}/v2/restaurants/${restaurantId}/low-stock`);
      setLowStock(res.data?.alerts || []);
      setStockAvailable(true);
    } catch {
      setStockAvailable(false);
    }
  }, [restaurantId]);

  const addNote = async () => {
    const text = noteText.trim();
    if (!text) return;
    setNoteSaving(true);
    try {
      await axios.post(`${API}/v2/restaurants/${restaurantId}/shift-notes`, { text, kind: 'handover' });
      setNoteText('');
      await loadNotes();
      toast.success('Handover note added');
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Could not add the note');
    } finally {
      setNoteSaving(false);
    }
  };

  const deleteNote = async (noteId) => {
    try {
      await axios.delete(`${API}/v2/restaurants/${restaurantId}/shift-notes/${noteId}`);
      setNotes((prev) => prev.filter((n) => n.id !== noteId));
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Could not delete the note');
    }
  };

  useEffect(() => {
    applyAuthHeader();
    (async () => {
      try {
        const me = await axios.get(`${API}/v2/staff/me`);
        setPermissions(me.data.permissions || []);
      } catch (err) {
        setPermissions([]);
      }
      await load();
      await loadNotes();
      await loadLowStock();
    })();
  }, [load, loadNotes, loadLowStock]);

  useEffect(() => {
    const refresh = setInterval(() => {
      load();
      loadNotes();
      loadLowStock();
    }, 10000);
    const tickTimer = setInterval(() => setTick((t) => t + 1), 30000);
    return () => {
      clearInterval(refresh);
      clearInterval(tickTimer);
    };
  }, [load, loadNotes, loadLowStock]);

  const advance = async (order, status) => {
    try {
      const res = await axios.patch(`${API}/v2/orders/${order.id}/status`, { status });
      setOrders((prev) => prev.map((o) => (o.id === order.id ? res.data : o)));
      if (status === 'served') toast.success(`#${order.ref} served`);
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Could not update the order');
    }
  };

  const voidLine = async (order, lineId) => {
    try {
      const res = await axios.post(`${API}/v2/orders/${order.id}/lines/${lineId}/void`, { reason: 'KDS void' });
      setOrders((prev) => prev.map((o) => (o.id === order.id ? res.data : o)));
      toast.success('Item voided');
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Could not void the item');
    }
  };

  const handleCall = async (call, action) => {
    try {
      await axios.post(`${API}/v2/service-calls/${call.id}/${action}`);
      setCalls((prev) => prev.filter((c) => c.id !== call.id));
      toast.success(action === 'ack' ? 'Call acknowledged' : 'Call resolved');
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Could not update the call');
    }
  };

  const grouped = useMemo(() => {
    const order = ['pending', 'accepted', 'preparing', 'ready'];
    return order.map((status) => ({
      status,
      items: orders.filter((o) => o.status === status),
    }));
  }, [orders]);

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-900">
        <Loader2 className="h-10 w-10 animate-spin text-orange-500" />
      </div>
    );
  }

  return (
    <div className={cn('min-h-screen bg-slate-100 text-slate-900 dark:bg-slate-950 dark:text-slate-100', dark && 'dark')}>
      {/* Header */}
      <div className="sticky top-0 z-20 border-b border-slate-200 bg-white/95 backdrop-blur dark:border-slate-800 dark:bg-slate-900/95">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-3 px-4 py-3">
          <Button variant="ghost" size="sm" asChild className="text-slate-600 hover:bg-slate-200 hover:text-slate-900 dark:text-slate-300 dark:hover:bg-slate-700 dark:hover:text-white">
            <Link to={`/restaurant/${restaurantId}/pos`}>
              <ArrowLeft className="h-4 w-4" /> POS
            </Link>
          </Button>
          <h1 className="flex items-center gap-2 text-lg font-semibold">
            <ChefHat className="h-5 w-5 text-orange-500 dark:text-orange-400" /> Kitchen Display
          </h1>
          <div className="ml-auto flex items-center gap-2">
            {calls.length > 0 && (
              <Badge className="bg-red-500 text-white hover:bg-red-500">
                <Bell className="mr-1 h-3 w-3" /> {calls.length} calls
              </Badge>
            )}
            <Button variant="outline" size="sm" onClick={load} className="border-slate-300 bg-transparent text-slate-700 hover:bg-slate-100 dark:border-slate-600 dark:text-slate-200 dark:hover:bg-slate-700">
              <RefreshCw className="h-4 w-4" /> Refresh
            </Button>
            <Button
              variant="outline"
              size="sm"
              onClick={() => setDark((v) => !v)}
              className="border-slate-300 bg-transparent text-slate-700 hover:bg-slate-100 dark:border-slate-600 dark:text-slate-200 dark:hover:bg-slate-700"
              title={dark ? 'Switch to light mode' : 'Switch to dark mode'}
              aria-label="Toggle dark mode"
            >
              {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </Button>
          </div>
        </div>
      </div>

      {/* Ops strip: shift handover notes + low-stock alerts */}
      <div className="mx-auto max-w-7xl px-4 pt-3">
        <div className="rounded-xl border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
          <button
            type="button"
            onClick={() => setPanelOpen((v) => !v)}
            className="flex w-full flex-wrap items-center gap-2 px-3 py-2 text-left text-sm font-semibold"
          >
            {panelOpen ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
            <StickyNote className="h-4 w-4 text-orange-500 dark:text-orange-400" /> Shift board
            {lowStock.length > 0 && (
              <Badge className="bg-red-500 text-white hover:bg-red-500">
                <AlertTriangle className="mr-1 h-3 w-3" /> {lowStock.length} low stock
              </Badge>
            )}
            {notes.length > 0 && (
              <Badge variant="secondary" className="ml-1">
                {notes.length} notes
              </Badge>
            )}
            <span className="ml-auto text-xs font-normal text-slate-500 dark:text-slate-400">{panelOpen ? 'Hide' : 'Show'}</span>
          </button>
          {panelOpen && (
            <div className="grid grid-cols-1 gap-3 border-t border-slate-200 p-3 dark:border-slate-800 md:grid-cols-2">
              {/* Handover notes */}
              <div>
                <div className="mb-2 flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                  <StickyNote className="h-3.5 w-3.5" /> Handover notes
                </div>
                <div className="max-h-40 space-y-1.5 overflow-y-auto pr-1">
                  {notes.map((n) => (
                    <div key={n.id} className="group flex items-start gap-2 rounded-lg border border-slate-200 bg-slate-50 px-2 py-1.5 text-sm dark:border-slate-800 dark:bg-slate-800/60">
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-2">
                          <span className="truncate font-semibold text-orange-600 dark:text-orange-300">{n.author || 'staff'}</span>
                          <span className="shrink-0 text-[10px] text-slate-400 dark:text-slate-500" title={n.created_at ? new Date(n.created_at).toLocaleString() : ''}>
                            {elapsedSince(n.created_at)}
                          </span>
                        </div>
                        <p className="break-words whitespace-pre-wrap text-slate-700 dark:text-slate-200">{n.text}</p>
                      </div>
                      <button
                        type="button"
                        onClick={() => deleteNote(n.id)}
                        className="shrink-0 text-slate-400 opacity-0 transition hover:text-red-500 group-hover:opacity-100 dark:text-slate-500"
                        title="Delete note"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  ))}
                  {notes.length === 0 && (
                    <p className="py-3 text-center text-xs text-slate-400 dark:text-slate-500">
                      {notesAvailable ? 'No handover notes yet' : 'Notes unavailable'}
                    </p>
                  )}
                </div>
                <div className="mt-2 flex gap-2">
                  <input
                    value={noteText}
                    onChange={(e) => setNoteText(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') addNote();
                    }}
                    placeholder="Add a handover note…"
                    className="min-w-0 flex-1 rounded-md border border-slate-300 bg-white px-2 py-1.5 text-sm text-slate-900 outline-none focus:border-orange-500 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
                  />
                  <Button
                    size="sm"
                    className="bg-orange-600 hover:bg-orange-700"
                    onClick={addNote}
                    disabled={noteSaving || !noteText.trim()}
                  >
                    {noteSaving ? <Loader2 className="h-4 w-4 animate-spin" /> : <Plus className="h-4 w-4" />} Add
                  </Button>
                </div>
              </div>

              {/* Low-stock alerts */}
              <div>
                <div className="mb-2 flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                  <AlertTriangle className="h-3.5 w-3.5" /> Low stock / 86 board
                  {lowStock.length > 0 && <Badge className="bg-red-500 text-white hover:bg-red-500">{lowStock.length}</Badge>}
                </div>
                <div className="max-h-40 space-y-1.5 overflow-y-auto pr-1">
                  {lowStock.map((a, i) => (
                    <div
                      key={a.food_item_id || i}
                      className="flex items-center justify-between gap-2 rounded-lg border border-red-200 bg-red-50 px-2 py-1.5 text-sm dark:border-red-500/30 dark:bg-red-500/10"
                    >
                      <span className="truncate font-medium text-red-700 dark:text-red-300">{a.name || 'Unknown item'}</span>
                      {a.note && <span className="shrink-0 truncate text-xs text-red-500/80 dark:text-red-300/80">{a.note}</span>}
                    </div>
                  ))}
                  {lowStock.length === 0 && (
                    <p className="py-3 text-center text-xs text-slate-400 dark:text-slate-500">
                      {stockAvailable ? 'All items in stock' : 'Stock status unavailable'}
                    </p>
                  )}
                </div>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Open service calls */}
      {canCalls && calls.length > 0 && (
        <div className="mx-auto max-w-7xl px-4 pt-4">
          <div className="flex flex-wrap gap-2">
            {calls.map((call) => (
              <div key={call.id} className="flex items-center gap-3 rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-2">
                <div className="text-sm">
                  <span className="font-semibold">{call.table_label || 'Table'}</span>
                  <span className="ml-2 text-red-300">{CALL_LABELS[call.type] || call.type}</span>
                  {call.escalated && <Badge className="ml-2 bg-red-600 text-white hover:bg-red-600">escalated</Badge>}
                </div>
                <div className="flex gap-1">
                  {call.status === 'pending' && (
                    <Button size="sm" variant="secondary" className="h-7" onClick={() => handleCall(call, 'ack')}>
                      Ack
                    </Button>
                  )}
                  <Button size="sm" className="h-7 bg-emerald-600 hover:bg-emerald-700" onClick={() => handleCall(call, 'resolve')}>
                    Done
                  </Button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Board */}
      <div className="mx-auto grid max-w-7xl grid-cols-1 gap-4 px-4 py-5 md:grid-cols-2 xl:grid-cols-4">
        {grouped.map((column) => {
          const meta = STATUS_META[column.status];
          const Icon = meta.icon;
          return (
            <div key={column.status} className="flex flex-col rounded-xl bg-slate-200/70 p-2 dark:bg-slate-800/60">
              <div className={cn('mb-2 flex items-center justify-between rounded-lg border px-3 py-2 text-sm font-semibold', meta.color)}>
                <span className="flex items-center gap-2">
                  <Icon className="h-4 w-4" /> {meta.label}
                </span>
                <span>{column.items.length}</span>
              </div>
              <div className="space-y-2">
                {column.items.map((order) => (
                  <Card key={order.id} className="border-slate-200 bg-white text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100">
                    <CardContent className="p-3">
                      <div className="mb-2 flex items-center justify-between">
                        <span className="font-semibold text-orange-600 dark:text-orange-300">
                          {order.table_label || 'Table'} · #{order.ref}
                        </span>
                        <span className="flex items-center gap-1 text-xs text-slate-500 dark:text-slate-400">
                          <Clock className="h-3 w-3" /> {elapsedSince(order.created_at)}
                        </span>
                      </div>
                      <div className="space-y-1">
                        {order.lines
                          .filter((l) => !l.voided)
                          .map((l) => (
                            <div key={l.line_id} className="flex items-center justify-between text-sm">
                              <span>
                                <span className="font-semibold text-orange-600 dark:text-orange-400">{l.quantity}×</span> {l.name}
                                {l.notes && <span className="ml-1 text-xs italic text-slate-500 dark:text-slate-400">({l.notes})</span>}
                              </span>
                              {canVoid && (
                                <button
                                  type="button"
                                  onClick={() => voidLine(order, l.line_id)}
                                  className="text-slate-400 hover:text-red-500 dark:text-slate-500 dark:hover:text-red-400"
                                  title="Void item"
                                >
                                  <Ban className="h-3.5 w-3.5" />
                                </button>
                              )}
                            </div>
                          ))}
                      </div>
                      <div className="mt-3 flex gap-2">
                        {NEXT_STATUS[order.status] && (
                          <Button
                            size="sm"
                            className="flex-1 bg-orange-600 hover:bg-orange-700"
                            onClick={() => advance(order, NEXT_STATUS[order.status])}
                          >
                            {STATUS_META[NEXT_STATUS[order.status]]?.label}
                          </Button>
                        )}
                        <Button
                          size="sm"
                          variant="ghost"
                          className="text-red-500 hover:bg-red-500/10 hover:text-red-600 dark:text-red-400 dark:hover:text-red-300"
                          onClick={() => advance(order, 'cancelled')}
                        >
                          <XCircle className="h-4 w-4" />
                        </Button>
                      </div>
                    </CardContent>
                  </Card>
                ))}
                {column.items.length === 0 && (
                  <p className="py-6 text-center text-xs text-slate-400 dark:text-slate-500">Nothing here</p>
                )}
              </div>
            </div>
          );
        })}
      </div>

      {!getAuthToken() && (
        <p className="pb-6 text-center text-xs text-slate-500 dark:text-slate-400">
          You are not signed in as staff — updates may fail.
        </p>
      )}
    </div>
  );
}
