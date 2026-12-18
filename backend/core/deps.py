"""FastAPI dependencies for v2 routers.

These are additive: they read the shared database via `core.db` and verify both
owner/admin JWTs (existing `users` collection) and staff JWTs (`employees`
collection) so deactivating a staff member instantly revokes their tokens.
"""

from typing import Any, Dict, List, Optional

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from . import db as db_module
from .permissions import has_any_permission, has_permission
from .security import decode_token

bearer_scheme = HTTPBearer(auto_error=False)

OWNER_ROLES = ("restaurant_owner", "admin", "super_admin")


def get_db():
    """Provide the shared Motor database to new v2 endpoints."""
    return db_module.get_db()


async def principal_from_token(token: str) -> Optional[Dict[str, Any]]:
    """Resolve a principal dict from a bearer token, or None when invalid."""
    try:
        payload = decode_token(token)
    except Exception:
        return None

    if payload.get("token_type") not in ("access", "staff", None):
        return None

    email = payload.get("sub")
    if not email:
        return None

    db = db_module.get_db()

    user = await db.users.find_one({"email": email})
    if user:
        if user.get("is_active", True) is False:
            return None
        # Owners (restaurant_owner / admin / super_admin) implicitly hold every
        # granular permission via the wildcard, so they pass every permission check.
        permissions = list(user.get("permissions") or [])
        if user.get("role") in OWNER_ROLES and "*" not in permissions:
            permissions.append("*")
        return {
            "kind": "user",
            "id": user.get("id"),
            "email": user.get("email"),
            "name": user.get("name"),
            "role": user.get("role"),
            "permissions": permissions,
            "restaurant_id": payload.get("restaurant_id") or user.get("default_restaurant_id"),
        }

    employee = await db.employees.find_one({"email": email})
    if employee:
        if not employee.get("is_active", True):
            return None
        return {
            "kind": "employee",
            "id": employee.get("id"),
            "email": employee.get("email"),
            "name": employee.get("name"),
            "role": employee.get("role"),
            "permissions": employee.get("permissions") or [],
            "restaurant_id": payload.get("restaurant_id") or employee.get("restaurant_id"),
        }

    return None


async def get_optional_principal(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
) -> Optional[Dict[str, Any]]:
    if credentials is None or not credentials.credentials:
        return None
    return await principal_from_token(credentials.credentials)


async def get_current_principal(
    principal: Optional[Dict[str, Any]] = Depends(get_optional_principal),
) -> Dict[str, Any]:
    if principal is None:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return principal


def require_permission(*required: str):
    """Dependency enforcing that the principal holds ALL given permissions."""

    async def _dep(principal: Dict[str, Any] = Depends(get_current_principal)) -> Dict[str, Any]:
        for perm in required:
            if not has_permission(principal.get("permissions"), perm):
                raise HTTPException(status_code=403, detail=f"Missing permission: {perm}")
        return principal

    return _dep


def require_any_permission(*required: str):
    """Dependency enforcing that the principal holds AT LEAST ONE permission."""

    async def _dep(principal: Dict[str, Any] = Depends(get_current_principal)) -> Dict[str, Any]:
        if not has_any_permission(principal.get("permissions"), list(required)):
            raise HTTPException(status_code=403, detail=f"Requires one of: {', '.join(required)}")
        return principal

    return _dep


async def require_owner(principal: Dict[str, Any] = Depends(get_current_principal)) -> Dict[str, Any]:
    if principal.get("kind") != "user" and principal.get("role") not in OWNER_ROLES:
        raise HTTPException(status_code=403, detail="Owner access required")
    if principal.get("role") not in OWNER_ROLES and not has_permission(principal.get("permissions"), "*"):
        raise HTTPException(status_code=403, detail="Owner access required")
    return principal


def ensure_restaurant_scope(principal: Dict[str, Any], restaurant_id: str) -> None:
    """Raise 403 when a staff principal acts outside their restaurant."""
    if principal.get("role") in OWNER_ROLES:
        return
    if principal.get("kind") == "employee":
        scoped = principal.get("restaurant_id")
        if scoped and scoped != restaurant_id:
            raise HTTPException(status_code=403, detail="Not authorised for this restaurant")


async def assert_restaurant_access(db: Any, principal: Dict[str, Any], restaurant_id: str) -> Dict[str, Any]:
    """Load a restaurant and verify the principal may operate on it."""
    restaurant = await db.restaurants.find_one({"id": restaurant_id})
    if not restaurant:
        raise HTTPException(status_code=404, detail="Restaurant not found")

    role = principal.get("role")
    if role in OWNER_ROLES or has_permission(principal.get("permissions"), "*"):
        return restaurant

    if principal.get("kind") == "employee":
        ensure_restaurant_scope(principal, restaurant_id)
        return restaurant

    if restaurant.get("owner_id") != principal.get("id"):
        raise HTTPException(status_code=403, detail="Not authorised for this restaurant")
    return restaurant
