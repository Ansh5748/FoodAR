import React, { useState, useEffect, useCallback, useMemo } from 'react';
import { useParams } from 'react-router-dom';
import axios from 'axios';
import { toast } from 'sonner';
import {
  UtensilsCrossed,
  Plus,
  Minus,
  ShoppingCart,
  Bell,
  Receipt,
  Droplets,
  Loader2,
  CheckCircle2,
  Clock,
  X,
} from 'lucide-react';
import { Button } from '../ui/button';
import { Card, CardContent } from '../ui/card';
import { Badge } from '../ui/badge';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '../ui/dialog';
import { cn } from '../../lib/utils';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

const SYMBOLS = { INR: '₹', USD: '$', EUR: '€', GBP: '£' };
const sym = (code) => SYMBOLS[code] || '₹';
const money = (value, code) => `${sym(code)}${(Number(value) || 0).toFixed(2)}`;

const ORDER_STATUS_STYLES = {
  pending: 'bg-amber-100 text-amber-700',
  accepted: 'bg-sky-100 text-sky-700',
  preparing: 'bg-indigo-100 text-indigo-700',
  ready: 'bg-emerald-100 text-emerald-700',
  served: 'bg-slate-100 text-slate-600',
  completed: 'bg-slate-100 text-slate-500',
  cancelled: 'bg-red-100 text-red-600',
};

