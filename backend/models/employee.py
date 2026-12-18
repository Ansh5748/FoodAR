"""Employee / staff access models with granular RBAC (Phase 3)."""

from typing import List, Optional

from pydantic import BaseModel, EmailStr, Field

EMPLOYEE_STATUSES = ["invited", "active", "disabled"]


class EmployeeInvite(BaseModel):
    name: str
    email: EmailStr
    role: str = "waiter"
    permissions: Optional[List[str]] = None  # None -> derive from role preset
    channels: Optional[List[str]] = None


class EmployeeUpdate(BaseModel):
    name: Optional[str] = None
    role: Optional[str] = None
    permissions: Optional[List[str]] = None
    channels: Optional[List[str]] = None
    is_active: Optional[bool] = None
    pin: Optional[str] = None


class StaffLogin(BaseModel):
    email: EmailStr
    password: str


class StaffAcceptInvite(BaseModel):
    token: str
    password: str
    name: Optional[str] = None


class StaffPinLogin(BaseModel):
    email: EmailStr
    pin: str
