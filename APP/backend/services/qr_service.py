"""Table QR generation (batch printable sheet) - free, offline QR rendering."""

import base64
import io
from typing import Any, Dict, List, Optional

import qrcode

from core.config import settings


def qr_data_url(payload: str) -> str:
    qr = qrcode.QRCode(version=1, box_size=10, border=3)
    qr.add_data(payload)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()


def table_public_url(table_id: str) -> str:
    """Guest-facing URL encoded in the table QR (table-scoped session entry)."""
    base = (settings.frontend_url or "").rstrip("/")
    return f"{base}/table/{table_id}"


async def build_table_qr_sheet(
    db: Any,
    restaurant: Dict[str, Any],
    floor_id: Optional[str] = None,
) -> Dict[str, Any]:
    query: Dict[str, Any] = {"restaurant_id": restaurant["id"]}
    if floor_id:
        query["floor_id"] = floor_id

    tables: List[Dict[str, Any]] = await db.tables.find(query).sort("label", 1).to_list(500)
    items = []
    for table in tables:
        url = table_public_url(table["id"])
        items.append(
            {
                "table_id": table["id"],
                "label": table.get("label"),
                "zone": table.get("zone"),
                "floor_id": table.get("floor_id"),
                "max_seats": table.get("max_seats"),
                "url": url,
                "qr_image": qr_data_url(url),
            }
        )

    return {
        "restaurant_id": restaurant["id"],
        "restaurant_name": restaurant.get("name"),
        "generated_count": len(items),
        "tables": items,
    }
