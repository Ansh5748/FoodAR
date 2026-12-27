"""Small, dependency-free helpers shared across v2 modules."""

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional

try:  # bson is always available via motor/pymongo
    from bson import ObjectId
except Exception:  # pragma: no cover
    ObjectId = None  # type: ignore


def utcnow() -> datetime:
    """Timezone-aware current UTC time."""
    return datetime.now(timezone.utc)


def ensure_utc(value: Any) -> Any:
    """Normalise a datetime to timezone-aware UTC.

    MongoDB/pymongo returns naive datetimes (they are stored as UTC), which
    cannot be compared with `utcnow()`. Non-datetime values pass through.
    """
    if not isinstance(value, datetime):
        return value
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def now_iso() -> str:
    return utcnow().isoformat()


def new_id() -> str:
    """Stable, URL-safe string identifier (matches existing `id` field style)."""
    return str(uuid.uuid4())


def to_object_id(value: Any):
    if ObjectId is None or value is None:
        return None
    try:
        return ObjectId(str(value))
    except Exception:
        return None


def serialize_doc(doc: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Make a Mongo document JSON friendly (stringify ObjectId, ISO UTC datetimes)."""
    if not doc:
        return doc
    out: Dict[str, Any] = {}
    for key, value in dict(doc).items():
        if key == "_id":
            out["_id"] = str(value)
        elif ObjectId is not None and isinstance(value, ObjectId):
            out[key] = str(value)
        elif isinstance(value, datetime):
            out[key] = ensure_utc(value).isoformat()
        else:
            out[key] = value
    return out


def serialize_docs(docs: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [serialize_doc(d) for d in docs if d is not None]


def as_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def as_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def round_money(value: Any) -> float:
    """Round to 2 decimals, the Indian rupee convention for GST amounts."""
    return round(as_float(value), 2)