export default function TableOrder() {
  const { tableId } = useParams();

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [session, setSession] = useState(null);
  const [token, setToken] = useState(null);
  const [table, setTable] = useState(null);
  const [restaurant, setRestaurant] = useState(null);
  const [items, setItems] = useState([]);
  const [cart, setCart] = useState({});
  const [orders, setOrders] = useState([]);
  const [bill, setBill] = useState(null);
  const [showCart, setShowCart] = useState(false);
  const [showBill, setShowBill] = useState(false);
  const [busy, setBusy] = useState(false);
  const [activeCat, setActiveCat] = useState('all');

  const openSession = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await axios.post(`${API}/v2/public/tables/${tableId}/session`, { party_size: null });
      setSession(res.data.session);
      setToken(res.data.token);
      setTable(res.data.table);
      setRestaurant(res.data.restaurant);
    } catch (err) {
      setError(err.response?.data?.detail || 'This table is not available right now.');
    } finally {
      setLoading(false);
    }
  }, [tableId]);

  useEffect(() => {
    openSession();
  }, [openSession]);

  const loadMenu = useCallback(async (sessionToken) => {
    try {
      const res = await axios.get(`${API}/v2/public/tables/session/${sessionToken}/menu`);
      setItems(res.data.items || []);
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to load the menu');
    }
  }, []);

  const loadOrders = useCallback(async (sessionToken) => {
    try {
      const res = await axios.get(`${API}/v2/public/tables/session/${sessionToken}/orders`);
      setOrders(res.data || []);
    } catch (err) {
      // A closed session simply stops refreshing.
    }
  }, []);

  const loadBill = useCallback(async (sessionToken) => {
    try {
      const res = await axios.get(`${API}/v2/public/tables/session/${sessionToken}/bill`);
      setBill(res.data);
    } catch (err) {
      setBill(null);
    }
  }, []);

  useEffect(() => {
    if (!token) return;
    loadMenu(token);
    loadOrders(token);
    loadBill(token);
    const interval = setInterval(() => {
      loadOrders(token);
      loadBill(token);
    }, 12000);
    return () => clearInterval(interval);
  }, [token, loadMenu, loadOrders, loadBill]);

  const categories = useMemo(() => {
    const set = new Set(items.map((i) => i.category).filter(Boolean));
    return ['all', ...Array.from(set)];
  }, [items]);

  const visibleItems = useMemo(
    () => (activeCat === 'all' ? items : items.filter((i) => i.category === activeCat)),
    [items, activeCat],
  );

  const cartLines = useMemo(
    () =>
      Object.values(cart).map((line) => ({
        ...line,
        amount: (Number(line.item.price) || 0) * line.quantity,
      })),
    [cart],
  );
  const cartCount = cartLines.reduce((sum, l) => sum + l.quantity, 0);
  const cartTotal = cartLines.reduce((sum, l) => sum + l.amount, 0);

  const addToCart = (item) => {
    if (!item.in_stock) {
      toast.error(`${item.name} is currently unavailable`);
      return;
    }
    setCart((prev) => {
      const next = { ...prev };
      const existing = next[item.id];
      next[item.id] = { item, quantity: existing ? existing.quantity + 1 : 1 };
      return next;
    });
  };

  const changeQty = (itemId, delta) => {
    setCart((prev) => {
      const next = { ...prev };
      const line = next[itemId];
      if (!line) return prev;
      const quantity = line.quantity + delta;
      if (quantity <= 0) delete next[itemId];
      else next[itemId] = { ...line, quantity };
      return next;
    });
  };

  const placeOrder = async () => {
    if (cartLines.length === 0) return;
    setBusy(true);
    try {
      const lines = cartLines.map((l) => ({
        food_item_id: l.item.id,
        name: l.item.name,
        quantity: l.quantity,
        price: l.item.price,
      }));
      await axios.post(`${API}/v2/public/tables/session/${token}/orders`, { lines, channel: 'table_qr' });
      toast.success('Order sent to the kitchen');
      setCart({});
      setShowCart(false);
      await Promise.all([loadOrders(token), loadBill(token)]);
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Could not place the order');
    } finally {
      setBusy(false);
    }
  };

  const raiseCall = async (type) => {
    try {
      await axios.post(`${API}/v2/public/tables/session/${token}/call`, { type });
      toast.success(
        type === 'bill' ? 'A waiter is bringing your bill' : 'A waiter is on the way',
      );
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Could not send the request');
    }
  };

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#FFF7ED]">
        <div className="text-center">
          <Loader2 className="mx-auto mb-3 h-9 w-9 animate-spin text-orange-600" />
          <p className="font-serif italic text-orange-900">Opening your table…</p>
        </div>
      </div>
    );
  }

  if (error || !session) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#FFF7ED] p-4">
        <Card className="w-full max-w-md rounded-3xl border-none p-8 text-center shadow-xl">
          <X className="mx-auto mb-4 h-10 w-10 text-red-400" />
          <h2 className="mb-2 font-serif text-2xl text-gray-900">Table unavailable</h2>
          <p className="mb-6 text-gray-600">{error || 'Please ask a member of staff for help.'}</p>
          <Button onClick={openSession} className="w-full bg-orange-600 hover:bg-orange-700">
            Try again
          </Button>
        </Card>
      </div>
    );
  }

  const currency = restaurant?.currency || 'INR';

  return (
    <div className="min-h-screen bg-[#FFF7ED] pb-28">
      {/* Header */}
      <div className="sticky top-0 z-30 border-b border-orange-100 bg-white/95 backdrop-blur">
        <div className="mx-auto flex max-w-3xl items-center justify-between px-4 py-3">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-full bg-gradient-to-br from-orange-500 to-amber-500">
              <UtensilsCrossed className="h-5 w-5 text-white" />
            </div>
            <div>
              <div className="font-semibold text-gray-900">{restaurant?.name || 'DishLook'}</div>
              <div className="text-xs text-orange-700">
                Table {table?.label || session.table_label} {table?.zone ? `· ${table.zone}` : ''}
              </div>
            </div>
          </div>
          <Button variant="outline" size="sm" onClick={() => { setShowBill(true); loadBill(token); }}>
            <Receipt className="h-4 w-4" /> Bill
          </Button>
        </div>
      </div>

      {/* Quick actions */}
      <div className="mx-auto max-w-3xl px-4 pt-4">
        <div className="grid grid-cols-3 gap-2">
          <Button variant="outline" className="h-auto flex-col gap-1 py-3" onClick={() => raiseCall('waiter')}>
            <Bell className="h-5 w-5 text-orange-600" />
            <span className="text-xs">Call waiter</span>
          </Button>
          <Button variant="outline" className="h-auto flex-col gap-1 py-3" onClick={() => raiseCall('water')}>
            <Droplets className="h-5 w-5 text-sky-600" />
            <span className="text-xs">Water</span>
          </Button>
          <Button variant="outline" className="h-auto flex-col gap-1 py-3" onClick={() => raiseCall('bill')}>
            <Receipt className="h-5 w-5 text-emerald-600" />
            <span className="text-xs">Request bill</span>
          </Button>
        </div>
      </div>

      {/* Category tabs */}
      <div className="sticky top-[57px] z-20 mx-auto max-w-3xl overflow-x-auto px-4 py-3">
        <div className="flex gap-2">
          {categories.map((cat) => (
            <button
              key={cat}
              type="button"
              onClick={() => setActiveCat(cat)}
              className={cn(
                'whitespace-nowrap rounded-full px-4 py-1.5 text-sm capitalize transition-colors',
                activeCat === cat
                  ? 'bg-orange-600 text-white'
                  : 'border border-orange-100 bg-white text-orange-900',
              )}
            >
              {cat.replace('_', ' ')}
            </button>
          ))}
        </div>
      </div>

      {/* Menu */}
      <div className="mx-auto max-w-3xl space-y-3 px-4">
        {visibleItems.map((item) => {
          const line = cart[item.id];
          return (
            <Card key={item.id} className={cn('overflow-hidden', !item.in_stock && 'opacity-60')}>
              <CardContent className="flex items-center gap-3 p-3">
                {item.image_url && (
                  <img src={item.image_url} alt={item.name} className="h-16 w-16 rounded-lg object-cover" />
                )}
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <h3 className="truncate font-semibold text-gray-900">{item.name}</h3>
                    {!item.in_stock && <Badge variant="secondary" className="text-[10px]">Unavailable</Badge>}
                  </div>
                  {item.description && (
                    <p className="line-clamp-2 text-xs text-gray-500">{item.description}</p>
                  )}
                  <div className="mt-1 font-semibold text-orange-700">{money(item.price, item.currency || currency)}</div>
                </div>
                {line ? (
                  <div className="flex items-center gap-2">
                    <Button size="icon" variant="outline" className="h-8 w-8" onClick={() => changeQty(item.id, -1)}>
                      <Minus className="h-3.5 w-3.5" />
                    </Button>
                    <span className="w-5 text-center font-semibold">{line.quantity}</span>
                    <Button size="icon" variant="outline" className="h-8 w-8" onClick={() => changeQty(item.id, 1)}>
                      <Plus className="h-3.5 w-3.5" />
                    </Button>
                  </div>
                ) : (
                  <Button
                    size="sm"
                    disabled={!item.in_stock}
                    className="bg-orange-600 hover:bg-orange-700"
                    onClick={() => addToCart(item)}
                  >
                    <Plus className="h-4 w-4" /> Add
                  </Button>
                )}
              </CardContent>
            </Card>
          );
        })}
        {visibleItems.length === 0 && (
          <p className="py-10 text-center text-sm text-gray-400">No items in this category.</p>
        )}
      </div>

      {/* Running orders */}
      {orders.length > 0 && (
        <div className="mx-auto mt-6 max-w-3xl px-4">
          <h2 className="mb-2 flex items-center gap-2 font-semibold text-gray-800">
            <Clock className="h-4 w-4 text-orange-500" /> Your orders
          </h2>
          <div className="space-y-2">
            {orders.map((order) => (
              <Card key={order.id}>
                <CardContent className="p-3">
                  <div className="mb-2 flex items-center justify-between">
                    <span className="text-xs font-medium text-gray-400">#{order.ref}</span>
                    <Badge className={cn('capitalize', ORDER_STATUS_STYLES[order.status])}>{order.status}</Badge>
                  </div>
                  <div className="space-y-1">
                    {order.lines
                      .filter((l) => !l.voided)
                      .map((l) => (
                        <div key={l.line_id} className="flex justify-between text-sm">
                          <span className="text-gray-700">
                            {l.quantity}× {l.name}
                          </span>
                          <span className="text-gray-500">{money(l.price * l.quantity, currency)}</span>
                        </div>
                      ))}
                  </div>
                  <div className="mt-2 flex justify-between border-t pt-2 text-sm font-semibold">
                    <span>Total</span>
                    <span>{money(order.total, currency)}</span>
                  </div>
                </CardContent>
              </Card>
            ))}
          </div>
        </div>
      )}

      {/* Cart bar */}
      {cartCount > 0 && (
        <div className="fixed inset-x-0 bottom-0 z-40 border-t border-orange-100 bg-white p-3 shadow-lg">
          <div className="mx-auto flex max-w-3xl items-center gap-3">
            <Button variant="outline" className="relative" onClick={() => setShowCart(true)}>
              <ShoppingCart className="h-5 w-5" />
              <span className="absolute -right-1 -top-1 flex h-5 w-5 items-center justify-center rounded-full bg-orange-600 text-[10px] text-white">
                {cartCount}
              </span>
            </Button>
            <div className="flex-1">
              <div className="text-xs text-gray-500">{cartCount} item(s)</div>
              <div className="font-semibold text-gray-900">{money(cartTotal, currency)}</div>
            </div>
            <Button className="bg-orange-600 hover:bg-orange-700" disabled={busy} onClick={placeOrder}>
              {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <CheckCircle2 className="h-4 w-4" />}
              Place order
            </Button>
          </div>
        </div>
      )}

      {/* Cart dialog */}
      <Dialog open={showCart} onOpenChange={setShowCart}>
        <DialogContent className="max-w-md">
          <DialogHeader>
            <DialogTitle>Your order</DialogTitle>
          </DialogHeader>
          <div className="space-y-2">
            {cartLines.map((l) => (
              <div key={l.item.id} className="flex items-center gap-2">
                <div className="flex-1">
                  <div className="text-sm font-medium text-gray-800">{l.item.name}</div>
                  <div className="text-xs text-gray-500">{money(l.item.price, currency)} each</div>
                </div>
                <div className="flex items-center gap-2">
                  <Button size="icon" variant="outline" className="h-7 w-7" onClick={() => changeQty(l.item.id, -1)}>
                    <Minus className="h-3 w-3" />
                  </Button>
                  <span className="w-5 text-center">{l.quantity}</span>
                  <Button size="icon" variant="outline" className="h-7 w-7" onClick={() => changeQty(l.item.id, 1)}>
                    <Plus className="h-3 w-3" />
                  </Button>
                </div>
                <div className="w-16 text-right text-sm font-medium">{money(l.amount, currency)}</div>
              </div>
            ))}
            <div className="flex justify-between border-t pt-3 font-semibold">
              <span>Subtotal</span>
              <span>{money(cartTotal, currency)}</span>
            </div>
            <Button className="w-full bg-orange-600 hover:bg-orange-700" disabled={busy} onClick={placeOrder}>
              Confirm order
            </Button>
          </div>
        </DialogContent>
      </Dialog>

      {/* Bill dialog */}
      <Dialog open={showBill} onOpenChange={setShowBill}>
        <DialogContent className="max-w-md">
          <DialogHeader>
            <DialogTitle>Running bill</DialogTitle>
          </DialogHeader>
          {bill && bill.lines ? (
            <div className="space-y-2">
              <div className="space-y-1">
                {bill.lines.map((l, i) => (
                  <div key={i} className="flex justify-between text-sm">
                    <span>
                      {l.quantity}× {l.name}
                    </span>
                    <span>{money(l.amount, currency)}</span>
                  </div>
                ))}
              </div>
              <div className="space-y-1 border-t pt-2 text-sm">
                <div className="flex justify-between">
                  <span>Subtotal</span>
                  <span>{money(bill.subtotal, currency)}</span>
                </div>
                <div className="flex justify-between text-gray-500">
                  <span>{bill.tax_label || 'GST'} ({bill.tax_rate}%)</span>
                  <span>{money(bill.tax_amount, currency)}</span>
                </div>
                <div className="flex justify-between text-base font-bold">
                  <span>Total</span>
                  <span>{money(bill.total, currency)}</span>
                </div>
              </div>
              <p className="pt-2 text-center text-xs text-gray-400">
                Prices are saved live. Settle at the counter or request the bill.
              </p>
            </div>
          ) : (
            <p className="py-6 text-center text-sm text-gray-400">No items ordered yet.</p>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}
