"""Phase 4 reporting: live dashboard badges, End-of-Day Z-report, analytics
heatmaps and CSV exports.

All figures are INR/GST-ready (per-restaurant `tax_rate` / `tax_label` / currency
symbol) and derived from the collections Phase 1-3 already write to (`bills`,
`orders`, `service_calls`, `tables`, `bookings`, `scenes`). Nothing here is paid
SaaS - CSV is produced in-process; PDF is rendered client-side from these JSON
payloads to stay 100% free/open-source.
"""

import csv
import io
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from core.utils import as_float, as_int, ensure_utc, round_money, utcnow

from .booking_service import merged_settings
from .order_service import ACTIVE_FOR_BILLING

logger = logging.getLogger(__name__)

OPEN_CALL_STATUSES = ("pending", "acknowledged")


# ---- date helpers ---------------------------------------------------------------
def _day_bounds(business_date: Optional[str], tz_offset_minutes: int) -> Tuple[datetime, datetime, str]:
    """UTC bounds for a restaurant-local calendar day plus the ISO date label."""
    tz = timezone(timedelta(minutes=tz_offset_minutes))
    if business_date:
        try:
            local_day = datetime.strptime(str(business_date)[:10], "%Y-%m-%d").replace(tzinfo=tz)
        except ValueError:
            local_day = utcnow().astimezone(tz)
    else:
        local_day = utcnow().astimezone(tz)
    start_local = datetime(local_day.year, local_day.month, local_day.day, tzinfo=tz)
    end_local = start_local + timedelta(days=1)
    return start_local.astimezone(timezone.utc), end_local.astimezone(timezone.utc), start_local.date().isoformat()


def _window(days: int, tz_offset_minutes: int) -> datetime:
    return utcnow() - timedelta(days=max(1, as_int(days, 1)))


# ---- live dashboard badges ------------------------------------------------------
async def analytics_summary(db: Any, restaurant: Dict[str, Any]) -> Dict[str, Any]:
    settings = merged_settings(restaurant)
    rid = restaurant["id"]
    day_start, day_end, business_date = _day_bounds(None, settings["tz_offset_minutes"])

    open_tables = await db.tables.count_documents(
        {"restaurant_id": rid, "status": {"$in": ["occupied", "reserved", "held", "cleaning"]}}
    )
    total_tables = await db.tables.count_documents({"restaurant_id": rid})
    active_orders = await db.orders.count_documents(
        {"restaurant_id": rid, "status": {"$in": list(ACTIVE_FOR_BILLING)}}
    )
    pending_calls = await db.service_calls.count_documents(
        {"restaurant_id": rid, "status": {"$in": list(OPEN_CALL_STATUSES)}}
    )
    bookings_today = await db.bookings.count_documents(
        {"restaurant_id": rid, "slot_start": {"$gte": day_start, "$lt": day_end}, "status": {"$in": ["confirmed", "seated"]}}
    )

    today_bills = await db.bills.find(
        {"restaurant_id": rid, "closed_at": {"$gte": day_start, "$lt": day_end}}
    ).to_list(5000)
    today_revenue = round_money(sum(as_float(b.get("total"), 0.0) for b in today_bills))

    active_scene = await db.scenes.find_one({"restaurant_id": rid, "active_for_guests": True})

    return {
        "restaurant_id": rid,
        "business_date": business_date,
        "open_tables": open_tables,
        "total_tables": total_tables,
        "active_orders": active_orders,
        "pending_calls": pending_calls,
        "bookings_today": bookings_today,
        "today_revenue": today_revenue,
        "today_bill_count": len(today_bills),
        "currency_symbol": settings["currency_symbol"],
        "active_scene_slot": active_scene.get("slot") if active_scene else None,
    }


