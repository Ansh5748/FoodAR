"""Booking / reservation / waitlist models."""

from typing import List, Optional

from pydantic import BaseModel, Field

BOOKING_STATUSES = ["held", "confirmed", "seated", "completed", "cancelled", "no_show", "expired"]
WAITLIST_STATUSES = ["waiting", "notified", "seated", "cancelled", "expired"]

OCCASIONS = ["", "birthday", "anniversary", "date_night", "business", "family", "celebration", "other"]


class PreOrderItem(BaseModel):
    food_item_id: str
    name: str
    quantity: int = 1
    price: float = 0.0
    notes: Optional[str] = None


class BookingSettings(BaseModel):
    """Per-restaurant booking policy. All optional; missing values fall back to config defaults."""

    slot_duration_minutes: Optional[int] = None
    step_minutes: Optional[int] = None
    turnover_buffer_minutes: Optional[int] = None
    no_show_grace_minutes: Optional[int] = None
    walkin_reserve_percent: Optional[int] = None
    hold_seconds: Optional[int] = None
    min_party_size: Optional[int] = None
    max_party_size: Optional[int] = None
    open_time: Optional[str] = None   # "10:00"
    close_time: Optional[str] = None  # "22:00"
    last_seating_offset_minutes: Optional[int] = None
    auto_release_no_show: Optional[bool] = None
    accept_preorders: Optional[bool] = None
    accept_online_bookings: Optional[bool] = None
    tz_offset_minutes: Optional[int] = None  # 330 == Asia/Kolkata (IST)
    currency: Optional[str] = None
    currency_symbol: Optional[str] = None
    tax_label: Optional[str] = None
    tax_rate: Optional[float] = None
    confirmation_sender_name: Optional[str] = None
    # Convenience aliases matching Restaurant Profile / Edit Settings spec
    opening_time: Optional[str] = None
    closing_time: Optional[str] = None
    avg_booking_duration_mins: Optional[int] = None
    slot_step_mins: Optional[int] = None


class HoldRequest(BaseModel):
    party_size: int = 2
    slot_start: str  # ISO datetime (with offset preferred)
    zone: Optional[str] = None
    table_id: Optional[str] = None
    guest_name: Optional[str] = None


class BookingConfirm(BaseModel):
    token: str
    guest_name: str
    guest_email: str
    guest_phone: Optional[str] = None
    occasion: Optional[str] = None
    high_chair: bool = False
    allergy_notes: Optional[str] = None
    special_requests: Optional[str] = None
    preorder_items: List[PreOrderItem] = Field(default_factory=list)


class BookingModify(BaseModel):
    token: str
    slot_start: Optional[str] = None
    party_size: Optional[int] = None
    table_id: Optional[str] = None
    occasion: Optional[str] = None
    high_chair: Optional[bool] = None
    allergy_notes: Optional[str] = None
    special_requests: Optional[str] = None
    preorder_items: Optional[List[PreOrderItem]] = None


class BookingTokenRequest(BaseModel):
    token: str


class StaffBookingCreate(BaseModel):
    restaurant_id: str
    slot_start: str
    party_size: int = 2
    guest_name: str
    guest_email: Optional[str] = None
    guest_phone: Optional[str] = None
    table_id: Optional[str] = None
    zone: Optional[str] = None
    occasion: Optional[str] = None
    high_chair: bool = False
    allergy_notes: Optional[str] = None
    special_requests: Optional[str] = None


class BookingStatusUpdate(BaseModel):
    status: str
    reason: Optional[str] = None


class WaitlistJoin(BaseModel):
    guest_name: str
    guest_email: Optional[str] = None
    guest_phone: Optional[str] = None
    party_size: int = 2
    desired_time: Optional[str] = None
    notes: Optional[str] = None
