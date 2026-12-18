"""MongoDB index registry for DishLook v2 collections.

Kept separate from `server.py`'s `create_indexes()` so the existing function is
untouched. Called once from the lifespan hook (additive one-liner).
"""

import logging
from typing import Any

logger = logging.getLogger(__name__)


async def create_v2_indexes(db: Any) -> None:
    """Create indexes for all v2 collections. Never raises."""
    try:
        # 3D floors & tables
        await db.floors.create_index("id", unique=True)
        await db.floors.create_index("restaurant_id")

        await db.tables.create_index("id", unique=True)
        await db.tables.create_index("restaurant_id")
        await db.tables.create_index([("restaurant_id", 1), ("status", 1)])
        await db.tables.create_index([("restaurant_id", 1), ("zone", 1)])

        # Bookings (TTL reclaims only un-converted 4-minute holds)
        await db.bookings.create_index("id", unique=True)
        await db.bookings.create_index([("restaurant_id", 1), ("table_id", 1), ("slot_start", 1)])
        await db.bookings.create_index([("restaurant_id", 1), ("status", 1)])
        await db.bookings.create_index([("restaurant_id", 1), ("slot_start", 1)])
        await db.bookings.create_index("customer_email")
        await db.bookings.create_index("hold_expires_at", expireAfterSeconds=0)
        await db.bookings.create_index("status_token", sparse=True)
        # Atomic double-booking guard: only active bookings carry `reservation_key`
        # (<table_id>|<slot_start>); the sparse unique index rejects a second hold
        # for the same table+slot with a DuplicateKeyError.
        await db.bookings.create_index("reservation_key", unique=True, sparse=True)

        # Live waitlist
        await db.waitlist.create_index("id", unique=True)
        await db.waitlist.create_index([("restaurant_id", 1), ("status", 1)])
        await db.waitlist.create_index([("restaurant_id", 1), ("created_at", 1)])

        # Table-scoped QR sessions
        await db.table_sessions.create_index("id", unique=True)
        await db.table_sessions.create_index([("restaurant_id", 1), ("table_id", 1)])
        await db.table_sessions.create_index("token_hash")
        await db.table_sessions.create_index("status")
        await db.table_sessions.create_index("expires_at", expireAfterSeconds=0)

        # Orders
        await db.orders.create_index("id", unique=True)
        await db.orders.create_index([("restaurant_id", 1), ("status", 1)])
        await db.orders.create_index([("restaurant_id", 1), ("table_id", 1)])
        await db.orders.create_index("session_id")
        await db.orders.create_index([("restaurant_id", 1), ("created_at", -1)])

        # Service calls (Call Waiter / Request Bill)
        await db.service_calls.create_index("id", unique=True)
        await db.service_calls.create_index([("restaurant_id", 1), ("status", 1)])
        await db.service_calls.create_index([("restaurant_id", 1), ("table_id", 1)])
        await db.service_calls.create_index([("restaurant_id", 1), ("created_at", -1)])
        await db.service_calls.create_index("escalated")

        # Bills / POS
        await db.bills.create_index("id", unique=True)
        await db.bills.create_index([("restaurant_id", 1), ("created_at", -1)])
        await db.bills.create_index([("restaurant_id", 1), ("status", 1)])
        await db.bills.create_index("order_ids")

        # Employees / RBAC
        await db.employees.create_index("id", unique=True)
        await db.employees.create_index([("restaurant_id", 1), ("email", 1)], unique=True)
        await db.employees.create_index([("restaurant_id", 1), ("is_active", 1)])
        await db.employees.create_index("invite_token", sparse=True)
        await db.employees.create_index([("restaurant_id", 1), ("role", 1)])

        # Audit trail
        await db.audit_logs.create_index("id", unique=True)
        await db.audit_logs.create_index([("restaurant_id", 1), ("created_at", -1)])
        await db.audit_logs.create_index("action")

        # Guest CRM
        await db.guests.create_index("id", unique=True)
        await db.guests.create_index([("restaurant_id", 1), ("email", 1)], unique=True)
        await db.guests.create_index([("restaurant_id", 1), ("phone", 1)])
        await db.guests.create_index([("restaurant_id", 1), ("is_vip", 1)])

        # Live stock / 86 board
        await db.menu_stock.create_index("id", unique=True)
        await db.menu_stock.create_index([("restaurant_id", 1), ("food_item_id", 1)], unique=True)

        # Report numbering (Z-reports, receipts)
        await db.counters.create_index("id", unique=True)
        await db.counters.create_index([("restaurant_id", 1), ("kind", 1)], unique=True)

        # 3D scene manager: max 2 slots per restaurant (slot_1 / slot_2)
        await db.scenes.create_index("id", unique=True)
        await db.scenes.create_index([("restaurant_id", 1), ("slot", 1)], unique=True)
        await db.scenes.create_index([("restaurant_id", 1), ("active_for_guests", 1)])

        # End-of-day Z-reports
        await db.reports.create_index("id", unique=True)
        await db.reports.create_index([("restaurant_id", 1), ("business_date", -1)])
        await db.reports.create_index([("restaurant_id", 1), ("kind", 1)])

        # Shift handover notes
        await db.shift_notes.create_index("id", unique=True)
        await db.shift_notes.create_index([("restaurant_id", 1), ("created_at", -1)])

        logger.info("DishLook v2 database indexes created successfully")
    except Exception as exc:  # pragma: no cover
        logger.error("Error creating DishLook v2 indexes: %s", exc)
