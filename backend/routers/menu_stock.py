"""Live stock / 86 board APIs."""

import logging
from typing import Any, Dict

from fastapi import APIRouter, Depends

from core.deps import (
    assert_restaurant_access,
    get_db,
    require_any_permission,
)
from core.permissions import MANAGE_MENU, TOGGLE_STOCK, VIEW_ORDERS
from core.utils import utcnow
from core.ws_manager import emit
from models.order import MenuStockUpdate
from services.menu_service import menu_stock_list

logger = logging.getLogger(__name__)

router = APIRouter(tags=["menu-stock"])

STOCK_VIEW_PERMS = (VIEW_ORDERS, TOGGLE_STOCK, MANAGE_MENU)
STOCK_EDIT_PERMS = (TOGGLE_STOCK, MANAGE_MENU)


@router.get("/api/v2/restaurants/{restaurant_id}/menu-stock")
async def get_menu_stock(
    restaurant_id: str,
    principal: Dict[str, Any] = Depends(require_any_permission(*STOCK_VIEW_PERMS)),
    db: Any = Depends(get_db),
):
    await assert_restaurant_access(db, principal, restaurant_id)
    return await menu_stock_list(db, restaurant_id)


@router.post("/api/v2/restaurants/{restaurant_id}/menu-stock/{food_item_id}")
async def set_menu_stock(
    restaurant_id: str,
    food_item_id: str,
    payload: MenuStockUpdate,
    principal: Dict[str, Any] = Depends(require_any_permission(*STOCK_EDIT_PERMS)),
    db: Any = Depends(get_db),
):
    await assert_restaurant_access(db, principal, restaurant_id)
    await db.menu_stock.update_one(
        {"restaurant_id": restaurant_id, "food_item_id": food_item_id},
        {
            "$set": {
                "restaurant_id": restaurant_id,
                "food_item_id": food_item_id,
                "in_stock": bool(payload.in_stock),
                "note": payload.note,
                "updated_at": utcnow(),
                "updated_by": principal.get("name"),
            }
        },
        upsert=True,
    )
    await emit(
        restaurant_id,
        "menu.stock",
        {"food_item_id": food_item_id, "in_stock": bool(payload.in_stock)},
        channel="kds",
    )
    return {"food_item_id": food_item_id, "in_stock": bool(payload.in_stock), "note": payload.note}
