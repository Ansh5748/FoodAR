"""Security primitives for DishLook v2.

Mirrors the token format already issued by `server.py` (Hs256, `sub` = email,
`token_type` = access/refresh) so existing JWT auth keeps working, and adds
scoped tokens (table sessions, staff invites), PIN hashing and HMAC signing for
QR payloads.
"""

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

import jwt
from passlib.context import CryptContext

from .config import settings

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# Token scopes / types
TOKEN_ACCESS = "access"
TOKEN_REFRESH = "refresh"
SCOPE_TABLE_SESSION = "table_session"
SCOPE_STAFF_INVITE = "staff_invite"
SCOPE_STAFF = "staff"


# ---- Passwords & secrets --------------------------------------------------------
def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: Optional[str]) -> bool:
    if not hashed_password:
        return False
    try:
        return pwd_context.verify(plain_password, hashed_password)
    except Exception:
        return False


def hash_secret(value: str) -> str:
    """Hash a short secret (PIN) for storage."""
    return pwd_context.hash(str(value))


def verify_secret(value: str, hashed: Optional[str]) -> bool:
    return verify_password(str(value), hashed)


def generate_pin(length: int = 4) -> str:
    return "".join(secrets.choice("0123456789") for _ in range(length))


def generate_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


# ---- JWT ------------------------------------------------------------------------
def _now() -> datetime:
    return datetime.now(timezone.utc)


def create_access_token(data: Dict[str, Any], expires_delta: Optional[timedelta] = None) -> str:
    to_encode = dict(data)
    expire = _now() + (expires_delta or timedelta(minutes=settings.access_token_expire_minutes))
    to_encode.update({"exp": expire, "token_type": TOKEN_ACCESS})
    return jwt.encode(to_encode, settings.secret_key, algorithm=settings.algorithm)


def create_refresh_token(data: Dict[str, Any], expires_delta: Optional[timedelta] = None) -> str:
    to_encode = dict(data)
    expire = _now() + (expires_delta or timedelta(days=settings.refresh_token_expire_days))
    to_encode.update({"exp": expire, "token_type": TOKEN_REFRESH})
    return jwt.encode(to_encode, settings.secret_key, algorithm=settings.algorithm)


def decode_token(token: str) -> Dict[str, Any]:
    """Decode/verify a JWT. Raises jwt.PyJWTError on failure."""
    return jwt.decode(token, settings.secret_key, algorithms=[settings.algorithm])


def create_scoped_token(
    scope: str,
    subject: str,
    restaurant_id: Optional[str] = None,
    expires_delta: Optional[timedelta] = None,
    extra: Optional[Dict[str, Any]] = None,
) -> str:
    payload: Dict[str, Any] = {"sub": subject, "scope": scope, "token_type": scope}
    if restaurant_id:
        payload["restaurant_id"] = restaurant_id
    if extra:
        payload.update(extra)
    payload["exp"] = _now() + (expires_delta or timedelta(hours=settings.table_session_hours))
    return jwt.encode(payload, settings.secret_key, algorithm=settings.algorithm)


def decode_scoped_token(token: str, expected_scope: str) -> Dict[str, Any]:
    payload = decode_token(token)
    if payload.get("scope") != expected_scope:
        raise jwt.InvalidTokenError(f"Expected scope '{expected_scope}'")
    return payload


def create_table_session_token(
    table_id: str,
    restaurant_id: str,
    session_id: str,
    table_label: Optional[str] = None,
    expires_delta: Optional[timedelta] = None,
) -> str:
    return create_scoped_token(
        scope=SCOPE_TABLE_SESSION,
        subject=session_id,
        restaurant_id=restaurant_id,
        expires_delta=expires_delta,
        extra={"table_id": table_id, "session_id": session_id, "table_label": table_label},
    )


def create_staff_invite_token(employee_id: str, restaurant_id: str, email: str) -> str:
    return create_scoped_token(
        scope=SCOPE_STAFF_INVITE,
        subject=email,
        restaurant_id=restaurant_id,
        expires_delta=timedelta(hours=settings.staff_invite_expire_hours),
        extra={"employee_id": employee_id},
    )


# ---- HMAC signing for QR payloads ----------------------------------------------
def sign_payload(payload: str) -> str:
    return hmac.new(settings.secret_key.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()


def verify_signature(payload: str, signature: str) -> bool:
    if not signature:
        return False
    return hmac.compare_digest(sign_payload(payload), signature)
