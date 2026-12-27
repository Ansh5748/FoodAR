"""Lazy access to the shared Motor database.

`server.py` remains the single owner of the Mongo connection. During startup it
registers the live database here via `set_db(...)`, so the new v2 routers can use
the exact same connection without re-declaring or re-opening it.
"""

from typing import Any, Optional

_db: Optional[Any] = None


def set_db(database: Any) -> None:
    """Register the shared Motor database (called from server.py lifespan)."""
    global _db
    _db = database


def get_db() -> Any:
    """Return the shared database, raising if startup has not run yet."""
    if _db is None:
        raise RuntimeError("Database not initialised. core.db.set_db() must run during startup.")
    return _db


def db_available() -> bool:
    return _db is not None
