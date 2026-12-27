import React, { useState, useEffect, useCallback } from 'react';
import { useParams, Link } from 'react-router-dom';
import axios from 'axios';
import { toast } from 'sonner';
import {
  ArrowLeft,
  ChefHat,
  Receipt,
  Users,
  Clock,
  Loader2,
  RefreshCw,
  IndianRupee,
  TrendingUp,
  PackageX,
  Package,
  Printer,
} from 'lucide-react';
import { Button } from '../ui/button';
import { Card, CardContent } from '../ui/card';
import { Input } from '../ui/input';
import { Label } from '../ui/label';
import { Badge } from '../ui/badge';
import { Tabs, TabsList, TabsTrigger, TabsContent } from '../ui/tabs';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '../ui/dialog';
import { Select, SelectTrigger, SelectValue, SelectContent, SelectItem } from '../ui/select';
import { applyAuthHeader, hasPermission } from '../../lib/auth';
import { cn } from '../../lib/utils';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

const PAYMENT_METHODS = ['cash', 'card', 'upi', 'wallet', 'other'];
const money = (value, symbol = '₹') => `${symbol}${(Number(value) || 0).toFixed(2)}`;

const escapeHtml = (value) =>
  String(value ?? '').replace(/[&<>"']/g, (c) => (
    { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
  ));

// Build a self-contained, print-ready receipt HTML string (100% client-side, no libs).
const buildReceiptHtml = (bill, restaurantName) => {
  const symbol = bill.currency_symbol || '₹';
  const taxLabel = bill.tax_label || 'GST';
  const fmt = (v) => `${symbol}${(Number(v) || 0).toFixed(2)}`;
  const lines = Array.isArray(bill.lines) ? bill.lines : [];
  const payments = Array.isArray(bill.payments) ? bill.payments : [];
  const createdAt = bill.created_at ? new Date(bill.created_at).toLocaleString() : '';

  const lineRows = lines.map((l) => `
      <tr>
        <td class="item">${escapeHtml(l.name)}${Number(l.quantity) > 1 ? ` × ${escapeHtml(l.quantity)}` : ''}</td>
        <td class="amt">${escapeHtml(fmt(l.amount))}</td>
      </tr>`).join('');

  const discountRow = Number(bill.discount_amount) > 0
    ? `<div class="row"><span>Discount${Number(bill.discount_percent) ? ` (${escapeHtml(bill.discount_percent)}%)` : ''}</span><span>-${escapeHtml(fmt(bill.discount_amount))}</span></div>`
    : '';

  const paymentRows = payments.map((p) => `
      <div class="row"><span class="cap">${escapeHtml(p.method)}${p.txn_ref ? ` · ${escapeHtml(p.txn_ref)}` : ''}</span><span>${escapeHtml(fmt(p.amount))}</span></div>`).join('');

  const changeRow = Number(bill.change_due) > 0
    ? `<div class="row"><span>Change due</span><span>${escapeHtml(fmt(bill.change_due))}</span></div>`
    : '';

  const customerRows = (bill.customer_name || bill.customer_phone)
    ? `<div class="customer">${bill.customer_name ? `<div>${escapeHtml(bill.customer_name)}</div>` : ''}${bill.customer_phone ? `<div>${escapeHtml(bill.customer_phone)}</div>` : ''}</div>`
    : '';

  return `<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8" />
  <title>Receipt ${escapeHtml(bill.receipt_no || bill.number || '')}</title>
  <style>
    @page { size: A5; margin: 8mm; }
    * { box-sizing: border-box; }
    body { font-family: 'Courier New', Courier, monospace; color: #111; margin: 0; }
    .receipt { width: 120mm; max-width: 100%; margin: 0 auto; }
    .center { text-align: center; }
    .restaurant { font-size: 16px; font-weight: 700; margin-bottom: 2px; }
    .title { font-size: 13px; font-weight: 700; letter-spacing: 1px; margin: 8px 0; }
    .meta { font-size: 11px; margin: 2px 0; color: #444; }
    hr { border: none; border-top: 1px dashed #999; margin: 8px 0; }
    table { width: 100%; border-collapse: collapse; font-size: 12px; }
    td { padding: 2px 0; vertical-align: top; }
    td.amt { text-align: right; white-space: nowrap; padding-left: 8px; }
    .row { display: flex; justify-content: space-between; font-size: 12px; padding: 2px 0; }
    .row.total { font-size: 15px; font-weight: 700; border-top: 1px solid #333; margin-top: 4px; padding-top: 6px; }
    .cap { text-transform: capitalize; }
    .customer { margin-top: 6px; font-size: 11px; }
    .footer { margin-top: 10px; text-align: center; font-size: 10px; color: #555; }
  </style>
</head>
<body>
  <div class="receipt">
    <div class="center">
      ${restaurantName ? `<div class="restaurant">${escapeHtml(restaurantName)}</div>` : ''}
      <div class="title">${escapeHtml(bill.receipt_no || bill.number || 'RECEIPT')}</div>
      ${createdAt ? `<div class="meta">${escapeHtml(createdAt)}</div>` : ''}
      ${bill.table_label ? `<div class="meta">Table: ${escapeHtml(bill.table_label)}</div>` : ''}
    </div>
    <hr />
    <table><tbody>${lineRows}</tbody></table>
    <hr />
    <div class="row"><span>Subtotal</span><span>${escapeHtml(fmt(bill.subtotal))}</span></div>
    ${discountRow}
    ${bill.taxable_amount != null ? `<div class="row"><span>Taxable amount</span><span>${escapeHtml(fmt(bill.taxable_amount))}</span></div>` : ''}
    <div class="row"><span>${escapeHtml(taxLabel)}${bill.tax_rate != null ? ` (${escapeHtml(bill.tax_rate)}%)` : ''}</span><span>${escapeHtml(fmt(bill.tax_amount))}</span></div>
    <div class="row total"><span>Total</span><span>${escapeHtml(fmt(bill.total))}</span></div>
    ${payments.length ? `<hr />${paymentRows}` : ''}
    ${bill.paid_total != null ? `<div class="row"><span>Paid</span><span>${escapeHtml(fmt(bill.paid_total))}</span></div>` : ''}
    ${changeRow}
    ${customerRows}
    <div class="footer">
      All amounts in INR (${escapeHtml(symbol)}).<br />
      Thank you for dining with us!
    </div>
  </div>
</body>
</html>`;
};

const printReceipt = (bill) => {
  if (!bill) return;
  const w = window.open('', '_blank', 'width=420,height=640');
  if (!w) {
    toast.error('Please allow pop-ups to print the receipt');
    return;
  }
  w.document.write(buildReceiptHtml(bill));
  w.document.close();
  w.focus();
  w.print();
};

export default function CounterPOS() {
  const { restaurantId } = useParams();

  const [tab, setTab] = useState('tables');
  const [sessions, setSessions] = useState([]);
  const [bills, setBills] = useState([]);
  const [report, setReport] = useState(null);
  const [stock, setStock] = useState([]);
  const [permissions, setPermissions] = useState([]);
  const [loading, setLoading] = useState(true);

  const [billPreview, setBillPreview] = useState(null);
  const [lastSettled, setLastSettled] = useState(null);
  const [settleTarget, setSettleTarget] = useState(null);
  const [payMethod, setPayMethod] = useState('cash');
  const [payAmount, setPayAmount] = useState('');
  const [discount, setDiscount] = useState('');
  const [customerName, setCustomerName] = useState('');
  const [customerPhone, setCustomerPhone] = useState('');
  const [busy, setBusy] = useState(false);

  const canSettle = hasPermission(permissions, 'process_bills');
  const canStock = hasPermission(permissions, 'toggle_stock') || hasPermission(permissions, 'manage_menu');

  const loadSessions = useCallback(async () => {
    try {
      const res = await axios.get(`${API}/v2/restaurants/${restaurantId}/table-sessions`);
      setSessions(res.data || []);
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to load tables');
    }
  }, [restaurantId]);

  const loadBills = useCallback(async () => {
    try {
      const res = await axios.get(`${API}/v2/restaurants/${restaurantId}/bills`, { params: { limit: 50 } });
      setBills(res.data || []);
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to load bills');
    }
  }, [restaurantId]);

  const loadReport = useCallback(async () => {
    try {
      const res = await axios.get(`${API}/v2/restaurants/${restaurantId}/reports/daily`, { params: { days: 1 } });
      setReport(res.data);
    } catch (err) {
      setReport(null);
    }
  }, [restaurantId]);

  const loadStock = useCallback(async () => {
    try {
      const res = await axios.get(`${API}/v2/restaurants/${restaurantId}/menu-stock`);
      setStock(res.data || []);
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to load stock');
    }
  }, [restaurantId]);

  useEffect(() => {
    applyAuthHeader();
    (async () => {
      setLoading(true);
      try {
        const me = await axios.get(`${API}/v2/staff/me`);
        setPermissions(me.data.permissions || []);
      } catch (err) {
        setPermissions([]);
      }
      await Promise.all([loadSessions(), loadBills(), loadReport(), loadStock()]);
      setLoading(false);
    })();
  }, [loadSessions, loadBills, loadReport, loadStock]);

  useEffect(() => {
    const interval = setInterval(() => {
      loadSessions();
      if (tab === 'bills') loadBills();
    }, 12000);
    return () => clearInterval(interval);
  }, [tab, loadSessions, loadBills]);

  const openSettle = async (session) => {
    setSettleTarget(session);
    setPayMethod('cash');
    setDiscount('');
    setCustomerName('');
    setCustomerPhone('');
    try {
      const res = await axios.get(`${API}/v2/restaurants/${restaurantId}/tables/${session.table_id}/bill`);
      setBillPreview(res.data);
      setPayAmount(String(res.data.total));
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Could not load the bill');
      setSettleTarget(null);
    }
  };

  const settle = async () => {
    if (!billPreview) return;
    setBusy(true);
    try {
      const amount = Number(payAmount) || billPreview.total;
      const res = await axios.post(`${API}/v2/restaurants/${restaurantId}/bills`, {
        table_id: billPreview.table_id,
        session_id: billPreview.session_id,
        discount_amount: Number(discount) || 0,
        payments: [{ method: payMethod, amount }],
        customer_name: customerName || null,
        customer_phone: customerPhone || null,
      });
      toast.success(`Bill ${res.data.receipt_no} settled — ${money(res.data.total, res.data.currency_symbol)}`);
      setLastSettled(res.data);
      setSettleTarget(null);
      setBillPreview(null);
      await Promise.all([loadSessions(), loadBills(), loadReport()]);
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Could not settle the bill');
    } finally {
      setBusy(false);
    }
  };

  const toggleStock = async (item) => {
    try {
      await axios.post(`${API}/v2/restaurants/${restaurantId}/menu-stock/${item.id}`, {
        in_stock: !item.in_stock,
        note: item.in_stock ? 'Out of stock (86)' : null,
      });
      setStock((prev) => prev.map((i) => (i.id === item.id ? { ...i, in_stock: !i.in_stock } : i)));
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Could not update stock');
    }
  };

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50">
        <Loader2 className="h-10 w-10 animate-spin text-orange-600" />
      </div>
    );
  }

  const symbol = billPreview?.currency_symbol || '₹';

  return (
    <div className="min-h-screen bg-slate-50">
      <div className="mx-auto max-w-6xl px-4 py-6">
        <div className="mb-4 flex flex-wrap items-center gap-3">
          <Button variant="ghost" size="sm" asChild>
            <Link to={`/restaurant/${restaurantId}/analytics`}>
              <ArrowLeft className="h-4 w-4" /> Back
            </Link>
          </Button>
          <h1 className="text-xl font-semibold text-slate-800">Counter POS</h1>
          <div className="ml-auto flex gap-2">
            <Button variant="outline" size="sm" asChild>
              <Link to={`/restaurant/${restaurantId}/kds`}>
                <ChefHat className="h-4 w-4" /> Kitchen
              </Link>
            </Button>
            <Button variant="outline" size="sm" onClick={() => { loadSessions(); loadBills(); loadReport(); }}>
              <RefreshCw className="h-4 w-4" /> Refresh
            </Button>
          </div>
        </div>

        {lastSettled && (
          <div className="mb-4 flex flex-wrap items-center gap-3 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3">
            <Receipt className="h-5 w-5 text-emerald-600" />
            <span className="text-sm text-emerald-800">
              Bill {lastSettled.receipt_no} settled — {money(lastSettled.total, lastSettled.currency_symbol)}
            </span>
            <Button
              size="sm"
              className="ml-auto bg-emerald-600 hover:bg-emerald-700"
              onClick={() => printReceipt(lastSettled)}
            >
              <Printer className="h-4 w-4" /> Print Receipt (PDF)
            </Button>
            <Button size="sm" variant="ghost" onClick={() => setLastSettled(null)}>
              Dismiss
            </Button>
          </div>
        )}

        <Tabs value={tab} onValueChange={setTab}>
          <TabsList className="mb-4">
            <TabsTrigger value="tables">Open tables {sessions.length > 0 && `(${sessions.length})`}</TabsTrigger>
            <TabsTrigger value="bills">Bills</TabsTrigger>
            <TabsTrigger value="stock">86 board</TabsTrigger>
            <TabsTrigger value="report">Daily report</TabsTrigger>
          </TabsList>

          {/* Open tables */}
          <TabsContent value="tables">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {sessions.map((session) => (
                <Card key={session.id}>
                  <CardContent className="p-4">
                    <div className="mb-3 flex items-center justify-between">
                      <span className="font-semibold text-slate-800">
                        {session.table_label || 'Table'} {session.zone ? `· ${session.zone}` : ''}
                      </span>
                      <Badge className="bg-orange-100 text-orange-700 hover:bg-orange-100 capitalize">
                        {session.status}
                      </Badge>
                    </div>
                    <div className="mb-3 space-y-1 text-sm text-slate-500">
                      <div className="flex items-center gap-2">
                        <Users className="h-4 w-4" /> {session.party_size} guests
                      </div>
                      <div className="flex items-center gap-2">
                        <Clock className="h-4 w-4" /> opened {new Date(session.opened_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                      </div>
                      <div className="flex items-center gap-2 font-semibold text-slate-700">
                        <IndianRupee className="h-4 w-4" /> {money(session.total, symbol)}
                        <span className="text-xs font-normal text-slate-400">({session.order_ids?.length || 0} orders)</span>
                      </div>
                    </div>
                    <Button
                      size="sm"
                      className="w-full bg-orange-600 hover:bg-orange-700"
                      disabled={!canSettle}
                      onClick={() => openSettle(session)}
                    >
                      <Receipt className="h-4 w-4" /> View &amp; settle
                    </Button>
                  </CardContent>
                </Card>
              ))}
              {sessions.length === 0 && (
                <p className="col-span-full py-12 text-center text-sm text-slate-400">No open tables right now.</p>
              )}
            </div>
          </TabsContent>

          {/* Bills */}
          <TabsContent value="bills">
            <div className="space-y-2">
              {bills.map((bill) => (
                <Card key={bill.id}>
                  <CardContent className="flex flex-wrap items-center gap-3 p-3">
                    <span className="font-mono text-sm font-semibold text-slate-700">{bill.receipt_no}</span>
                    <span className="text-sm text-slate-600">{bill.table_label || 'Table'}</span>
                    <span className="text-xs text-slate-400">
                      {new Date(bill.closed_at).toLocaleString([], { dateStyle: 'short', timeStyle: 'short' })}
                    </span>
                    <span className="text-xs text-slate-400">{bill.closed_by}</span>
                    <span className="ml-auto font-semibold text-slate-800">{money(bill.total, bill.currency_symbol)}</span>
                    <Badge variant="secondary" className="capitalize">
                      {bill.payments?.map((p) => p.method).join(' + ') || 'paid'}
                    </Badge>
                  </CardContent>
                </Card>
              ))}
              {bills.length === 0 && <p className="py-12 text-center text-sm text-slate-400">No bills yet today.</p>}
            </div>
          </TabsContent>

          {/* 86 board */}
          <TabsContent value="stock">
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
              {stock.map((item) => (
                <Card key={item.id} className={cn(!item.in_stock && 'border-red-200 bg-red-50/50')}>
                  <CardContent className="flex items-center gap-3 p-3">
                    <div className="min-w-0 flex-1">
                      <div className="truncate text-sm font-medium text-slate-800">{item.name}</div>
                      <div className="text-xs text-slate-400">{money(item.price, symbol)}</div>
                    </div>
                    <Button
                      size="sm"
                      variant={item.in_stock ? 'outline' : 'default'}
                      className={cn(!item.in_stock && 'bg-red-600 hover:bg-red-700')}
                      disabled={!canStock}
                      onClick={() => toggleStock(item)}
                    >
                      {item.in_stock ? <><Package className="h-4 w-4" /> In stock</> : <><PackageX className="h-4 w-4" /> 86'd</>}
                    </Button>
                  </CardContent>
                </Card>
              ))}
              {stock.length === 0 && <p className="col-span-full py-12 text-center text-sm text-slate-400">No menu items.</p>}
            </div>
          </TabsContent>

          {/* Daily report */}
          <TabsContent value="report">
            {report ? (
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
                <Card>
                  <CardContent className="p-5">
                    <div className="flex items-center justify-between">
                      <div>
                        <p className="text-xs text-slate-500">Gross sales</p>
                        <p className="text-2xl font-bold text-slate-800">{money(report.gross_sales, symbol)}</p>
                      </div>
                      <TrendingUp className="h-8 w-8 text-emerald-500" />
                    </div>
                  </CardContent>
                </Card>
                <Card>
                  <CardContent className="p-5">
                    <p className="text-xs text-slate-500">Bills settled</p>
                    <p className="text-2xl font-bold text-slate-800">{report.bill_count}</p>
                  </CardContent>
                </Card>
                <Card>
                  <CardContent className="p-5">
                    <p className="text-xs text-slate-500">Tax collected</p>
                    <p className="text-2xl font-bold text-slate-800">{money(report.tax_collected, symbol)}</p>
                  </CardContent>
                </Card>
                <Card>
                  <CardContent className="p-5">
                    <p className="text-xs text-slate-500">Discounts</p>
                    <p className="text-2xl font-bold text-slate-800">{money(report.discounts, symbol)}</p>
                  </CardContent>
                </Card>
                <Card className="sm:col-span-2 lg:col-span-4">
                  <CardContent className="p-5">
                    <p className="mb-3 text-sm font-semibold text-slate-700">By payment method</p>
                    <div className="flex flex-wrap gap-3">
                      {Object.entries(report.by_method || {}).map(([method, amount]) => (
                        <div key={method} className="rounded-lg border px-4 py-2">
                          <div className="text-xs uppercase text-slate-400">{method}</div>
                          <div className="font-semibold text-slate-800">{money(amount, symbol)}</div>
                        </div>
                      ))}
                      {Object.keys(report.by_method || {}).length === 0 && (
                        <p className="text-sm text-slate-400">No payments recorded today.</p>
                      )}
                    </div>
                  </CardContent>
                </Card>
              </div>
            ) : (
              <p className="py-12 text-center text-sm text-slate-400">Daily report unavailable.</p>
            )}
          </TabsContent>
        </Tabs>
      </div>

      {/* Settle dialog */}
      <Dialog open={!!settleTarget} onOpenChange={(open) => !open && setSettleTarget(null)}>
        <DialogContent className="max-w-md">
          <DialogHeader>
            <DialogTitle>Settle {billPreview?.table_label || 'table'}</DialogTitle>
          </DialogHeader>
          {billPreview ? (
            <div className="space-y-3">
              <div className="max-h-48 space-y-1 overflow-y-auto rounded-lg border p-3">
                {billPreview.lines.map((l, i) => (
                  <div key={i} className="flex justify-between text-sm">
                    <span>
                      {l.quantity}× {l.name}
                    </span>
                    <span>{money(l.amount, symbol)}</span>
                  </div>
                ))}
              </div>
              <div className="space-y-1 text-sm">
                <div className="flex justify-between">
                  <span>Subtotal</span>
                  <span>{money(billPreview.subtotal, symbol)}</span>
                </div>
                <div className="flex justify-between text-slate-500">
                  <span>{billPreview.tax_label} ({billPreview.tax_rate}%)</span>
                  <span>{money(billPreview.tax_amount, symbol)}</span>
                </div>
                <div className="flex justify-between text-base font-bold">
                  <span>Total</span>
                  <span>{money(billPreview.total, symbol)}</span>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-1">
                  <Label className="text-xs">Discount (amount)</Label>
                  <Input
                    type="number"
                    value={discount}
                    onChange={(e) => {
                      setDiscount(e.target.value);
                      const d = Number(e.target.value) || 0;
                      setPayAmount(String((Number(billPreview.total) - d).toFixed(2)));
                    }}
                    placeholder="0"
                  />
                </div>
                <div className="space-y-1">
                  <Label className="text-xs">Payment method</Label>
                  <Select value={payMethod} onValueChange={setPayMethod}>
                    <SelectTrigger>
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      {PAYMENT_METHODS.map((m) => (
                        <SelectItem key={m} value={m} className="capitalize">
                          {m}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
                <div className="space-y-1">
                  <Label className="text-xs">Amount received</Label>
                  <Input type="number" value={payAmount} onChange={(e) => setPayAmount(e.target.value)} />
                </div>
                <div className="space-y-1">
                  <Label className="text-xs">Customer name</Label>
                  <Input value={customerName} onChange={(e) => setCustomerName(e.target.value)} />
                </div>
              </div>
              <div className="space-y-1">
                <Label className="text-xs">Customer phone</Label>
                <Input value={customerPhone} onChange={(e) => setCustomerPhone(e.target.value)} />
              </div>

              <Button className="w-full bg-emerald-600 hover:bg-emerald-700" disabled={busy || !canSettle} onClick={settle}>
                {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Receipt className="h-4 w-4" />}
                Settle bill
              </Button>
              <Button variant="outline" className="w-full" onClick={() => printReceipt(billPreview)}>
                <Printer className="h-4 w-4" /> Print Receipt (PDF)
              </Button>
            </div>
          ) : (
            <div className="py-8 text-center">
              <Loader2 className="mx-auto h-6 w-6 animate-spin text-orange-600" />
            </div>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}
