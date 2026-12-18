"""Ordering, service-call, billing and stock models (Phase 3)."""

from typing import List, Optional

from pydantic import BaseModel, Field

# Order lifecycle (KDS flow): pending -> accepted -> preparing -> ready -> served -> completed
ORDER_STATUSES = ["pending", "accepted", "preparing", "ready", "served", "completed", "cancelled"]
KDS_STATUSES = ["pending", "accepted", "preparing", "ready"]
ORDER_CHANNELS = ["table_qr", "counter", "waiter", "phone", "online"]

PAYMENT_METHODS = ["cash", "card", "upi", "wallet", "other"]

SERVICE_CALL_TYPES = ["waiter", "bill", "water", "assistance"]
SERVICE_CALL_STATUSES = ["pending", "acknowledged", "resolved", "cancelled"]

SESSION_STATUSES = ["open", "billing", "closed"]


class CartLine(BaseModel):
    food_item_id: str
    name: Optional[str] = None
    quantity: int = 1
    price: Optional[float] = None
    notes: Optional[str] = None


class OrderCreate(BaseModel):
    lines: List[CartLine] = Field(default_factory=list)
    channel: str = "table_qr"
    notes: Optional[str] = None


class OrderStatusUpdate(BaseModel):
    status: str
    reason: Optional[str] = None


class VoidItemRequest(BaseModel):
    reason: Optional[str] = None


class ServiceCallCreate(BaseModel):
    type: str = "waiter"
    note: Optional[str] = None


class BillPayment(BaseModel):
    method: str = "cash"
    amount: float = 0.0
    txn_ref: Optional[str] = None


class BillCreate(BaseModel):
    table_id: str
    session_id: Optional[str] = None
    discount_percent: float = 0.0
    discount_amount: float = 0.0
    payments: List[BillPayment] = Field(default_factory=list)
    customer_name: Optional[str] = None
    customer_phone: Optional[str] = None
    notes: Optional[str] = None
    send_email: bool = False


class MenuStockUpdate(BaseModel):
    in_stock: bool = True
    note: Optional[str] = None


class SessionOpen(BaseModel):
    party_size: Optional[int] = None
