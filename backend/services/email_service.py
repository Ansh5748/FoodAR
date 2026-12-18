"""Transactional email via the existing Gmail SMTP setup (free / open-source).

Reuses the same credentials as `server.py` (`EMAIL_*` in .env) so no extra
account or paid service is needed.
"""

import logging
import smtplib
import ssl
from email.message import EmailMessage
from typing import Any, Dict, Optional

from starlette.concurrency import run_in_threadpool

from core.config import settings

logger = logging.getLogger(__name__)


def _send_sync(message: EmailMessage) -> None:
    context = ssl.create_default_context()
    with smtplib.SMTP(settings.email_host, settings.email_port) as server:
        server.starttls(context=context)
        server.login(settings.email_username, settings.email_password)
        server.send_message(message)


async def send_email(to: str, subject: str, html: str, text: Optional[str] = None) -> bool:
    """Send an HTML email. Returns True on success; never raises."""
    if not settings.email_configured:
        logger.error("Email configuration incomplete; skipping email to %s", to)
        return False
    if not to:
        return False

    message = EmailMessage()
    message["From"] = f"{settings.email_from_name} <{settings.email_from_address}>"
    message["To"] = to
    message["Subject"] = subject
    message.set_content(text or "Please view this email in an HTML capable client.")
    message.add_alternative(html, subtype="html")

    try:
        await run_in_threadpool(_send_sync, message)
        return True
    except Exception as exc:  # pragma: no cover - network dependent
        logger.error("Failed to send email to %s: %s", to, exc)
        return False


def _money(symbol: str, value: Any) -> str:
    try:
        return f"{symbol}{float(value):,.2f}"
    except (TypeError, ValueError):
        return f"{symbol}0.00"


def _shell(title: str, body: str) -> str:
    return f"""
    <!DOCTYPE html>
    <html>
    <body style="font-family: Arial, Helvetica, sans-serif; background:#FFF7ED; margin:0; padding:24px; color:#3f2d20;">
      <div style="max-width:560px;margin:0 auto;background:#ffffff;border-radius:14px;overflow:hidden;border:1px solid #fde4c8;">
        <div style="background:#EA580C;padding:20px 24px;color:#ffffff;">
          <h2 style="margin:0;font-size:20px;">{title}</h2>
        </div>
        <div style="padding:24px;font-size:15px;line-height:1.6;">{body}</div>
        <div style="padding:14px 24px;background:#FFF7ED;color:#8a6a52;font-size:12px;">
          Sent by {settings.email_from_name}
        </div>
      </div>
    </body>
    </html>
    """


def _format_slot(dt: Any, tz_offset_minutes: int) -> str:
    try:
        from datetime import datetime, timedelta, timezone

        if isinstance(dt, str):
            dt = datetime.fromisoformat(dt.replace("Z", "+00:00"))
        if isinstance(dt, datetime) and dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        local = dt.astimezone(timezone(timedelta(minutes=tz_offset_minutes)))
        return local.strftime("%a, %d %b %Y at %H:%M")
    except Exception:
        return str(dt)


def booking_confirmation_html(
    restaurant: Dict[str, Any],
    booking: Dict[str, Any],
    manage_url: str,
    cancel_url: str,
    tz_offset_minutes: int = 330,
) -> str:
    preorder = booking.get("preorder_items") or []
    preorder_html = ""
    if preorder:
        rows = "".join(
            f"<li>{item.get('quantity', 1)} &times; {item.get('name')}</li>" for item in preorder
        )
        preorder_html = f"<p><strong>Pre-ordered items</strong></p><ul>{rows}</ul>"

    extras = []
    if booking.get("occasion"):
        extras.append(f"Occasion: {booking['occasion']}")
    if booking.get("high_chair"):
        extras.append("High chair requested")
    if booking.get("allergy_notes"):
        extras.append(f"Allergies: {booking['allergy_notes']}")
    extras_html = f"<p>{' &middot; '.join(extras)}</p>" if extras else ""

    body = f"""
      <p>Hi {booking.get('guest_name') or 'there'},</p>
      <p>Your table at <strong>{restaurant.get('name', 'the restaurant')}</strong> is confirmed.</p>
      <p><strong>When:</strong> {_format_slot(booking.get('slot_start'), tz_offset_minutes)}<br/>
         <strong>Guests:</strong> {booking.get('party_size')}<br/>
         <strong>Reference:</strong> {str(booking.get('id', ''))[:8].upper()}</p>
      {extras_html}
      {preorder_html}
      <p style="margin-top:22px;">
        <a href="{manage_url}" style="background:#EA580C;color:#fff;padding:11px 18px;border-radius:8px;text-decoration:none;">Modify booking</a>
        &nbsp;
        <a href="{cancel_url}" style="color:#b45309;text-decoration:underline;">Cancel booking</a>
      </p>
      <p style="color:#8a6a52;font-size:13px;">Please arrive within {booking.get('grace_minutes', 15)} minutes of your slot; after that the table may be released.</p>
    """
    return _shell("Table reservation confirmed", body)


def booking_cancelled_html(restaurant: Dict[str, Any], booking: Dict[str, Any], tz_offset_minutes: int = 330) -> str:
    body = f"""
      <p>Hi {booking.get('guest_name') or 'there'},</p>
      <p>Your booking at <strong>{restaurant.get('name', 'the restaurant')}</strong> on
      {_format_slot(booking.get('slot_start'), tz_offset_minutes)} has been cancelled.</p>
      <p>We hope to see you another time.</p>
    """
    return _shell("Reservation cancelled", body)


async def send_booking_confirmation(
    restaurant: Dict[str, Any],
    booking: Dict[str, Any],
    manage_url: str,
    cancel_url: str,
    tz_offset_minutes: int = 330,
) -> bool:
    if not booking.get("guest_email"):
        return False
    return await send_email(
        booking["guest_email"],
        f"Your table at {restaurant.get('name', 'DishLook')} is confirmed",
        booking_confirmation_html(restaurant, booking, manage_url, cancel_url, tz_offset_minutes),
    )


async def send_booking_cancelled(
    restaurant: Dict[str, Any],
    booking: Dict[str, Any],
    tz_offset_minutes: int = 330,
) -> bool:
    if not booking.get("guest_email"):
        return False
    return await send_email(
        booking["guest_email"],
        f"Booking cancelled - {restaurant.get('name', 'DishLook')}",
        booking_cancelled_html(restaurant, booking, tz_offset_minutes),
    )
