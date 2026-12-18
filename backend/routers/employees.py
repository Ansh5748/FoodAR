"""Employee, RBAC and staff-auth APIs (invites, permissions, audit trail)."""

import logging
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from core.audit import list_audit_logs, log_action
from core.deps import (
    assert_restaurant_access,
    get_current_principal,
    get_db,
    require_permission,
)
from core.permissions import MANAGE_STAFF, ROLE_LABELS, has_permission
from core.utils import serialize_doc
from models.employee import EmployeeInvite, EmployeeUpdate, StaffAcceptInvite, StaffLogin
from services.employee_service import (
    accept_invite,
    invite_employee,
    list_employees,
    login as staff_login,
    public_employee,
    resend_invite,
    roles_catalog,
    set_active,
    update_employee,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["employees"])


async def _load_employee(db: Any, employee_id: str) -> Dict[str, Any]:
    if employee_id == "owner":
        raise HTTPException(status_code=400, detail="The owner account is managed from your profile")
    employee = await db.employees.find_one({"id": employee_id})
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found")
    return employee


# ---- catalog --------------------------------------------------------------------
@router.get("/api/v2/roles")
async def get_roles_catalog(principal: Dict[str, Any] = Depends(get_current_principal)):
    return roles_catalog()


# ---- staff self-service ---------------------------------------------------------
@router.post("/api/v2/public/staff/login")
async def staff_login_route(payload: StaffLogin, db: Any = Depends(get_db)):
    return await staff_login(db, str(payload.email), payload.password)


@router.get("/api/v2/public/staff/invite")
async def validate_invite(token: str = Query(...), db: Any = Depends(get_db)):
    employee = await db.employees.find_one({"invite_token": token})
    if not employee:
        raise HTTPException(status_code=400, detail="This invite link is invalid or has already been used")
    restaurant = await db.restaurants.find_one({"id": employee["restaurant_id"]})
    return {
        "employee": {
            "name": employee.get("name"),
            "email": employee.get("email"),
            "role": employee.get("role"),
            "role_label": ROLE_LABELS.get(employee.get("role"), employee.get("role")),
        },
        "restaurant": {"id": (restaurant or {}).get("id"), "name": (restaurant or {}).get("name")},
    }


@router.post("/api/v2/public/staff/accept")
async def accept_invite_route(payload: StaffAcceptInvite, db: Any = Depends(get_db)):
    return await accept_invite(db, payload.token, payload.password, payload.name)


@router.get("/api/v2/staff/me")
async def staff_me(principal: Dict[str, Any] = Depends(get_current_principal), db: Any = Depends(get_db)):
    restaurant = None
    if principal.get("restaurant_id"):
        restaurant = serialize_doc(await db.restaurants.find_one({"id": principal["restaurant_id"]}))
    return {
        "id": principal.get("id"),
        "name": principal.get("name"),
        "email": principal.get("email"),
        "role": principal.get("role"),
        "role_label": ROLE_LABELS.get(principal.get("role"), principal.get("role")),
        "kind": principal.get("kind"),
        "permissions": principal.get("permissions") or [],
        "is_owner": principal.get("role") in ("restaurant_owner", "admin", "super_admin") or has_permission(principal.get("permissions"), "*"),
        "restaurant": restaurant,
    }


# ---- owner / manager: employee management --------------------------------------
@router.get("/api/v2/restaurants/{restaurant_id}/employees")
async def get_employees(
    restaurant_id: str,
    principal: Dict[str, Any] = Depends(require_permission(MANAGE_STAFF)),
    db: Any = Depends(get_db),
):
    restaurant = await assert_restaurant_access(db, principal, restaurant_id)
    return await list_employees(db, restaurant)


@router.post("/api/v2/restaurants/{restaurant_id}/employees/invite")
async def invite_employee_route(
    restaurant_id: str,
    payload: EmployeeInvite,
    principal: Dict[str, Any] = Depends(require_permission(MANAGE_STAFF)),
    db: Any = Depends(get_db),
):
    restaurant = await assert_restaurant_access(db, principal, restaurant_id)
    employee = await invite_employee(db, restaurant, payload, actor=principal)
    await log_action(
        db, restaurant_id, "employee.invite", actor=principal, target_type="employee",
        target_id=employee["id"], details={"email": employee.get("email"), "role": employee.get("role")},
    )
    return employee


@router.post("/api/v2/employees/{employee_id}/resend-invite")
async def resend_invite_route(
    employee_id: str,
    principal: Dict[str, Any] = Depends(require_permission(MANAGE_STAFF)),
    db: Any = Depends(get_db),
):
    employee = await _load_employee(db, employee_id)
    restaurant = await assert_restaurant_access(db, principal, employee["restaurant_id"])
    return await resend_invite(db, restaurant, employee)


@router.patch("/api/v2/employees/{employee_id}")
async def update_employee_route(
    employee_id: str,
    payload: EmployeeUpdate,
    principal: Dict[str, Any] = Depends(require_permission(MANAGE_STAFF)),
    db: Any = Depends(get_db),
):
    employee = await _load_employee(db, employee_id)
    await assert_restaurant_access(db, principal, employee["restaurant_id"])
    updated = await update_employee(db, employee, payload, actor=principal)
    await log_action(
        db, employee["restaurant_id"], "employee.update", actor=principal, target_type="employee",
        target_id=employee_id, details={"role": payload.role, "is_active": payload.is_active},
    )
    return updated


@router.post("/api/v2/employees/{employee_id}/activate")
async def set_employee_active(
    employee_id: str,
    active: bool = Query(default=True),
    principal: Dict[str, Any] = Depends(require_permission(MANAGE_STAFF)),
    db: Any = Depends(get_db),
):
    employee = await _load_employee(db, employee_id)
    await assert_restaurant_access(db, principal, employee["restaurant_id"])
    updated = await set_active(db, employee, active)
    await log_action(
        db, employee["restaurant_id"], "employee.activate" if active else "employee.deactivate",
        actor=principal, target_type="employee", target_id=employee_id,
    )
    return updated


@router.delete("/api/v2/employees/{employee_id}")
async def deactivate_employee(
    employee_id: str,
    principal: Dict[str, Any] = Depends(require_permission(MANAGE_STAFF)),
    db: Any = Depends(get_db),
):
    employee = await _load_employee(db, employee_id)
    await assert_restaurant_access(db, principal, employee["restaurant_id"])
    updated = await set_active(db, employee, False)
    await log_action(
        db, employee["restaurant_id"], "employee.deactivate", actor=principal, severity="warning",
        target_type="employee", target_id=employee_id,
    )
    return {"message": "Employee deactivated", "employee": updated}


# ---- audit trail ----------------------------------------------------------------
@router.get("/api/v2/restaurants/{restaurant_id}/audit-logs")
async def get_audit_logs(
    restaurant_id: str,
    action: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    principal: Dict[str, Any] = Depends(require_permission(MANAGE_STAFF)),
    db: Any = Depends(get_db),
):
    await assert_restaurant_access(db, principal, restaurant_id)
    return await list_audit_logs(db, restaurant_id, action=action, limit=limit)
