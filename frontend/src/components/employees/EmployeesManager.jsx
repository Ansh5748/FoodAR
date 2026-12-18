import React, { useState, useEffect, useCallback, useMemo } from 'react';
import { useParams, Link } from 'react-router-dom';
import axios from 'axios';
import { toast } from 'sonner';
import {
  ArrowLeft,
  UserPlus,
  Shield,
  Crown,
  Mail,
  RefreshCw,
  Loader2,
  Check,
  Power,
  History,
  Pencil,
} from 'lucide-react';
import { Button } from '../ui/button';
import { Card, CardContent } from '../ui/card';
import { Input } from '../ui/input';
import { Label } from '../ui/label';
import { Badge } from '../ui/badge';
import { Checkbox } from '../ui/checkbox';
import { Switch } from '../ui/switch';
import { Tabs, TabsList, TabsTrigger, TabsContent } from '../ui/tabs';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '../ui/dialog';
import { Select, SelectTrigger, SelectValue, SelectContent, SelectItem } from '../ui/select';
import { applyAuthHeader } from '../../lib/auth';
import { cn } from '../../lib/utils';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

const PERMISSION_LABELS = {
  view_orders: 'View orders',
  edit_orders: 'Edit orders',
  void_items: 'Void items',
  accept_waiter_calls: 'Accept waiter calls',
  request_bill_handle: 'Handle bill requests',
  manage_bookings: 'Manage bookings',
  edit_3d_floor: 'Edit 3D floor',
  process_bills: 'Process bills',
  view_analytics: 'View analytics',
  manage_menu: 'Manage menu',
  toggle_stock: 'Toggle stock',
  manage_staff: 'Manage staff',
};

const STATUS_STYLES = {
  active: 'bg-emerald-100 text-emerald-700 hover:bg-emerald-100',
  invited: 'bg-amber-100 text-amber-700 hover:bg-amber-100',
  disabled: 'bg-slate-200 text-slate-600 hover:bg-slate-200',
};

