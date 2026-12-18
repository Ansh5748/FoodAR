"""Central configuration for DishLook v2.

Values are read from the same `.env` used by `server.py` (all free / open-source,
no paid SaaS). Defaults are safe for local development.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

# backend/ directory (parent of this core/ package)
ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


def _float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


class Settings:
    """Immutable-ish runtime settings container."""

    def __init__(self) -> None:
        # Core / database
        self.mongo_url = os.environ.get("MONGO_URL", "")
        self.db_name = os.environ.get("DB_NAME", "test_database")

        # Auth (must stay aligned with server.py)
        self.secret_key = os.environ.get("SECRET_KEY", "your-secret-key-change-in-production")
        self.algorithm = "HS256"
        self.access_token_expire_minutes = _int("ACCESS_TOKEN_EXPIRE_MINUTES", 15)
        self.refresh_token_expire_days = _int("REFRESH_TOKEN_EXPIRE_DAYS", 7)
        self.frontend_url = os.environ.get("FRONTEND_URL", "http://localhost:3000")

        # Email (existing Gmail SMTP)
        self.email_host = os.environ.get("EMAIL_HOST", "smtp.gmail.com")
        self.email_port = _int("EMAIL_PORT", 587)
        self.email_username = os.environ.get("EMAIL_USERNAME")
        self.email_password = os.environ.get("EMAIL_PASSWORD")
        self.email_from_name = os.environ.get("EMAIL_FROM_NAME", "DishLook")
        self.email_from_address = os.environ.get("EMAIL_FROM_ADDRESS", self.email_username)

        # Booking / floor tunables
        self.reservation_hold_seconds = _int("RESERVATION_HOLD_SECONDS", 240)  # 4 minutes
        self.default_slot_duration_minutes = _int("DEFAULT_SLOT_DURATION_MINUTES", 60)
        self.default_slot_step_minutes = _int("DEFAULT_SLOT_STEP_MINUTES", 60)
        self.turnover_buffer_minutes = _int("TURNOVER_BUFFER_MINUTES", 0)
        self.default_open_time = os.environ.get("DEFAULT_OPEN_TIME", "10:00")
        self.default_close_time = os.environ.get("DEFAULT_CLOSE_TIME", "22:00")
        self.no_show_grace_minutes = _int("NO_SHOW_GRACE_MINUTES", 15)
        self.walkin_reserve_percent = _int("WALKIN_RESERVE_PERCENT", 20)
        self.table_session_hours = _int("TABLE_SESSION_HOURS", 4)

        # Service calls / escalation
        self.service_call_cooldown_seconds = _int("SERVICE_CALL_COOLDOWN_SECONDS", 60)
        self.escalation_seconds = _int("ESCALATION_SECONDS", 60)  # unacked -> manager/counter
        self.staff_invite_expire_hours = _int("STAFF_INVITE_EXPIRE_HOURS", 72)

        # Money / tax (India first)
        self.default_currency = os.environ.get("DEFAULT_CURRENCY", "INR")
        self.default_currency_symbol = os.environ.get("DEFAULT_CURRENCY_SYMBOL", "\u20b9")
        self.default_gst_rate = _float("DEFAULT_GST_RATE", 5.0)
        self.default_tax_label = os.environ.get("DEFAULT_TAX_LABEL", "GST")

        # Realtime
        self.ws_heartbeat_seconds = _int("WS_HEARTBEAT_SECONDS", 25)

    @property
    def email_configured(self) -> bool:
        return bool(self.email_host and self.email_username and self.email_password and self.email_from_address)


settings = Settings()
