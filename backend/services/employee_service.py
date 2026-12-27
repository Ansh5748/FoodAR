"""Employee lifecycle + granular RBAC.

Owners implicitly hold every permission (wildcard `*`). Staff hold an explicit
permission list that defaults to their role preset. Invites are emailed through
the existing Gmail SMTP service; accepting an invite sets a password and
activates the account, after which the employee signs in to get a `staff` JWT.
"""

import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import HTTPException

from core.config import settings
from core.permissions import (
    ALL_PERMISSIONS,
    ROLE_LABELS,
    ROLE_OWNER,
    WILDCARD,
    permissions_for_role,
)
from core.security import (
    SCOPE_STAFF,
    SCOPE_STAFF_INVITE,
    create_scoped_token,
    create_staff_invite_token,
    decode_scoped_token,
    hash_password,
    hash_secret,
    verify_password,
    verify_secret,
)
from core.utils import new_id, serialize_doc, utcnow
from core.ws_manager import emit

from . import email_service

logger = logging.getLogger(__name__)

STATUS_INVITED = "invited"
STATUS_ACTIVE = "active"
STATUS_DISABLED = "disabled"


def effective_permissions(role: Optional[str], explicit: Optional[List[str]]) -> List[str]:
    """Explicit permissions win; otherwise fall back to the role preset."""
    if explicit:
        if WILDCARD in explicit:
            return [WILDCARD]
        return [p for p in explicit if p in ALL_PERMISSIONS]
    return permissions_for_role(role)


