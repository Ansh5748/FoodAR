"""Public menu assembly and live stock (86 board) helpers (Phase 3)."""

from typing import Any, Dict, List, Optional

from core.utils import as_float, serialize_docs


async def get_stock_map(db: Any, restaurant_id: str) -> Dict[str, Dict[str, Any]]:
    """food_item_id -> {in_stock, note} for a restaurant."""
    docs = await db.menu_stock.find({"restaurant_id": restaurant_id}).to_list(5000)
    return {
        doc["food_item_id"]: {"in_stock": doc.get("in_stock", True), "note": doc.get("note")}
        for doc in docs
        if doc.get("food_item_id")
    }


def _normalise_item(item: Dict[str, Any], stock: Dict[str, Any]) -> Dict[str, Any]:
    info = stock.get(item.get("id"), {})
    return {
        "id": item.get("id"),
        "name": item.get("name"),
        "description": item.get("description"),
        "price": as_float(item.get("price"), 0.0),
        "currency": item.get("currency") or "INR",
        "category": item.get("category"),
        "preview_type": item.get("preview_type"),
        "preview_url": item.get("preview_url"),
        "image_url": item.get("image_url"),
        "in_stock": info.get("in_stock", True),
        "stock_note": info.get("note"),
    }


async def public_menu(db: Any, restaurant_id: str) -> List[Dict[str, Any]]:
    """Menu items for guest ordering, merged with live stock state."""
    items = await db.food_items.find({"restaurant_id": restaurant_id}).to_list(2000)
    stock = await get_stock_map(db, restaurant_id)
    menu = [_normalise_item(item, stock) for item in items]
    menu.sort(key=lambda i: (i.get("category") or "", i.get("name") or ""))
    return menu


async def menu_stock_list(db: Any, restaurant_id: str) -> List[Dict[str, Any]]:
    """Full stock board (every menu item with its in_stock flag)."""
    menu = await public_menu(db, restaurant_id)
    return menu


def menu_index(menu: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    return {item["id"]: item for item in menu}
