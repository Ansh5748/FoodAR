import React, { useState, useEffect } from 'react';
import { BrowserRouter as Router, Routes, Route, Navigate } from 'react-router-dom';
import axios from 'axios';
import './App.css';

// Components
import Login from './components/auth/Login';
import Register from './components/auth/Register';
import ForgotPassword from './components/auth/ForgotPassword';
import ResetPassword from './components/auth/ResetPassword';
import Dashboard from './components/dashboard/Dashboard';
import RestaurantSetup from './components/restaurant/RestaurantSetup';
import RestaurantMenu from './components/restaurant/RestaurantMenu';
import FoodItemManager from './components/food/FoodItemManager';
import ARViewer from './components/ar/ARViewer';
import QRGenerator from './components/qr/QRGenerator';
import Analytics from './components/analytics/Analytics';
import FloorBuilder from './components/floor3d/FloorBuilder';
import BookingsManager from './components/booking/BookingsManager';
import BookingFlow from './components/booking/BookingFlow';
import BookingManage from './components/booking/BookingManage';
import FoodLibrary from './components/library/FoodLibrary';
import SuperAdminDashboard from './components/admin/SuperAdminDashboard';
import AdminDashboard from './components/admin/AdminDashboard';
import CustomerFeedback from './components/feedback/CustomerFeedback';
import Settings from './components/settings/Settings';
import Profile from './components/settings/Profile';
import TableOrder from './components/table/TableOrder';
import KDSBoard from './components/kds/KDSBoard';
import CounterPOS from './components/pos/CounterPOS';
import EmployeesManager from './components/employees/EmployeesManager';
import StaffLogin from './components/staff/StaffLogin';
import StaffAcceptInvite from './components/staff/StaffAcceptInvite';
import SceneStudio from './components/scene3d/SceneStudio';
import GuestWalkthrough from './components/scene3d/GuestWalkthrough';
import ServiceAlerts from './components/service/ServiceAlerts';
import GuestsCRM from './components/guests/GuestsCRM';
import { Toaster } from './components/ui/sonner';
import BrandingBadge from './components/ui/BrandingBadge';
import { getAuthToken } from './lib/auth';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

// DishLook v2: staff pages accept either an owner/admin account token or a
// scoped restaurant-employee token, so guard on the presence of any token.
const StaffRoute = ({ children }) => {
  const token = getAuthToken();
  return token ? children : <Navigate to="/staff/login" />;
};

// Auth context
const AuthContext = React.createContext();

export const useAuth = () => {
  const context = React.useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within AuthProvider');
  }
  return context;
};