# ---- End-of-Day Z-report --------------------------------------------------------
async def z_report(db: Any, restaurant: Dict[str, Any], *, business_date: Optional[str] = None) -> Dict[str, Any]:
    settings = merged_settings(restaurant)
    rid = restaurant["id"]
    day_start, day_end, label = _day_bounds(business_date, settings["tz_offset_minutes"])

    bills = await db.bills.find(
        {"restaurant_id": rid, "closed_at": {"$gte": day_start, "$lt": day_end}}
    ).to_list(10000)

    gross_sales = round_money(sum(as_float(b.get("total"), 0.0) for b in bills))
    net_sales = round_money(sum(as_float(b.get("taxable_amount"), 0.0) for b in bills))
    tax_collected = round_money(sum(as_float(b.get("tax_amount"), 0.0) for b in bills))
    discounts = round_money(sum(as_float(b.get("discount_amount"), 0.0) for b in bills))
    subtotal = round_money(sum(as_float(b.get("subtotal"), 0.0) for b in bills))

    by_method: Dict[str, float] = {}
    for bill in bills:
        for payment in bill.get("payments") or []:
            method = payment.get("method", "other")
            by_method[method] = round_money(by_method.get(method, 0.0) + as_float(payment.get("amount"), 0.0))

    # Voids: order lines flagged voided, within the business day.
    orders = await db.orders.find(
        {"restaurant_id": rid, "created_at": {"$gte": day_start, "$lt": day_end}}
    ).to_list(20000)
    void_count = 0
    void_amount = 0.0
    covers = 0
    for order in orders:
        covers += as_int(order.get("party_size"), 0) or 0
        for line in order.get("lines") or []:
            if line.get("voided"):
                void_count += 1
                void_amount += as_float(line.get("price"), 0.0) * as_int(line.get("quantity"), 0)
    void_amount = round_money(void_amount)

    seated_bookings = await db.bookings.count_documents(
        {"restaurant_id": rid, "slot_start": {"$gte": day_start, "$lt": day_end}, "status": "seated"}
    )

    return {
        "restaurant_id": rid,
        "restaurant_name": restaurant.get("name"),
        "kind": "z_report",
        "business_date": label,
        "generated_at": utcnow().isoformat(),
        "currency": settings["currency"],
        "currency_symbol": settings["currency_symbol"],
        "tax_label": settings["tax_label"],
        "tax_rate": settings["tax_rate"],
        "bill_count": len(bills),
        "covers": covers,
        "seated_bookings": seated_bookings,
        "subtotal": subtotal,
        "gross_sales": gross_sales,
        "net_sales": net_sales,
        "discounts": discounts,
        "tax_collected": tax_collected,
        "voids": {"count": void_count, "amount": void_amount},
        "by_method": by_method,
        "average_bill": round_money(gross_sales / len(bills)) if bills else 0.0,
    }


# ---- analytics: heatmap / peak hours / waiter metrics / turnover -----------------
async def floor_heatmap(db: Any, restaurant: Dict[str, Any], *, days: int = 7) -> Dict[str, Any]:
    settings = merged_settings(restaurant)
    rid = restaurant["id"]
    since = _window(days, settings["tz_offset_minutes"])
    tables = await db.tables.find({"restaurant_id": rid}).to_list(2000)
    bills = await db.bills.find({"restaurant_id": rid, "closed_at": {"$gte": since}}).to_list(20000)

    revenue: Dict[str, float] = {}
    dwell: Dict[str, float] = {}
    visits: Dict[str, int] = {}
    for bill in bills:
        table_id = bill.get("table_id")
        if not table_id:
            continue
        revenue[table_id] = round_money(revenue.get(table_id, 0.0) + as_float(bill.get("total"), 0.0))
        dwell[table_id] = round(dwell.get(table_id, 0.0) + as_float(bill.get("dwell_minutes"), 0.0), 1)
        visits[table_id] = visits.get(table_id, 0) + 1

    cells = []
    max_rev = max(revenue.values()) if revenue else 0.0
    for table in tables:
        tid = table["id"]
        rev = round_money(revenue.get(tid, 0.0))
        d_min = round(dwell.get(tid, 0.0), 1)
        cells.append(
            {
                "table_id": tid,
                "label": table.get("label"),
                "zone": table.get("zone"),
                "position": table.get("position"),
                "revenue": rev,
                "dwell_minutes": d_min,
                "visits": visits.get(tid, 0),
                "avg_dwell_minutes": round(d_min / visits[tid], 1) if visits.get(tid) else 0.0,
                "intensity": round(rev / max_rev, 3) if max_rev else 0.0,
            }
        )
    return {
        "restaurant_id": rid,
        "days": days,
        "currency_symbol": settings["currency_symbol"],
        "max_revenue": round_money(max_rev),
        "cells": cells,
    }


async def peak_hours(db: Any, restaurant: Dict[str, Any], *, days: int = 7) -> Dict[str, Any]:
    settings = merged_settings(restaurant)
    rid = restaurant["id"]
    since = _window(days, settings["tz_offset_minutes"])
    tz = timezone(timedelta(minutes=settings["tz_offset_minutes"]))

    orders = await db.orders.find({"restaurant_id": rid, "created_at": {"$gte": since}}).to_list(50000)
    buckets: Dict[str, Dict[str, float]] = {f"{h:02d}": {"orders": 0, "revenue": 0.0} for h in range(24)}
    for order in orders:
        created = ensure_utc(order.get("created_at"))
        if not created:
            continue
        hour = created.astimezone(tz).strftime("%H")
        buckets[hour]["orders"] += 1
        line_total = sum(as_float(ln.get("price"), 0.0) * as_int(ln.get("quantity"), 0) for ln in (order.get("lines") or []) if not ln.get("voided"))
        buckets[hour]["revenue"] = round_money(buckets[hour]["revenue"] + line_total)

    peak = max(buckets.items(), key=lambda kv: kv[1]["orders"], default=("00", {"orders": 0}))[0]
    return {
        "restaurant_id": rid,
        "days": days,
        "currency_symbol": settings["currency_symbol"],
        "peak_hour": peak,
        "hours": [{"hour": h, **v} for h, v in sorted(buckets.items())],
    }


