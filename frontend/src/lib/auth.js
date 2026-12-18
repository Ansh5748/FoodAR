import axios from 'axios';

// DishLook v2: staff (restaurant employees) authenticate with a scoped token
// stored separately from the owner/admin account token. Both are accepted by the
// v2 staff APIs, so resolve whichever is present.
export function getAuthToken() {
  return localStorage.getItem('access_token') || localStorage.getItem('staff_token') || null;
}

export function applyAuthHeader() {
  const token = getAuthToken();
  if (token) {
    axios.defaults.headers.common['Authorization'] = `Bearer ${token}`;
  } else {
    delete axios.defaults.headers.common['Authorization'];
  }
  return token;
}

export function hasPermission(permissions, required) {
  if (!permissions || permissions.length === 0) return false;
  if (permissions.includes('*') || permissions.includes('full_super_admin_access')) return true;
  return permissions.includes(required);
}