// Main App component
function App() {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [token, setToken] = useState(localStorage.getItem('access_token'));

  // Theme management
  useEffect(() => {
    const storedTheme = localStorage.getItem('theme');
    const prefersDark = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches;
    const theme = storedTheme || (prefersDark ? 'dark' : 'light');
    document.documentElement.classList.toggle('dark', theme === 'dark');
  }, []);

  // Configure axios defaults
  useEffect(() => {
    if (token) {
      axios.defaults.headers.common['Authorization'] = `Bearer ${token}`;
    }
  }, [token]);

  // Check authentication on app load
  useEffect(() => {
    const checkAuth = async () => {
      if (token) {
        try {
          const response = await axios.get(`${API}/auth/me`);
          setUser(response.data);
        } catch (error) {
          console.error('Auth check failed:', error);
          localStorage.removeItem('token');
          setToken(null);
        }
      }
      setLoading(false);
    };

    checkAuth();
  }, [token]);

  const login = (authData) => {
    setUser(authData.user);
    setToken(authData.access_token);
    localStorage.setItem("access_token", authData.access_token);
    localStorage.setItem("refresh_token", authData.refresh_token);
    localStorage.setItem("user", JSON.stringify(authData.user));
    axios.defaults.headers.common['Authorization'] = `Bearer ${authData.access_token}`;
  };
  const refreshToken = async () => {
  const storedRefresh = localStorage.getItem("refresh_token");
  if (!storedRefresh) return logout();

  try {
    const res = await axios.post(
      `${API}/auth/refresh`,
      {},
      { headers: { Authorization: `Bearer ${storedRefresh}` } }
    );

    const newAccess = res.data.access_token;

    setToken(newAccess);
    localStorage.setItem("access_token", newAccess);

    axios.defaults.headers.common["Authorization"] = `Bearer ${newAccess}`;
    
    return newAccess;
  } catch (error) {
    logout();
    return null;
  }
};


  // Helper function to get dashboard route based on user role
  const getDashboardRoute = (user) => {
    if (user?.role === 'super_admin') {
      return '/super-admin';
    } else if (user?.role === 'admin') {
      return '/admin';
    } else {
      return '/dashboard';
    }
  };

  const logout = () => {
    setUser(null);
    setToken(null);
    localStorage.removeItem('access_token');
    localStorage.removeItem("refresh_token");
    localStorage.removeItem("user");
    delete axios.defaults.headers.common['Authorization'];
  };

  const authValue = {
    user,
    token,
    login,
    logout,
    refreshToken,
    isAuthenticated: !!user
  };

  if (loading) {
    // Check if we are on the AR route to avoid showing the global loader
    if (window.location.pathname.startsWith('/ar/')) {
      return null; // Let ARViewer handle its own loading state
    }
    return (
      <div className="min-h-screen bg-gradient-to-br from-orange-50 to-amber-50 flex items-center justify-center">
        <div className="text-center">
          <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-orange-600 mx-auto mb-4"></div>
          <p className="text-gray-600">Loading DishLook...</p>
        </div>
      </div>
    );
  }

  return (
    <AuthContext.Provider value={authValue}>
      <Router>
        <div className="App min-h-screen bg-gradient-to-br from-orange-50 via-amber-50 to-yellow-50">
          <Routes>
            {/* Public routes */}
            <Route path="/login" element={
              user ? <Navigate to={getDashboardRoute(user)} /> : <Login />
            } />
            <Route path="/register" element={
              user ? <Navigate to={getDashboardRoute(user)} /> : <Register />
            } />
            <Route path="/forgot-password" element={<ForgotPassword />} />
            <Route path="/reset-password" element={<ResetPassword />} />
            <Route path="/ar/:foodItemId" element={<ARViewer />} />
            <Route path="/menu/:restaurantId" element={<RestaurantMenu />} />
            <Route path="/book/:restaurantId" element={<BookingFlow />} />
            <Route path="/venue/:restaurantId" element={<GuestWalkthrough />} />
            <Route path="/booking/manage" element={<BookingManage />} />
            <Route path="/table/:tableId" element={<TableOrder />} />
            <Route path="/staff/login" element={<StaffLogin />} />
            <Route path="/staff/accept" element={<StaffAcceptInvite />} />
            
            {/* Protected routes */}
            <Route path="/dashboard" element={
              user ? <Dashboard /> : <Navigate to="/login" />
            } />
            <Route path="/super-admin" element={
              user?.role === 'super_admin' ? <SuperAdminDashboard /> : <Navigate to="/login" />
            } />
            <Route path="/admin" element={
              user?.role === 'admin' ? <AdminDashboard /> : <Navigate to="/login" />
            } />
            <Route path="/restaurant-setup" element={
              user ? <RestaurantSetup /> : <Navigate to="/login" />
            } />
            <Route path="/restaurant/:restaurantId/food-items" element={
              user ? <FoodItemManager /> : <Navigate to="/login" />
            } />
            <Route path="/restaurant/:restaurantId/qr-codes" element={
              user ? <QRGenerator /> : <Navigate to="/login" />
            } />
            <Route path="/restaurant/:restaurantId/analytics" element={
              user ? <Analytics /> : <Navigate to="/login" />
            } />
            <Route path="/restaurant/:restaurantId/floor" element={
              user ? <FloorBuilder /> : <Navigate to="/login" />
            } />
            <Route path="/restaurant/:restaurantId/bookings" element={
              user ? <BookingsManager /> : <Navigate to="/login" />
            } />
            <Route path="/restaurant/:restaurantId/scene-studio" element={
              user ? <SceneStudio /> : <Navigate to="/login" />
            } />
            <Route path="/food-library" element={
              user ? <FoodLibrary /> : <Navigate to="/login" />
            } />
            <Route path="/customer-feedback" element={
              user ? <CustomerFeedback /> : <Navigate to="/login" />
            } />
            <Route path="/customer-feedback/:restaurantId" element={
              user ? <CustomerFeedback /> : <Navigate to="/login" />
            } />
            <Route path="/settings" element={
              user ? <Settings /> : <Navigate to="/login" />
            } />
            <Route path="/profile" element={
              user ? <Profile /> : <Navigate to="/login" />
            } />

            {/* DishLook v2 Phase 3: staff operations (owner account or staff token) */}
            <Route path="/restaurant/:restaurantId/kds" element={
              <StaffRoute><KDSBoard /></StaffRoute>
            } />
            <Route path="/restaurant/:restaurantId/pos" element={
              <StaffRoute><CounterPOS /></StaffRoute>
            } />
            <Route path="/restaurant/:restaurantId/employees" element={
              <StaffRoute><EmployeesManager /></StaffRoute>
            } />
            <Route path="/restaurant/:restaurantId/service-alerts" element={
              <StaffRoute><ServiceAlerts /></StaffRoute>
            } />
            <Route path="/restaurant/:restaurantId/guests" element={
              <StaffRoute><GuestsCRM /></StaffRoute>
            } />

            {/* Default route */}
            <Route path="/" element={
              user ? <Navigate to={getDashboardRoute(user)} /> : <Navigate to="/login" />
            } />
          </Routes>
          <BrandingBadge />
          <Toaster position="top-right" />
        </div>
      </Router>
    </AuthContext.Provider>
  );
}

export default App;