async def waiter_metrics(db: Any, restaurant: Dict[str, Any], *, days: int = 7) -> Dict[str, Any]:
    settings = merged_settings(restaurant)
    rid = restaurant["id"]
    since = _window(days, settings["tz_offset_minutes"])
    calls = await db.service_calls.find({"restaurant_id": rid, "created_at": {"$gte": since}}).to_list(20000)

    ack_times: List[float] = []
    resolve_times: List[float] = []
    escalated = 0
    by_type: Dict[str, int] = {}
    for call in calls:
        by_type[call.get("type", "other")] = by_type.get(call.get("type", "other"), 0) + 1
        if call.get("escalated"):
            escalated += 1
        created = ensure_utc(call.get("created_at"))
        ack = ensure_utc(call.get("ack_at"))
        resolved = ensure_utc(call.get("resolved_at"))
        if created and ack:
            ack_times.append((ack - created).total_seconds())
        if created and resolved:
            resolve_times.append((resolved - created).total_seconds())

    def _avg(values: List[float]) -> float:
        return round(sum(values) / len(values), 1) if values else 0.0

    return {
        "restaurant_id": rid,
        "days": days,
        "call_count": len(calls),
        "escalated_count": escalated,
        "avg_ack_seconds": _avg(ack_times),
        "avg_resolve_seconds": _avg(resolve_times),
        "slowest_ack_seconds": round(max(ack_times), 1) if ack_times else 0.0,
        "by_type": by_type,
    }


async def turnover_metrics(db: Any, restaurant: Dict[str, Any], *, days: int = 7) -> Dict[str, Any]:
    settings = merged_settings(restaurant)
    rid = restaurant["id"]
    since = _window(days, settings["tz_offset_minutes"])
    bills = await db.bills.find({"restaurant_id": rid, "closed_at": {"$gte": since}}).to_list(20000)
    total_tables = max(1, await db.tables.count_documents({"restaurant_id": rid}))
    day_count = max(1, as_int(days, 7))
    seated = await db.bookings.count_documents({"restaurant_id": rid, "status": "seated", "slot_start": {"$gte": since}})
    no_shows = await db.bookings.count_documents({"restaurant_id": rid, "status": "no_show", "slot_start": {"$gte": since}})
    return {
        "restaurant_id": rid,
        "days": days,
        "total_tables": total_tables,
        "seatings": len(bills),
        "turnover_per_table_per_day": round(len(bills) / total_tables / day_count, 2),
        "avg_dwell_minutes": round(
            sum(as_float(b.get("dwell_minutes"), 0.0) for b in bills) / len(bills), 1
        ) if bills else 0.0,
        "seated_bookings": seated,
        "no_shows": no_shows,
        "no_show_rate": round(no_shows / (seated + no_shows) * 100, 1) if (seated + no_shows) else 0.0,
    }


# ---- CSV export -----------------------------------------------------------------
def to_csv(headers: List[str], rows: List[List[Any]]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(headers)
    for row in rows:
        writer.writerow(row)
    return buffer.getvalue()


def z_report_csv(report: Dict[str, Any]) -> str:
    rows: List[List[Any]] = [
        ["Business Date", report["business_date"]],
        ["Restaurant", report.get("restaurant_name") or report["restaurant_id"]],
        ["Bills", report["bill_count"]],
        ["Covers", report["covers"]],
        ["Subtotal", report["subtotal"]],
        ["Discounts", report["discounts"]],
        ["Net Sales", report["net_sales"]],
        [f"{report.get('tax_label', 'GST')} ({report.get('tax_rate', 0)}%)", report["tax_collected"]],
        ["Gross Sales", report["gross_sales"]],
        ["Average Bill", report["average_bill"]],
        ["Voids Count", report["voids"]["count"]],
        ["Voids Amount", report["voids"]["amount"]],
        [],
        ["Payment Mode", "Amount"],
    ]
    for method, amount in sorted((report.get("by_method") or {}).items()):
        rows.append([method.upper(), amount])
    return to_csv(["Metric", "Value"], rows)


def heatmap_csv(report: Dict[str, Any]) -> str:
    rows = [
        [c["label"], c["zone"], c["revenue"], c["visits"], c["dwell_minutes"], c["avg_dwell_minutes"]]
        for c in report["cells"]
    ]
    return to_csv(["Table", "Zone", "Revenue", "Visits", "Dwell (min)", "Avg Dwell (min)"], rows)


def peak_hours_csv(report: Dict[str, Any]) -> str:
    rows = [[h["hour"], h["orders"], h["revenue"]] for h in report["hours"]]
    return to_csv(["Hour", "Orders", "Revenue"], rows)
