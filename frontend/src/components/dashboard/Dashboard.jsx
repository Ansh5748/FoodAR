import React, { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import axios from 'axios';
import { useAuth } from '../../App';
import { QRCodeCanvas } from 'qrcode.react';
import { Button } from '../ui/button';
import { Card, CardContent } from '../ui/card';
import { Badge } from '../ui/badge';
import { Input } from '../ui/input';
import { Textarea } from '../ui/textarea';
import { Label } from '../ui/label';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from '../ui/dialog';
import { toast } from 'sonner';
import { useConfirm } from '../ui/ConfirmDialog';
import logo from "../../DishLook(1).png";
import { 
  Building, 
  Plus, 
  QrCode, 
  BarChart3, 
  UtensilsCrossed, 
  Eye, 
  Scan,
  TrendingUp,
  Users,
  LogOut,
  Settings,
  Shield,
  Crown,
  Trash,
  LayoutGrid,
  CalendarDays,
  ChefHat,
  Receipt,
  UserCog,
  Layers,
  BellRing,
  Pencil,
  Boxes,
  Check,
  X
} from 'lucide-react';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

export default function Dashboard() {
  const [restaurants, setRestaurants] = useState([]);
  const [loading, setLoading] = useState(true);
  const [analytics, setAnalytics] = useState({});
  const [masterQrs, setMasterQrs] = useState({});
  const [summaries, setSummaries] = useState({});
  const [sceneSlots, setSceneSlots] = useState({});
  const [editingId, setEditingId] = useState(null);
  const [editForm, setEditForm] = useState({ name: '', description: '', address: '', phone: '' });
  const [savingEdit, setSavingEdit] = useState(false);
  const [showQrDialog, setShowQrDialog] = useState(false);
  const [selectedRestaurant, setSelectedRestaurant] = useState(null);
  const { user, logout } = useAuth();
  const { confirmDialog, ConfirmDialogUI } = useConfirm();

  useEffect(() => {
    fetchRestaurants();
  }, []);

  const fetchRestaurants = async () => {
    try {
      const response = await axios.get(`${API}/restaurants`);
      setRestaurants(response.data);
      
      // Fetch analytics for each restaurant
      const analyticsPromises = response.data.map(async (restaurant) => {
        try {
          const analyticsResponse = await axios.get(`${API}/analytics/restaurant/${restaurant.id}`);
          return { [restaurant.id]: analyticsResponse.data };
        } catch (error) {
          return { [restaurant.id]: { total_scans: 0, total_food_items: 0 } };
        }
      });
      
      const analyticsResults = await Promise.all(analyticsPromises);
      const analyticsData = analyticsResults.reduce((acc, curr) => ({ ...acc, ...curr }), {});
      setAnalytics(analyticsData);
      
      // Fetch Master QRs for each restaurant
      const qrPromises = response.data.map(async (restaurant) => {
        try {
          const qrResponse = await axios.get(`${API}/restaurants/${restaurant.id}/master-qr`);
          return { [restaurant.id]: qrResponse.data };
        } catch (error) {
          return { [restaurant.id]: null };
        }
      });
      
      const qrResults = await Promise.all(qrPromises);
      const qrData = qrResults.reduce((acc, curr) => ({ ...acc, ...curr }), {});
      setMasterQrs(qrData);

      // Phase 4: live summary badges + active 3D model slot (best-effort).
      const summaryPromises = response.data.map(async (restaurant) => {
        try {
          const res = await axios.get(`${API}/v2/restaurants/${restaurant.id}/analytics/summary`);
          return { [restaurant.id]: res.data };
        } catch (error) {
          return { [restaurant.id]: null };
        }
      });
      const scenePromises = response.data.map(async (restaurant) => {
        try {
          const res = await axios.get(`${API}/v2/restaurants/${restaurant.id}/scenes`);
          return { [restaurant.id]: res.data };
        } catch (error) {
          return { [restaurant.id]: null };
        }
      });
      const [summaryResults, sceneResults] = await Promise.all([
        Promise.all(summaryPromises),
        Promise.all(scenePromises),
      ]);
      setSummaries(summaryResults.reduce((acc, curr) => ({ ...acc, ...curr }), {}));
      setSceneSlots(sceneResults.reduce((acc, curr) => ({ ...acc, ...curr }), {}));
      
    } catch (error) {
      console.error('Error fetching restaurants:', error);
      toast.error('Failed to load restaurants');
    } finally {
      setLoading(false);
    }
  };

  const startEdit = async (restaurant) => {
    setEditingId(restaurant.id);
    const bs = restaurant.booking_settings || {};
    setEditForm({
      name: restaurant.name || '',
      description: restaurant.description || '',
      address: restaurant.address || '',
      phone: restaurant.phone || '',
      opening_time: bs.open_time || bs.opening_time || '10:00',
      closing_time: bs.close_time || bs.closing_time || '22:00',
      avg_booking_duration_mins: bs.slot_duration_minutes || bs.avg_booking_duration_mins || 60,
      slot_step_mins: bs.step_minutes || bs.slot_step_mins || 60,
    });
    try {
      const sRes = await axios.get(`${API}/v2/public/restaurants/${restaurant.id}/booking-settings`);
      const s = sRes.data || {};
      setEditForm((prev) => ({
        ...prev,
        opening_time: s.open_time || s.opening_time || prev.opening_time,
        closing_time: s.close_time || s.closing_time || prev.closing_time,
        avg_booking_duration_mins: s.slot_duration_minutes || prev.avg_booking_duration_mins,
        slot_step_mins: s.step_minutes || prev.slot_step_mins,
      }));
    } catch (e) {
      // Keep defaults if settings endpoint unavailable
    }
  };

  const saveEdit = async (restaurantId) => {
    setSavingEdit(true);
    try {
      const profilePayload = {
        name: editForm.name,
        description: editForm.description,
        address: editForm.address,
        phone: editForm.phone,
      };
      const [res] = await Promise.all([
        axios.put(`${API}/restaurants/${restaurantId}`, profilePayload),
        axios.put(`${API}/v2/restaurants/${restaurantId}/booking-settings`, {
          opening_time: editForm.opening_time,
          closing_time: editForm.closing_time,
          avg_booking_duration_mins: Number(editForm.avg_booking_duration_mins) || 60,
          slot_step_mins: Number(editForm.slot_step_mins) || 60,
        }).catch(() => null),
      ]);
      setRestaurants((prev) => prev.map((r) => (r.id === restaurantId ? { ...r, ...res.data } : r)));
      toast.success('Restaurant profile & booking hours updated');
      setEditingId(null);
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Failed to update restaurant');
    } finally {
      setSavingEdit(false);
    }
  };

  const handleLogout = () => {
    logout();
    toast.success('Logged out successfully');
  };

  const canDeleteRestaurant = (restaurant) => {
    if (user?.role === 'admin' || user?.role === 'super_admin') return true;
    return restaurant.owner_id === user?.id;
  };

  const handleDeleteRestaurant = async (restaurantId) => {
    const confirmed = await confirmDialog({
      title: 'Delete Restaurant',
      message: 'Are you sure you want to permanently delete this restaurant and all its data? This cannot be undone.',
      confirmLabel: 'Delete',
      variant: 'destructive',
    });
    if (!confirmed) return;
    try {
      await axios.delete(`${API}/restaurants/${restaurantId}`);
      toast.success('Restaurant deleted');
      setRestaurants((prev) => prev.filter(r => r.id !== restaurantId));
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Failed to delete restaurant');
    }
  };

  if (loading) {
    return (
      <div className="min-h-screen bg-gradient-to-br from-orange-50 via-amber-50 to-yellow-50 dark:from-background dark:via-background dark:to-muted flex items-center justify-center">
        <div className="text-center">
          <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-orange-600 mx-auto mb-4"></div>
          <p className="text-gray-600 dark:text-muted-foreground">Loading dashboard...</p>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gradient-to-br from-orange-50 via-amber-50 to-yellow-50 dark:from-background dark:via-background dark:to-muted">
      {/* Header */}
      <div className="bg-white/80 dark:bg-card/80 backdrop-blur-sm border-b border-orange-100 dark:border-border sticky top-0 z-10">
        <div className="max-w-7xl mx-auto px-3 sm:px-6 lg:px-8">
          <div className="flex flex-col sm:flex-row sm:justify-between sm:items-center py-4 sm:py-6 gap-3">
            <div className="flex items-center">
              <div>
                <img 
              src={logo}
              alt="DishLook Logo"
              className="w-10 h-10 bg-gradient-to-br from-orange-500 to-amber-500 rounded-lg flex items-center justify-center sm:mr-4 mr-2"
            />
              </div>
              <div>
                <h1 className="text-xl sm:text-2xl font-bold text-gray-900 dark:text-foreground">
                  DishLook Dashboard
                </h1>
                <p className="text-gray-600 dark:text-muted-foreground">Welcome back, {user?.name}</p>
              </div>
            </div>
            <div className="flex items-center space-x-3 sm:space-x-4">
              {/* Role-based navigation */}
              {user?.role === 'super_admin' && (
                <Button 
                  variant="outline" 
                  size="sm" 
                  onClick={() => window.location.href = '/super-admin'}
                  className="border-red-200 dark:border-red-900/50 text-red-700 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-950/20"
                >
                  <Crown className="w-4 h-4 mr-2" />
                  Super Admin
                </Button>
              )}
              {user?.role === 'admin' && (
                <Button 
                  variant="outline" 
                  size="sm" 
                  onClick={() => window.location.href = '/admin'}
                  className="border-blue-200 dark:border-blue-900/50 text-blue-700 dark:text-blue-400 hover:bg-blue-50 dark:hover:bg-blue-950/20"
                >
                  <Shield className="w-4 h-4 mr-2" />
                  Admin Panel
                </Button>
              )}
              <Link to="/settings">
                <Button variant="outline" size="sm" className="border-orange-200 dark:border-orange-900/50 text-orange-700 dark:text-orange-400 hover:bg-orange-50 dark:hover:bg-orange-950/20">
                  <Settings className="w-4 h-4 mr-2" />
                  Settings
                </Button>
              </Link>
              <Button variant="outline" size="sm" onClick={handleLogout} className="border-red-200 dark:border-red-900/50 text-red-700 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-950/20">
                <LogOut className="w-4 h-4 mr-2" />
                Logout
              </Button>
            </div>
          </div>
        </div>
      </div>

      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        {/* Stats Overview */}
        <div className="grid grid-cols-1 md:grid-cols-4 gap-6 mb-8">
          <Card className="bg-white/80 dark:bg-card/80 backdrop-blur-sm border-orange-100 dark:border-border">
            <CardContent className="p-6">
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-sm font-medium text-gray-600 dark:text-muted-foreground mb-1">Total Restaurants</p>
                  <p className="text-3xl font-bold text-gray-900 dark:text-foreground">{restaurants.length}</p>
                </div>
                <div className="w-12 h-12 bg-gradient-to-br from-orange-500 to-amber-500 rounded-lg flex items-center justify-center">
                  <Building className="w-6 h-6 text-white" />
                </div>
              </div>
            </CardContent>
          </Card>

          <Card className="bg-white/80 dark:bg-card/80 backdrop-blur-sm border-orange-100 dark:border-border">
            <CardContent className="p-6">
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-sm font-medium text-gray-600 dark:text-muted-foreground mb-1">Total Menu Items</p>
                  <p className="text-3xl font-bold text-gray-900 dark:text-foreground">
                    {Object.values(analytics).reduce((sum, data) => sum + (data.total_food_items || 0), 0)}
                  </p>
                </div>
                <div className="w-12 h-12 bg-gradient-to-br from-blue-500 to-purple-500 rounded-lg flex items-center justify-center">
                  <UtensilsCrossed className="w-6 h-6 text-white" />
                </div>
              </div>
            </CardContent>
          </Card>

          <Card className="bg-white/80 dark:bg-card/80 backdrop-blur-sm border-orange-100 dark:border-border">
            <CardContent className="p-6">
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-sm font-medium text-gray-600 dark:text-muted-foreground mb-1">Total QR Scans</p>
                  <p className="text-3xl font-bold text-gray-900 dark:text-foreground">
                    {Object.values(analytics).reduce((sum, data) => sum + (data.total_scans || 0), 0)}
                  </p>
                </div>
                <div className="w-12 h-12 bg-gradient-to-br from-green-500 to-emerald-500 rounded-lg flex items-center justify-center">
                  <Scan className="w-6 h-6 text-white" />
                </div>
              </div>
            </CardContent>
          </Card>

          <Card className="bg-white/80 dark:bg-card/80 backdrop-blur-sm border-orange-100 dark:border-border">
            <CardContent className="p-6">
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-sm font-medium text-gray-600 dark:text-muted-foreground mb-1">Avg Scans/Item</p>
                  <p className="text-3xl font-bold text-gray-900 dark:text-foreground">
                    {restaurants.length > 0 ? 
                      Math.round(Object.values(analytics).reduce((sum, data) => sum + (data.total_scans || 0), 0) / 
                      Math.max(1, Object.values(analytics).reduce((sum, data) => sum + (data.total_food_items || 0), 0))) 
                      : 0}
                  </p>
                </div>
                <div className="w-12 h-12 bg-gradient-to-br from-pink-500 to-rose-500 rounded-lg flex items-center justify-center">
                  <TrendingUp className="w-6 h-6 text-white" />
                </div>
              </div>
            </CardContent>
          </Card>
        </div>

        {/* Quick Actions */}
        <div className="mb-8">
          <h2 className="text-xl font-semibold text-gray-900 dark:text-foreground mb-4">Quick Actions</h2>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {(user?.role === 'admin' || user?.role === 'super_admin' || restaurants.length === 0) && (
              <Link to="/restaurant-setup">
                <Card className="bg-white/80 dark:bg-card/80 backdrop-blur-sm border-orange-100 dark:border-border hover:shadow-lg transition-all duration-200 cursor-pointer group">
                  <CardContent className="p-6">
                    <div className="flex items-center">
                      <div className="w-12 h-12 bg-gradient-to-br from-orange-500 to-amber-500 rounded-lg flex items-center justify-center mr-4 group-hover:scale-110 transition-transform">
                        <Plus className="w-6 h-6 text-white" />
                      </div>
                      <div>
                        <h3 className="font-semibold text-gray-900 dark:text-foreground">Add Restaurant</h3>
                        <p className="text-gray-600 dark:text-muted-foreground text-sm">Create a new restaurant profile</p>
                      </div>
                    </div>
                  </CardContent>
                </Card>
              </Link>
            )}
            {/* Owner-only quick action replacing Add Restaurant when exactly 1 restaurant exists */}
            {user?.role === 'restaurant_owner' && restaurants.length === 1 && (
              <Link to={`/restaurant/${restaurants[0].id}/analytics`}>
                <Card className="bg-white/80 dark:bg-card/80 backdrop-blur-sm border-orange-100 dark:border-border hover:shadow-lg transition-all duration-200 cursor-pointer group">
                  <CardContent className="p-6">
                    <div className="flex items-center">
                      <div className="w-12 h-12 bg-gradient-to-br from-emerald-500 to-green-500 rounded-lg flex items-center justify-center mr-4 group-hover:scale-110 transition-transform">
                        <BarChart3 className="w-6 h-6 text-white" />
                      </div>
                      <div>
                        <h3 className="font-semibold text-gray-900 dark:text-foreground">Analytics Overview</h3>
                        <p className="text-gray-600 dark:text-muted-foreground text-sm">View performance of your restaurant</p>
                      </div>
                    </div>
                  </CardContent>
                </Card>
              </Link>
            )}

            <Link to="/food-library">
              <Card className="bg-white/80 dark:bg-card/80 backdrop-blur-sm border-orange-100 dark:border-border hover:shadow-lg transition-all duration-200 cursor-pointer group">
                <CardContent className="p-6">
                  <div className="flex items-center">
                    <div className="w-12 h-12 bg-gradient-to-br from-blue-500 to-purple-500 rounded-lg flex items-center justify-center mr-4 group-hover:scale-110 transition-transform">
                      <Eye className="w-6 h-6 text-white" />
                    </div>
                    <div>
                      <h3 className="font-semibold text-gray-900 dark:text-foreground">Browse Food Library</h3>
                      <p className="text-gray-600 dark:text-muted-foreground text-sm">Explore 3D models and videos</p>
                    </div>
                  </div>
                </CardContent>
              </Card>
            </Link>

            <Link to="/customer-feedback">
              <Card className="bg-white/80 dark:bg-card/80 backdrop-blur-sm border-orange-100 dark:border-border hover:shadow-lg transition-all duration-200 cursor-pointer group">
                <CardContent className="p-6">
                  <div className="flex items-center">
                    <div className="w-12 h-12 bg-gradient-to-br from-green-500 to-emerald-500 rounded-lg flex items-center justify-center mr-4 group-hover:scale-110 transition-transform">
                      <Users className="w-6 h-6 text-white" />
                    </div>
                    <div>
                      <h3 className="font-semibold text-gray-900 dark:text-foreground">Customer Feedback</h3>
                      <p className="text-gray-600 dark:text-muted-foreground text-sm">View customer reviews and ratings</p>
                    </div>
                  </div>
                </CardContent>
              </Card>
            </Link>
          </div>
        </div>

        {/* Restaurants List */}
        <div>
          <div className="flex justify-between items-center mb-6">
            <h2 className="text-xl font-semibold text-gray-900 dark:text-foreground">Your Restaurants</h2>
            {(user?.role === 'admin' || user?.role === 'super_admin' || (user?.role === 'restaurant_owner' && restaurants.length === 0)) && (
              <Link to="/restaurant-setup">
                <Button className="bg-gradient-to-r from-orange-500 to-amber-500 hover:from-orange-600 hover:to-amber-600 text-white">
                  <Plus className="w-4 h-4 mr-2" />
                  Add Restaurant
                </Button>
              </Link>
            )}
          </div>

          {restaurants.length === 0 ? (
            <Card className="bg-white/80 dark:bg-card/80 backdrop-blur-sm border-orange-100 dark:border-border">
              <CardContent className="p-12 text-center">
                <div className="w-16 h-16 bg-gray-100 dark:bg-muted rounded-full flex items-center justify-center mx-auto mb-4">
                  <Building className="w-8 h-8 text-gray-400 dark:text-muted-foreground" />
                </div>
                <h3 className="text-lg font-semibold text-gray-900 dark:text-foreground mb-2">No restaurants yet</h3>
                <p className="text-gray-600 dark:text-muted-foreground mb-6">Create your first restaurant to start managing AR menus</p>
                {(user?.role === 'admin' || user?.role === 'super_admin' || user?.role === 'restaurant_owner') && (
                  <Link to="/restaurant-setup">
                    <Button className="bg-gradient-to-r from-orange-500 to-amber-500 hover:from-orange-600 hover:to-amber-600 text-white">
                      <Plus className="w-4 h-4 mr-2" />
                      Create Restaurant
                    </Button>
                  </Link>
                )}
              </CardContent>
            </Card>
          ) : (
            <div className="flex w-full flex-col gap-6">
              {restaurants.map((restaurant) => {
                const summary = summaries[restaurant.id];
                const scene = sceneSlots[restaurant.id];
                const isEditing = editingId === restaurant.id;
                const currency = summary?.currency_symbol || '₹';
                return (
                  <Card key={restaurant.id} className="w-full bg-white/80 dark:bg-card/80 backdrop-blur-sm border-orange-100 dark:border-border hover:shadow-lg transition-all duration-200">
                    <CardContent className="p-4 sm:p-6">
                      {/* Header */}
                      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                        <div className="flex items-start gap-3">
                          {restaurant.image_url ? (
                            <img src={restaurant.image_url.startsWith('/') ? `${BACKEND_URL}${restaurant.image_url}` : restaurant.image_url} alt={restaurant.name} className="w-11 h-11 rounded-lg object-cover border dark:border-border" />
                          ) : (
                            <div className="w-11 h-11 bg-gradient-to-br from-orange-500 to-amber-500 rounded-lg flex items-center justify-center">
                              <Building className="w-5 h-5 text-white" />
                            </div>
                          )}
                          <div className="min-w-0">
                            {isEditing ? (
                              <div className="space-y-2">
                                <div>
                                  <Label className="text-[11px] text-gray-500 dark:text-muted-foreground">Name</Label>
                                  <Input value={editForm.name} onChange={(e) => setEditForm({ ...editForm, name: e.target.value })} className="h-8 max-w-xs text-sm" />
                                </div>
                                <div>
                                  <Label className="text-[11px] text-gray-500 dark:text-muted-foreground">Description</Label>
                                  <Textarea value={editForm.description} onChange={(e) => setEditForm({ ...editForm, description: e.target.value })} rows={2} className="max-w-md text-sm" />
                                </div>
                                <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                                  <div>
                                    <Label className="text-[11px] text-gray-500 dark:text-muted-foreground">Address</Label>
                                    <Input value={editForm.address} onChange={(e) => setEditForm({ ...editForm, address: e.target.value })} className="h-8 text-sm" />
                                  </div>
                                  <div>
                                    <Label className="text-[11px] text-gray-500 dark:text-muted-foreground">Phone</Label>
                                    <Input value={editForm.phone} onChange={(e) => setEditForm({ ...editForm, phone: e.target.value })} className="h-8 text-sm" />
                                  </div>
                                </div>
                                <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                                  <div>
                                    <Label className="text-[11px] text-gray-500 dark:text-muted-foreground">Opening Time</Label>
                                    <Input type="time" value={editForm.opening_time || '10:00'} onChange={(e) => setEditForm({ ...editForm, opening_time: e.target.value })} className="h-8 text-xs" />
                                  </div>
                                  <div>
                                    <Label className="text-[11px] text-gray-500 dark:text-muted-foreground">Closing Time</Label>
                                    <Input type="time" value={editForm.closing_time || '22:00'} onChange={(e) => setEditForm({ ...editForm, closing_time: e.target.value })} className="h-8 text-xs" />
                                  </div>
                                  <div>
                                    <Label className="text-[11px] text-gray-500 dark:text-muted-foreground">Duration (min)</Label>
                                    <Input type="number" min={15} max={240} step={15} value={editForm.avg_booking_duration_mins ?? 60} onChange={(e) => setEditForm({ ...editForm, avg_booking_duration_mins: Number(e.target.value) || 60 })} className="h-8 text-xs" />
                                  </div>
                                  <div>
                                    <Label className="text-[11px] text-gray-500 dark:text-muted-foreground">Slot Step</Label>
                                    <select
                                      value={String(editForm.slot_step_mins ?? 60)}
                                      onChange={(e) => setEditForm({ ...editForm, slot_step_mins: Number(e.target.value) })}
                                      className="h-8 w-full rounded-md border border-input bg-background px-2 text-xs"
                                    >
                                      <option value="30">30 min</option>
                                      <option value="60">60 min</option>
                                      <option value="90">90 min</option>
                                    </select>
                                  </div>
                                </div>
                                <div className="flex gap-2">
                                  <Button size="sm" className="h-8 gap-1 bg-orange-500 hover:bg-orange-600" disabled={savingEdit} onClick={() => saveEdit(restaurant.id)}>
                                    <Check className="w-3.5 h-3.5" /> Save
                                  </Button>
                                  <Button size="sm" variant="outline" className="h-8 gap-1" onClick={() => setEditingId(null)}>
                                    <X className="w-3.5 h-3.5" /> Cancel
                                  </Button>
                                </div>
                              </div>
                            ) : (
                              <>
                                <div className="flex items-center gap-2">
                                  <h3 className="truncate text-lg font-semibold text-gray-900 dark:text-foreground">{restaurant.name}</h3>
                                  <Badge variant="secondary" className="bg-orange-100 dark:bg-orange-900/30 text-orange-700 dark:text-orange-400">
                                    Active
                                  </Badge>
                                </div>
                                <p className="mt-0.5 text-sm text-gray-600 dark:text-muted-foreground">{restaurant.description || 'No description available'}</p>
                                <p className="mt-0.5 text-xs text-gray-500 dark:text-muted-foreground">{restaurant.address || 'Address not set'}</p>
                              </>
                            )}
                          </div>
                        </div>
                        <div className="flex shrink-0 flex-col items-start gap-2 text-xs text-gray-600 dark:text-muted-foreground sm:items-end">
                          <span>Menu Items: <b className="dark:text-foreground">{analytics[restaurant.id]?.total_food_items || 0}</b></span>
                          <span>Total Scans: <b className="dark:text-foreground">{analytics[restaurant.id]?.total_scans || 0}</b></span>
                        </div>
                      </div>

                      {/* Live summary badges */}
                      <div className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-5">
                        <div className="rounded-lg border border-orange-100 bg-orange-50/60 px-3 py-2 dark:border-border dark:bg-muted/40">
                          <p className="text-[11px] uppercase tracking-wide text-gray-500 dark:text-muted-foreground">Open Tables</p>
                          <p className="text-lg font-semibold text-gray-900 dark:text-foreground">{summary?.open_tables ?? '—'}<span className="text-xs font-normal text-gray-400">{summary ? ` / ${summary.total_tables}` : ''}</span></p>
                        </div>
                        <div className="rounded-lg border border-orange-100 bg-orange-50/60 px-3 py-2 dark:border-border dark:bg-muted/40">
                          <p className="text-[11px] uppercase tracking-wide text-gray-500 dark:text-muted-foreground">Active Orders</p>
                          <p className="text-lg font-semibold text-gray-900 dark:text-foreground">{summary?.active_orders ?? '—'}</p>
                        </div>
                        <div className="rounded-lg border border-orange-100 bg-orange-50/60 px-3 py-2 dark:border-border dark:bg-muted/40">
                          <p className="text-[11px] uppercase tracking-wide text-gray-500 dark:text-muted-foreground">Pending Calls</p>
                          <p className="text-lg font-semibold text-gray-900 dark:text-foreground">{summary?.pending_calls ?? '—'}</p>
                        </div>
                        <div className="rounded-lg border border-orange-100 bg-orange-50/60 px-3 py-2 dark:border-border dark:bg-muted/40">
                          <p className="text-[11px] uppercase tracking-wide text-gray-500 dark:text-muted-foreground">Today's Revenue</p>
                          <p className="text-lg font-semibold text-gray-900 dark:text-foreground">{summary ? `${currency}${Number(summary.today_revenue || 0).toLocaleString('en-IN')}` : '—'}</p>
                        </div>
                        <div className="rounded-lg border border-orange-100 bg-orange-50/60 px-3 py-2 dark:border-border dark:bg-muted/40">
                          <p className="text-[11px] uppercase tracking-wide text-gray-500 dark:text-muted-foreground">Active 3D Slot</p>
                          <p className="text-lg font-semibold text-gray-900 dark:text-foreground">{summary?.active_scene_slot ? summary.active_scene_slot.replace('_', ' ') : (scene?.active_slot ? scene.active_slot.replace('_', ' ') : 'None')}</p>
                        </div>
                      </div>

                      {/* Action dock */}
                      <div className="mt-4 space-y-3 border-t border-orange-100 pt-4 dark:border-border">
                        <div>
                          <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-gray-400 dark:text-muted-foreground">Primary</p>
                          <div className="flex flex-wrap gap-2">
                            <Button
                              variant="default"
                              size="sm"
                              className="gap-1 bg-orange-500 text-xs hover:bg-orange-600"
                              onClick={() => { setSelectedRestaurant(restaurant); setShowQrDialog(true); }}
                            >
                              <QrCode className="w-3.5 h-3.5" /> Master QR
                            </Button>
                            <a href={`${window.location.origin}/menu/${restaurant.id}`} target="_blank" rel="noreferrer">
                              <Button variant="outline" size="sm" className="gap-1 text-xs border-orange-200 text-orange-700 hover:bg-orange-50 dark:border-orange-900/50 dark:text-orange-400 dark:hover:bg-orange-950/20">
                                <Eye className="w-3.5 h-3.5" /> View Menu
                              </Button>
                            </a>
                            <a href={`${window.location.origin}/venue/${restaurant.id}`} target="_blank" rel="noreferrer">
                              <Button variant="outline" size="sm" className="gap-1 text-xs border-purple-200 text-purple-700 hover:bg-purple-50 dark:border-purple-900/50 dark:text-purple-400 dark:hover:bg-purple-950/20">
                                <Layers className="w-3.5 h-3.5" /> 3D Venue
                              </Button>
                            </a>
                          </div>
                        </div>

                        <div>
                          <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-gray-400 dark:text-muted-foreground">Operations</p>
                          <div className="flex flex-wrap gap-2">
                            <Link to={`/restaurant/${restaurant.id}/floor`}>
                              <Button variant="outline" size="sm" className="gap-1 text-xs dark:border-border dark:text-muted-foreground dark:hover:text-foreground">
                                <LayoutGrid className="w-3.5 h-3.5" /> 3D Floor
                              </Button>
                            </Link>
                            <Link to={`/restaurant/${restaurant.id}/bookings`}>
                              <Button variant="outline" size="sm" className="gap-1 text-xs dark:border-border dark:text-muted-foreground dark:hover:text-foreground">
                                <CalendarDays className="w-3.5 h-3.5" /> Bookings
                              </Button>
                            </Link>
                            <Link to={`/restaurant/${restaurant.id}/kds`}>
                              <Button variant="outline" size="sm" className="gap-1 text-xs dark:border-border dark:text-muted-foreground dark:hover:text-foreground">
                                <ChefHat className="w-3.5 h-3.5" /> KDS
                              </Button>
                            </Link>
                            <Link to={`/restaurant/${restaurant.id}/pos`}>
                              <Button variant="outline" size="sm" className="gap-1 text-xs dark:border-border dark:text-muted-foreground dark:hover:text-foreground">
                                <Receipt className="w-3.5 h-3.5" /> POS
                              </Button>
                            </Link>
                            <Link to={`/restaurant/${restaurant.id}/service-alerts`}>
                              <Button variant="outline" size="sm" className="gap-1 text-xs dark:border-border dark:text-muted-foreground dark:hover:text-foreground">
                                <BellRing className="w-3.5 h-3.5" /> Service Alerts
                                {summary?.pending_calls > 0 && <span className="ml-1 rounded-full bg-red-500 px-1.5 text-[10px] text-white">{summary.pending_calls}</span>}
                              </Button>
                            </Link>
                            <Link to={`/restaurant/${restaurant.id}/employees`}>
                              <Button variant="outline" size="sm" className="gap-1 text-xs dark:border-border dark:text-muted-foreground dark:hover:text-foreground">
                                <UserCog className="w-3.5 h-3.5" /> Staff
                              </Button>
                            </Link>
                            <Link to={`/restaurant/${restaurant.id}/guests`}>
                              <Button variant="outline" size="sm" className="gap-1 text-xs dark:border-border dark:text-muted-foreground dark:hover:text-foreground">
                                <Users className="w-3.5 h-3.5" /> Guests / CRM
                              </Button>
                            </Link>
                          </div>
                        </div>

                        <div>
                          <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-gray-400 dark:text-muted-foreground">Setup &amp; Insights</p>
                          <div className="flex flex-wrap gap-2">
                            <Link to={`/restaurant/${restaurant.id}/food-items`}>
                              <Button variant="outline" size="sm" className="gap-1 text-xs dark:border-border dark:text-muted-foreground dark:hover:text-foreground">
                                <UtensilsCrossed className="w-3.5 h-3.5" /> Menu
                              </Button>
                            </Link>
                            <Link to={`/restaurant/${restaurant.id}/qr-codes`}>
                              <Button variant="outline" size="sm" className="gap-1 text-xs dark:border-border dark:text-muted-foreground dark:hover:text-foreground">
                                <QrCode className="w-3.5 h-3.5" /> QR Codes
                              </Button>
                            </Link>
                            <Link to={`/restaurant/${restaurant.id}/analytics`}>
                              <Button variant="outline" size="sm" className="gap-1 text-xs dark:border-border dark:text-muted-foreground dark:hover:text-foreground">
                                <BarChart3 className="w-3.5 h-3.5" /> Analytics
                              </Button>
                            </Link>
                            <Link to={`/restaurant/${restaurant.id}/scene-studio`}>
                              <Button variant="outline" size="sm" className="gap-1 text-xs dark:border-border dark:text-muted-foreground dark:hover:text-foreground">
                                <Boxes className="w-3.5 h-3.5" /> 3D Models
                              </Button>
                            </Link>
                            <Button variant="outline" size="sm" className="gap-1 text-xs dark:border-border dark:text-muted-foreground dark:hover:text-foreground" onClick={() => (isEditing ? setEditingId(null) : startEdit(restaurant))}>
                              <Pencil className="w-3.5 h-3.5" /> {isEditing ? 'Close Editor' : 'Edit Profile'}
                            </Button>
                          </div>
                        </div>
                      </div>

                      {/* Danger zone */}
                      {canDeleteRestaurant(restaurant) && (
                        <div className="mt-4 border-t border-red-100 pt-4 dark:border-red-900/30">
                          <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-red-400">Danger Zone</p>
                          <Button
                            variant="outline"
                            size="sm"
                            className="gap-1 text-xs border-red-200 text-red-700 hover:bg-red-50 dark:border-red-900/50 dark:text-red-400 dark:hover:bg-red-950/20"
                            onClick={() => handleDeleteRestaurant(restaurant.id)}
                          >
                            <Trash className="w-3.5 h-3.5" /> Delete Restaurant
                          </Button>
                        </div>
                      )}
                    </CardContent>
                  </Card>
                );
              })}
            </div>
          )}
        </div>
      </div>

      <Dialog open={showQrDialog} onOpenChange={setShowQrDialog}>
        <DialogContent className="sm:max-w-md bg-white dark:bg-card">
          <DialogHeader>
            <DialogTitle className="text-xl font-bold text-gray-900 dark:text-foreground">Restaurant Menu Master QR</DialogTitle>
            <DialogDescription className="text-gray-600 dark:text-muted-foreground">
              Customers can scan this single QR to see the complete 3D AR menu of {selectedRestaurant?.name}.
            </DialogDescription>
          </DialogHeader>
          <div className="flex flex-col items-center justify-center p-6 bg-orange-50 dark:bg-orange-950/10 rounded-xl border border-orange-100 dark:border-orange-900/20 mt-4">
            {selectedRestaurant && masterQrs[selectedRestaurant.id] ? (
              <>
                <div className="bg-white p-4 rounded-2xl shadow-sm border border-orange-100 dark:border-orange-900/20 mb-6">
                  <QRCodeCanvas
                    id="dashboard-master-qr-canvas"
                    value={`${window.location.origin}/menu/${selectedRestaurant.id}`}
                    size={200}
                    level={"H"}
                    includeMargin={true}
                  />
                </div>
                <div className="text-center space-y-2">
                  <p className="font-semibold text-orange-900 dark:text-orange-400">{selectedRestaurant.name}</p>
                  <p className="text-xs text-orange-700 dark:text-orange-500 max-w-[200px] break-all">
                    {window.location.origin}/menu/{selectedRestaurant.id}
                  </p>
                </div>
                <div className="flex gap-3 mt-6 w-full">
                  <Button 
                    className="flex-1 bg-orange-500 hover:bg-orange-600 text-white"
                    onClick={() => {
                      const canvas = document.getElementById('dashboard-master-qr-canvas');
                      if (canvas) {
                        const link = document.createElement('a');
                        link.href = canvas.toDataURL('image/png');
                        link.download = `${selectedRestaurant.name}_Master_QR.png`;
                        link.click();
                      }
                    }}
                  >
                    Download QR
                  </Button>
                  <Button 
                    variant="outline" 
                    className="flex-1 border-orange-200 dark:border-orange-900/50 text-orange-700 dark:text-orange-400"
                    onClick={() => {
                      window.open(`${window.location.origin}/menu/${selectedRestaurant.id}`, '_blank');
                    }}
                  >
                    Open Menu
                  </Button>
                </div>
              </>
            ) : (
              <div className="py-12 text-center">
                <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-orange-500 mx-auto mb-4"></div>
                <p className="dark:text-muted-foreground">Generating Master QR...</p>
              </div>
            )}
          </div>
        </DialogContent>
      </Dialog>
      <ConfirmDialogUI />
    </div>
  );
}