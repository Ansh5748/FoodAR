"""Phase 4 reporting APIs: live dashboard badges, End-of-Day Z-report,
analytics (heatmap / peak hours / waiter metrics / turnover) and CSV exports.

PDF exports (POS receipt, batch table-QR tent cards) are rendered client-side
from these JSON payloads, keeping the stack 100% free/open-source.
"""

import logging
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response

from core.deps import assert_restaurant_access, get_db, require_permission
from core.permissions import VIEW_ANALYTICS
from services.report_service import (
    analytics_summary,
    floor_heatmap,
    heatmap_csv,
    peak_hours,
    peak_hours_csv,
    turnover_metrics,
    waiter_metrics,
    z_report,
    z_report_csv,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["reports"])


async def _restaurant(db: Any, principal: Dict[str, Any], restaurant_id: str) -> Dict[str, Any]:
    return await assert_restaurant_access(db, principal, restaurant_id)


# ---- live dashboard badges ------------------------------------------------------
@router.get("/api/v2/restaurants/{restaurant_id}/analytics/summary")
async def summary(
    restaurant_id: str,
    principal: Dict[str, Any] = Depends(require_permission(VIEW_ANALYTICS)),
    db: Any = Depends(get_db),
):
    restaurant = await _restaurant(db, principal, restaurant_id)
    return await analytics_summary(db, restaurant)


# ---- End-of-Day Z-report --------------------------------------------------------
@router.get("/api/v2/restaurants/{restaurant_id}/reports/z-report")
async def get_z_report(
    restaurant_id: str,
    business_date: Optional[str] = Query(default=None),
    principal: Dict[str, Any] = Depends(require_permission(VIEW_ANALYTICS)),
    db: Any = Depends(get_db),
):
    restaurant = await _restaurant(db, principal, restaurant_id)
    return await z_report(db, restaurant, business_date=business_date)


@router.get("/api/v2/restaurants/{restaurant_id}/reports/z-report.csv")
async def get_z_report_csv(
    restaurant_id: str,
    business_date: Optional[str] = Query(default=None),
    principal: Dict[str, Any] = Depends(require_permission(VIEW_ANALYTICS)),
    db: Any = Depends(get_db),
):
    restaurant = await _restaurant(db, principal, restaurant_id)
    report = await z_report(db, restaurant, business_date=business_date)
    body = z_report_csv(report)
    filename = f"z-report-{report['business_date']}.csv"
    return Response(
        content=body,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ---- 3D floor heatmap -----------------------------------------------------------
@router.get("/api/v2/restaurants/{restaurant_id}/analytics/heatmap")
async def get_heatmap(
    restaurant_id: str,
    days: int = Query(default=7, ge=1, le=90),
    principal: Dict[str, Any] = Depends(require_permission(VIEW_ANALYTICS)),
    db: Any = Depends(get_db),
):
    restaurant = await _restaurant(db, principal, restaurant_id)
    return await floor_heatmap(db, restaurant, days=days)


@router.get("/api/v2/restaurants/{restaurant_id}/analytics/heatmap.csv")
async def get_heatmap_csv(
    restaurant_id: str,
    days: int = Query(default=7, ge=1, le=90),
    principal: Dict[str, Any] = Depends(require_permission(VIEW_ANALYTICS)),
    db: Any = Depends(get_db),
):
    restaurant = await _restaurant(db, principal, restaurant_id)
    report = await floor_heatmap(db, restaurant, days=days)
    return Response(
        content=heatmap_csv(report),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="floor-heatmap-{days}d.csv"'},
    )


# ---- peak hours -----------------------------------------------------------------
@router.get("/api/v2/restaurants/{restaurant_id}/analytics/peak-hours")
async def get_peak_hours(
    restaurant_id: str,
    days: int = Query(default=7, ge=1, le=90),
    principal: Dict[str, Any] = Depends(require_permission(VIEW_ANALYTICS)),
    db: Any = Depends(get_db),
):
    restaurant = await _restaurant(db, principal, restaurant_id)
    return await peak_hours(db, restaurant, days=days)


@router.get("/api/v2/restaurants/{restaurant_id}/analytics/peak-hours.csv")
async def get_peak_hours_csv(
    restaurant_id: str,
    days: int = Query(default=7, ge=1, le=90),
    principal: Dict[str, Any] = Depends(require_permission(VIEW_ANALYTICS)),
    db: Any = Depends(get_db),
):
    restaurant = await _restaurant(db, principal, restaurant_id)
    report = await peak_hours(db, restaurant, days=days)
    return Response(
        content=peak_hours_csv(report),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="peak-hours-{days}d.csv"'},
    )


# ---- waiter response & turnover -------------------------------------------------
@router.get("/api/v2/restaurants/{restaurant_id}/analytics/waiter-metrics")
async def get_waiter_metrics(
    restaurant_id: str,
    days: int = Query(default=7, ge=1, le=90),
    principal: Dict[str, Any] = Depends(require_permission(VIEW_ANALYTICS)),
    db: Any = Depends(get_db),
):
    restaurant = await _restaurant(db, principal, restaurant_id)
    return await waiter_metrics(db, restaurant, days=days)


@router.get("/api/v2/restaurants/{restaurant_id}/analytics/turnover")
async def get_turnover(
    restaurant_id: str,
    days: int = Query(default=7, ge=1, le=90),
    principal: Dict[str, Any] = Depends(require_permission(VIEW_ANALYTICS)),
    db: Any = Depends(get_db),
):
    restaurant = await _restaurant(db, principal, restaurant_id)
    return await turnover_metrics(db, restaurant, days=days)
