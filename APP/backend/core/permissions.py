"""Granular RBAC permissions and preset staff roles for DishLook v2.

The permission strings are the contract shared with the frontend. A principal
with the wildcard `*` (owner) or `full_super_admin_access` (super admin) passes
every check.
"""

from typing import Dict, List, Optional

# ---- Granular permission tokens -------------------------------------------------
VIEW_ORDERS = "view_orders"
EDIT_ORDERS = "edit_orders"
VOID_ITEMS = "void_items"
ACCEPT_WAITER_CALLS = "accept_waiter_calls"
REQUEST_BILL_HANDLE = "request_bill_handle"
MANAGE_BOOKINGS = "manage_bookings"
EDIT_3D_FLOOR = "edit_3d_floor"
PROCESS_BILLS = "process_bills"
VIEW_ANALYTICS = "view_analytics"
MANAGE_MENU = "manage_menu"
TOGGLE_STOCK = "toggle_stock"
MANAGE_STAFF = "manage_staff"

ALL_PERMISSIONS: List[str] = [
    VIEW_ORDERS,
    EDIT_ORDERS,
    VOID_ITEMS,
    ACCEPT_WAITER_CALLS,
    REQUEST_BILL_HANDLE,
    MANAGE_BOOKINGS,
    EDIT_3D_FLOOR,
    PROCESS_BILLS,
    VIEW_ANALYTICS,
    MANAGE_MENU,
    TOGGLE_STOCK,
    MANAGE_STAFF,
]

WILDCARD = "*"

# ---- Preset roles ---------------------------------------------------------------
ROLE_OWNER = "owner"
ROLE_MANAGER = "manager"
ROLE_HOST = "host"
ROLE_COUNTER = "counter"
ROLE_WAITER = "waiter"
ROLE_KITCHEN = "kitchen"

PRESET_ROLES: List[str] = [ROLE_OWNER, ROLE_MANAGER, ROLE_HOST, ROLE_COUNTER, ROLE_WAITER, ROLE_KITCHEN]

ROLE_LABELS: Dict[str, str] = {
    ROLE_OWNER: "Owner",
    ROLE_MANAGER: "Manager",
    ROLE_HOST: "Host",
    ROLE_COUNTER: "Counter / Cashier",
    ROLE_WAITER: "Waiter",
    ROLE_KITCHEN: "Kitchen / Chef",
}

ROLE_PERMISSIONS: Dict[str, List[str]] = {
    ROLE_OWNER: [WILDCARD],
    ROLE_MANAGER: [
        VIEW_ORDERS, EDIT_ORDERS, VOID_ITEMS, ACCEPT_WAITER_CALLS, REQUEST_BILL_HANDLE,
        MANAGE_BOOKINGS, EDIT_3D_FLOOR, PROCESS_BILLS, VIEW_ANALYTICS, MANAGE_MENU, TOGGLE_STOCK,
    ],
    ROLE_HOST: [VIEW_ORDERS, MANAGE_BOOKINGS, ACCEPT_WAITER_CALLS],
    ROLE_COUNTER: [
        VIEW_ORDERS, EDIT_ORDERS, ACCEPT_WAITER_CALLS, REQUEST_BILL_HANDLE,
        PROCESS_BILLS, VIEW_ANALYTICS, TOGGLE_STOCK,
    ],
    ROLE_WAITER: [VIEW_ORDERS, EDIT_ORDERS, ACCEPT_WAITER_CALLS, REQUEST_BILL_HANDLE, TOGGLE_STOCK],
    ROLE_KITCHEN: [VIEW_ORDERS, TOGGLE_STOCK, EDIT_ORDERS],
}


def permissions_for_role(role: Optional[str]) -> List[str]:
    """Effective permissions for a preset role (empty for unknown roles)."""
    if not role:
        return []
    return list(ROLE_PERMISSIONS.get(role, []))


def has_permission(permissions: Optional[List[str]], required: str) -> bool:
    """True when `required` is granted, honouring wildcards."""
    if not permissions:
        return False
    if WILDCARD in permissions or "full_super_admin_access" in permissions:
        return True
    return required in permissions


def has_any_permission(permissions: Optional[List[str]], required: List[str]) -> bool:
    return any(has_permission(permissions, perm) for perm in required)