def public_employee(doc: Dict[str, Any], *, owner: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    if owner is not None:
        return {
            "id": "owner",
            "name": owner.get("name") or "Owner",
            "email": owner.get("email"),
            "role": ROLE_OWNER,
            "role_label": ROLE_LABELS.get(ROLE_OWNER, "Owner"),
            "permissions": [WILDCARD],
            "status": STATUS_ACTIVE,
            "is_active": True,
            "is_owner": True,
            "created_at": serialize_doc({"created_at": owner.get("created_at")}).get("created_at"),
        }
    out = serialize_doc(doc) or {}
    for secret in ("password_hash", "invite_token", "pin_hash"):
        out.pop(secret, None)
    out["role_label"] = ROLE_LABELS.get(doc.get("role"), doc.get("role"))
    out["is_owner"] = False
    return out


def invite_url(token: str) -> str:
    base = (settings.frontend_url or "").rstrip("/")
    return f"{base}/staff/accept?token={token}"


async def _owner_user(db: Any, restaurant: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    return await db.users.find_one({"id": restaurant.get("owner_id")})


async def list_employees(db: Any, restaurant: Dict[str, Any]) -> List[Dict[str, Any]]:
    entries: List[Dict[str, Any]] = []
    owner = await _owner_user(db, restaurant)
    if owner:
        entries.append(public_employee({}, owner=owner))
    employees = await db.employees.find({"restaurant_id": restaurant["id"]}).sort("created_at", 1).to_list(500)
    entries.extend(public_employee(e) for e in employees)
    return entries


def _invite_email_html(restaurant: Dict[str, Any], employee: Dict[str, Any], url: str) -> str:
    role_label = ROLE_LABELS.get(employee.get("role"), employee.get("role"))
    return f"""
      <p>Hi {employee.get('name') or 'there'},</p>
      <p>You have been invited to join <strong>{restaurant.get('name', 'DishLook')}</strong>
      as <strong>{role_label}</strong>.</p>
      <p>Set your password to activate your staff account:</p>
      <p style="margin-top:22px;">
        <a href="{url}" style="background:#EA580C;color:#fff;padding:11px 18px;border-radius:8px;text-decoration:none;">Accept invite</a>
      </p>
      <p style="color:#8a6a52;font-size:13px;">This invite link expires in {settings.staff_invite_expire_hours} hours.</p>
    """


async def send_invite_email(restaurant: Dict[str, Any], employee: Dict[str, Any], url: str) -> bool:
    return await email_service.send_email(
        employee["email"],
        f"You're invited to {restaurant.get('name', 'DishLook')}",
        email_service._shell("Staff invitation", _invite_email_html(restaurant, employee, url)),
    )


async def invite_employee(
    db: Any,
    restaurant: Dict[str, Any],
    payload: Any,
    *,
    actor: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    email = str(payload.email).lower().strip()
    existing = await db.employees.find_one({"restaurant_id": restaurant["id"], "email": email})
    if existing and existing.get("status") == STATUS_ACTIVE:
        raise HTTPException(status_code=409, detail="This email already has an active staff account")

    permissions = effective_permissions(payload.role, payload.permissions)
    now = utcnow()
    employee_id = existing["id"] if existing else new_id()
    token = create_staff_invite_token(employee_id, restaurant["id"], email)

    doc = {
        "id": employee_id,
        "restaurant_id": restaurant["id"],
        "name": payload.name,
        "email": email,
        "role": payload.role,
        "permissions": permissions,
        "channels": payload.channels,
        "status": STATUS_INVITED,
        "is_active": False,
        "password_hash": existing.get("password_hash") if existing else None,
        "pin_hash": existing.get("pin_hash") if existing else None,
        "invite_token": token,
        "invited_by": (actor or {}).get("name"),
        "created_at": existing.get("created_at") if existing else now,
        "updated_at": now,
    }
    await db.employees.update_one({"id": employee_id}, {"$set": doc}, upsert=True)

    await send_invite_email(restaurant, doc, invite_url(token))
    await emit(restaurant["id"], "employee.invited", {"employee_id": employee_id, "email": email, "role": payload.role})
    return public_employee(doc)


async def resend_invite(db: Any, restaurant: Dict[str, Any], employee: Dict[str, Any]) -> Dict[str, Any]:
    if employee.get("status") == STATUS_ACTIVE:
        raise HTTPException(status_code=409, detail="Account is already active")
    token = create_staff_invite_token(employee["id"], restaurant["id"], employee["email"])
    await db.employees.update_one(
        {"id": employee["id"]},
        {"$set": {"invite_token": token, "status": STATUS_INVITED, "is_active": False, "updated_at": utcnow()}},
    )
    employee.update({"invite_token": token, "status": STATUS_INVITED, "is_active": False})
    sent = await send_invite_email(restaurant, employee, invite_url(token))
    return {"sent": sent, "employee": public_employee(employee)}


async def accept_invite(db: Any, token: str, password: str, name: Optional[str] = None) -> Dict[str, Any]:
    try:
        payload = decode_scoped_token(token, SCOPE_STAFF_INVITE)
    except Exception:
        raise HTTPException(status_code=400, detail="This invite link is invalid or has expired")

    employee = await db.employees.find_one({"invite_token": token})
    if not employee:
        raise HTTPException(status_code=400, detail="This invite link is no longer valid")
    if employee.get("status") == STATUS_ACTIVE:
        raise HTTPException(status_code=409, detail="This invite has already been used")

    now = utcnow()
    updates = {
        "password_hash": hash_password(password),
        "status": STATUS_ACTIVE,
        "is_active": True,
        "accepted_at": now,
        "updated_at": now,
    }
    if name:
        updates["name"] = name
    await db.employees.update_one(
        {"id": employee["id"]},
        {"$set": updates, "$unset": {"invite_token": ""}},
    )
    employee.update(updates)
    employee.pop("invite_token", None)

    restaurant = await db.restaurants.find_one({"id": employee["restaurant_id"]})
    await emit(employee["restaurant_id"], "employee.activated", {"employee_id": employee["id"], "email": employee["email"]})
    return {"employee": public_employee(employee), "restaurant": serialize_doc(restaurant)}


def _staff_token(employee: Dict[str, Any]) -> str:
    return create_scoped_token(
        scope=SCOPE_STAFF,
        subject=employee["email"],
        restaurant_id=employee["restaurant_id"],
        expires_delta=timedelta(hours=12),
        extra={"employee_id": employee["id"], "role": employee.get("role")},
    )


async def login(db: Any, email: str, password: str) -> Dict[str, Any]:
    email = str(email).lower().strip()
    employee = await db.employees.find_one({"email": email})
    if not employee:
        raise HTTPException(status_code=400, detail="Invalid email or password")
    if employee.get("status") != STATUS_ACTIVE or not employee.get("is_active"):
        raise HTTPException(status_code=403, detail="This staff account is not active")
    if not verify_password(password, employee.get("password_hash")):
        raise HTTPException(status_code=400, detail="Invalid email or password")

    now = utcnow()
    await db.employees.update_one({"id": employee["id"]}, {"$set": {"last_login_at": now}})
    restaurant = await db.restaurants.find_one({"id": employee["restaurant_id"]})
    return {
        "access_token": _staff_token(employee),
        "token_type": "bearer",
        "employee": public_employee(employee),
        "restaurant": serialize_doc(restaurant),
    }


async def update_employee(
    db: Any,
    employee: Dict[str, Any],
    payload: Any,
    *,
    actor: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    updates: Dict[str, Any] = {}
    data = payload.model_dump(exclude_none=True) if hasattr(payload, "model_dump") else payload.dict(exclude_none=True)

    if "name" in data:
        updates["name"] = data["name"]
    if "role" in data:
        updates["role"] = data["role"]
    if "permissions" in data:
        updates["permissions"] = effective_permissions(employee.get("role"), data["permissions"])
    elif "role" in data:
        # Role changed without explicit permissions -> adopt the new preset.
        updates["permissions"] = permissions_for_role(data["role"])
    if "channels" in data:
        updates["channels"] = data["channels"]
    if "is_active" in data:
        updates["is_active"] = bool(data["is_active"])
        updates["status"] = STATUS_ACTIVE if data["is_active"] else STATUS_DISABLED
    if data.get("pin"):
        updates["pin_hash"] = hash_secret(data["pin"])

    if not updates:
        return public_employee(employee)
    updates["updated_at"] = utcnow()
    await db.employees.update_one({"id": employee["id"]}, {"$set": updates})
    employee.update(updates)
    await emit(employee["restaurant_id"], "employee.updated", {"employee_id": employee["id"], "role": employee.get("role"), "is_active": employee.get("is_active")})
    return public_employee(employee)


async def set_active(db: Any, employee: Dict[str, Any], active: bool) -> Dict[str, Any]:
    now = utcnow()
    updates = {"is_active": bool(active), "status": STATUS_ACTIVE if active else STATUS_DISABLED, "updated_at": now}
    await db.employees.update_one({"id": employee["id"]}, {"$set": updates})
    employee.update(updates)
    await emit(employee["restaurant_id"], "employee.updated", {"employee_id": employee["id"], "is_active": active})
    return public_employee(employee)


def roles_catalog() -> Dict[str, Any]:
    return {
        "permissions": ALL_PERMISSIONS,
        "roles": [
            {
                "id": role,
                "label": ROLE_LABELS.get(role, role),
                "permissions": permissions_for_role(role),
            }
            for role in ROLE_LABELS
        ],
    }