export default function EmployeesManager() {
  const { restaurantId } = useParams();

  const [tab, setTab] = useState('team');
  const [employees, setEmployees] = useState([]);
  const [catalog, setCatalog] = useState({ permissions: [], roles: [] });
  const [auditLogs, setAuditLogs] = useState([]);
  const [loading, setLoading] = useState(true);

  const [showInvite, setShowInvite] = useState(false);
  const [editTarget, setEditTarget] = useState(null);

  const loadEmployees = useCallback(async () => {
    try {
      const res = await axios.get(`${API}/v2/restaurants/${restaurantId}/employees`);
      setEmployees(res.data || []);
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to load employees');
    }
  }, [restaurantId]);

  const loadCatalog = useCallback(async () => {
    try {
      const res = await axios.get(`${API}/v2/roles`);
      setCatalog(res.data || { permissions: [], roles: [] });
    } catch (err) {
      // catalog is best-effort
    }
  }, []);

  const loadAudit = useCallback(async () => {
    try {
      const res = await axios.get(`${API}/v2/restaurants/${restaurantId}/audit-logs`, { params: { limit: 100 } });
      setAuditLogs(res.data || []);
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to load the audit log');
    }
  }, [restaurantId]);

  useEffect(() => {
    applyAuthHeader();
    (async () => {
      setLoading(true);
      await Promise.all([loadEmployees(), loadCatalog()]);
      setLoading(false);
    })();
  }, [loadEmployees, loadCatalog]);

  useEffect(() => {
    if (tab === 'audit') loadAudit();
  }, [tab, loadAudit]);

  const allPermissions = catalog.permissions || [];

  const resendInvite = async (employee) => {
    try {
      const res = await axios.post(`${API}/v2/employees/${employee.id}/resend-invite`);
      toast.success(res.data.sent ? 'Invite email resent' : 'Invite refreshed (email not sent)');
      loadEmployees();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Could not resend the invite');
    }
  };

  const setActive = async (employee, active) => {
    try {
      await axios.post(`${API}/v2/employees/${employee.id}/activate`, null, { params: { active } });
      toast.success(active ? 'Employee activated' : 'Employee deactivated');
      loadEmployees();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Could not update the employee');
    }
  };

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50">
        <Loader2 className="h-10 w-10 animate-spin text-orange-600" />
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-50">
      <div className="mx-auto max-w-5xl px-4 py-6">
        <div className="mb-4 flex flex-wrap items-center gap-3">
          <Button variant="ghost" size="sm" asChild>
            <Link to={`/restaurant/${restaurantId}/analytics`}>
              <ArrowLeft className="h-4 w-4" /> Back
            </Link>
          </Button>
          <h1 className="text-xl font-semibold text-slate-800">Employees &amp; Permissions</h1>
          <div className="ml-auto flex gap-2">
            <Button variant="outline" size="sm" onClick={loadEmployees}>
              <RefreshCw className="h-4 w-4" /> Refresh
            </Button>
            <Button size="sm" className="bg-orange-600 hover:bg-orange-700" onClick={() => setShowInvite(true)}>
              <UserPlus className="h-4 w-4" /> Invite employee
            </Button>
          </div>
        </div>

        <Tabs value={tab} onValueChange={setTab}>
          <TabsList className="mb-4">
            <TabsTrigger value="team">Team</TabsTrigger>
            <TabsTrigger value="roles">Role presets</TabsTrigger>
            <TabsTrigger value="audit">Audit log</TabsTrigger>
          </TabsList>

          {/* Team */}
          <TabsContent value="team">
            <div className="space-y-3">
              {employees.map((employee) => (
                <Card key={employee.id}>
                  <CardContent className="p-4">
                    <div className="flex flex-wrap items-center gap-3">
                      <div className="flex h-11 w-11 items-center justify-center rounded-full bg-gradient-to-br from-orange-500 to-amber-500 text-white">
                        {employee.is_owner ? <Crown className="h-5 w-5" /> : <Shield className="h-5 w-5" />}
                      </div>
                      <div className="min-w-[180px] flex-1">
                        <div className="flex items-center gap-2">
                          <span className="font-semibold text-slate-800">{employee.name || 'Unnamed'}</span>
                          {employee.is_owner && (
                            <Badge className="bg-amber-100 text-amber-700 hover:bg-amber-100">Owner</Badge>
                          )}
                        </div>
                        <div className="text-xs text-slate-500">{employee.email}</div>
                      </div>
                      <Badge variant="secondary">{employee.role_label || employee.role}</Badge>
                      <Badge className={cn('capitalize', STATUS_STYLES[employee.status] || 'bg-slate-100 text-slate-600')}>
                        {employee.status}
                      </Badge>
                      {!employee.is_owner && (
                        <div className="ml-auto flex flex-wrap gap-1">
                          {employee.status === 'invited' && (
                            <Button size="sm" variant="outline" onClick={() => resendInvite(employee)}>
                              <Mail className="h-3.5 w-3.5" /> Resend
                            </Button>
                          )}
                          <Button size="sm" variant="outline" onClick={() => setEditTarget(employee)}>
                            <Pencil className="h-3.5 w-3.5" /> Edit
                          </Button>
                          {employee.is_active ? (
                            <Button size="sm" variant="ghost" className="text-red-600 hover:bg-red-50" onClick={() => setActive(employee, false)}>
                              <Power className="h-3.5 w-3.5" /> Disable
                            </Button>
                          ) : (
                            <Button size="sm" variant="ghost" className="text-emerald-700 hover:bg-emerald-50" onClick={() => setActive(employee, true)}>
                              <Power className="h-3.5 w-3.5" /> Activate
                            </Button>
                          )}
                        </div>
                      )}
                    </div>
                    <div className="mt-3 flex flex-wrap gap-1">
                      {(employee.permissions || []).includes('*') ? (
                        <Badge className="bg-purple-100 text-purple-700 hover:bg-purple-100">All permissions</Badge>
                      ) : (
                        (employee.permissions || []).map((perm) => (
                          <span key={perm} className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] text-slate-600">
                            {PERMISSION_LABELS[perm] || perm}
                          </span>
                        ))
                      )}
                    </div>
                  </CardContent>
                </Card>
              ))}
            </div>
          </TabsContent>

          {/* Role presets */}
          <TabsContent value="roles">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              {(catalog.roles || []).map((role) => (
                <Card key={role.id}>
                  <CardContent className="p-4">
                    <div className="mb-2 flex items-center gap-2">
                      <Shield className="h-4 w-4 text-orange-500" />
                      <span className="font-semibold text-slate-800">{role.label}</span>
                    </div>
                    <div className="flex flex-wrap gap-1">
                      {role.permissions.includes('*') ? (
                        <Badge className="bg-purple-100 text-purple-700 hover:bg-purple-100">Every permission</Badge>
                      ) : (
                        role.permissions.map((perm) => (
                          <span key={perm} className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] text-slate-600">
                            {PERMISSION_LABELS[perm] || perm}
                          </span>
                        ))
                      )}
                    </div>
                  </CardContent>
                </Card>
              ))}
            </div>
          </TabsContent>

          {/* Audit log */}
          <TabsContent value="audit">
            <div className="space-y-2">
              {auditLogs.map((log) => (
                <Card key={log.id}>
                  <CardContent className="flex flex-wrap items-center gap-3 p-3 text-sm">
                    <History className="h-4 w-4 text-slate-400" />
                    <Badge variant="secondary" className="font-mono text-[11px]">{log.action}</Badge>
                    <span className="text-slate-600">{log.actor_name || log.actor?.name || 'system'}</span>
                    {log.target_type && <span className="text-xs text-slate-400">{log.target_type}</span>}
                    <span className="ml-auto text-xs text-slate-400">
                      {new Date(log.created_at).toLocaleString([], { dateStyle: 'short', timeStyle: 'short' })}
                    </span>
                  </CardContent>
                </Card>
              ))}
              {auditLogs.length === 0 && <p className="py-12 text-center text-sm text-slate-400">No activity recorded yet.</p>}
            </div>
          </TabsContent>
        </Tabs>
      </div>

      <InviteDialog
        open={showInvite}
        onOpenChange={setShowInvite}
        restaurantId={restaurantId}
        roles={catalog.roles || []}
        allPermissions={allPermissions}
        onDone={loadEmployees}
      />

      <EditDialog
        employee={editTarget}
        onOpenChange={(open) => !open && setEditTarget(null)}
        roles={catalog.roles || []}
        allPermissions={allPermissions}
        onDone={loadEmployees}
      />
    </div>
  );
}

function PermissionPicker({ allPermissions, selected, onToggle, disabled }) {
  return (
    <div className="grid grid-cols-2 gap-2">
      {allPermissions.map((perm) => (
        <label
          key={perm}
          className={cn(
            'flex cursor-pointer items-center gap-2 rounded-lg border px-2.5 py-1.5 text-xs',
            disabled && 'cursor-not-allowed opacity-60',
          )}
        >
          <Checkbox checked={selected.includes(perm)} disabled={disabled} onCheckedChange={() => onToggle(perm)} />
          {PERMISSION_LABELS[perm] || perm}
        </label>
      ))}
    </div>
  );
}

function InviteDialog({ open, onOpenChange, restaurantId, roles, allPermissions, onDone }) {
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [role, setRole] = useState('waiter');
  const [permissions, setPermissions] = useState([]);
  const [busy, setBusy] = useState(false);

  const rolePreset = useMemo(
    () => roles.find((r) => r.id === role)?.permissions || [],
    [roles, role],
  );

  useEffect(() => {
    if (open) {
      setName('');
      setEmail('');
      setRole('waiter');
      setPermissions([]);
    }
  }, [open]);

  const toggle = (perm) =>
    setPermissions((prev) => (prev.includes(perm) ? prev.filter((p) => p !== perm) : [...prev, perm]));

  const submit = async () => {
    if (!name.trim() || !email.trim()) {
      toast.error('Name and email are required');
      return;
    }
    setBusy(true);
    try {
      await axios.post(`${API}/v2/restaurants/${restaurantId}/employees/invite`, {
        name: name.trim(),
        email: email.trim(),
        role,
        permissions: permissions.length > 0 ? permissions : null,
      });
      toast.success(`Invite sent to ${email.trim()}`);
      onOpenChange(false);
      onDone();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Could not send the invite');
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-lg">
        <DialogHeader>
          <DialogTitle>Invite employee</DialogTitle>
        </DialogHeader>
        <div className="space-y-3">
          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1">
              <Label className="text-xs">Name *</Label>
              <Input value={name} onChange={(e) => setName(e.target.value)} />
            </div>
            <div className="space-y-1">
              <Label className="text-xs">Email *</Label>
              <Input type="email" value={email} onChange={(e) => setEmail(e.target.value)} />
            </div>
          </div>
          <div className="space-y-1">
            <Label className="text-xs">Role</Label>
            <Select value={role} onValueChange={(v) => { setRole(v); setPermissions([]); }}>
              <SelectTrigger>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {roles
                  .filter((r) => r.id !== 'owner')
                  .map((r) => (
                    <SelectItem key={r.id} value={r.id}>
                      {r.label}
                    </SelectItem>
                  ))}
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <Label className="text-xs">Custom permissions</Label>
              <span className="text-[11px] text-slate-400">
                {permissions.length === 0
                  ? `Using ${role} preset (${rolePreset.length === 0 ? 'none' : rolePreset.length} perms)`
                  : `${permissions.length} selected`}
              </span>
            </div>
            <PermissionPicker allPermissions={allPermissions} selected={permissions} onToggle={toggle} />
          </div>
          <Button className="w-full bg-orange-600 hover:bg-orange-700" disabled={busy} onClick={submit}>
            {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <UserPlus className="h-4 w-4" />}
            Send invite
          </Button>
          <p className="text-center text-[11px] text-slate-400">
            An email with a secure activation link is sent via your connected Gmail account.
          </p>
        </div>
      </DialogContent>
    </Dialog>
  );
}

function EditDialog({ employee, onOpenChange, roles, allPermissions, onDone }) {
  const [name, setName] = useState('');
  const [role, setRole] = useState('waiter');
  const [permissions, setPermissions] = useState([]);
  const [isActive, setIsActive] = useState(true);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (employee) {
      setName(employee.name || '');
      setRole(employee.role || 'waiter');
      setPermissions((employee.permissions || []).filter((p) => p !== '*'));
      setIsActive(!!employee.is_active);
    }
  }, [employee]);

  const toggle = (perm) =>
    setPermissions((prev) => (prev.includes(perm) ? prev.filter((p) => p !== perm) : [...prev, perm]));

  const submit = async () => {
    setBusy(true);
    try {
      await axios.patch(`${API}/v2/employees/${employee.id}`, {
        name: name.trim() || null,
        role,
        permissions,
        is_active: isActive,
      });
      toast.success('Employee updated');
      onOpenChange(false);
      onDone();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Could not update the employee');
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog open={!!employee} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-lg">
        <DialogHeader>
          <DialogTitle>Edit {employee?.name || 'employee'}</DialogTitle>
        </DialogHeader>
        <div className="space-y-3">
          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1">
              <Label className="text-xs">Name</Label>
              <Input value={name} onChange={(e) => setName(e.target.value)} />
            </div>
            <div className="space-y-1">
              <Label className="text-xs">Role</Label>
              <Select value={role} onValueChange={setRole}>
                <SelectTrigger>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {roles
                    .filter((r) => r.id !== 'owner')
                    .map((r) => (
                      <SelectItem key={r.id} value={r.id}>
                        {r.label}
                      </SelectItem>
                    ))}
                </SelectContent>
              </Select>
            </div>
          </div>
          <div className="flex items-center justify-between rounded-lg border px-3 py-2">
            <Label className="text-sm">Active account</Label>
            <Switch checked={isActive} onCheckedChange={setIsActive} />
          </div>
          <div className="space-y-2">
            <Label className="text-xs">Permissions</Label>
            <PermissionPicker allPermissions={allPermissions} selected={permissions} onToggle={toggle} />
            <p className="text-[11px] text-slate-400">
              Leave empty to inherit the {role} role preset. Owners always hold every permission.
            </p>
          </div>
          <Button className="w-full bg-orange-600 hover:bg-orange-700" disabled={busy} onClick={submit}>
            {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Check className="h-4 w-4" />}
            Save changes
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
