import os
import json
import hmac
import hashlib
import base64
from pathlib import Path
import requests
from fastapi import APIRouter, Request, HTTPException, Header

router = APIRouter(prefix="/webhooks/square", tags=["POS Webhooks"])

RECIPE_CONFIG_PATH = Path(__file__).resolve().parent.parent / "config" / "pos_recipes.json"
API_BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8000/api/v1")


def load_recipes() -> dict:
    if not RECIPE_CONFIG_PATH.exists():
        return {}
    with open(RECIPE_CONFIG_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def verify_square_signature(raw_body: bytes, signature: str) -> bool:
    sig_key = os.getenv("SQUARE_WEBHOOK_SIGNATURE_KEY", "")
    notification_url = os.getenv("SQUARE_WEBHOOK_URL", "")
    if not sig_key or not notification_url or not signature:
        return False

    payload = notification_url.encode("utf-8") + raw_body
    digest = hmac.new(sig_key.encode("utf-8"), payload, hashlib.sha256).digest()
    expected = base64.b64encode(digest).decode("utf-8")
    return hmac.compare_digest(expected, signature)


@router.post("/order-paid")
async def square_order_paid(
    request: Request,
    x_square_hmacsha256_signature: str = Header(None),
):
    raw_body = await request.body()
    if not verify_square_signature(raw_body, x_square_hmacsha256_signature):
        raise HTTPException(status_code=401, detail="Invalid Square signature")

    event = await request.json()
    if event.get("type") != "payment.updated":
        return {"status": "ignored", "reason": "unhandled_event_type"}

    payment = event.get("data", {}).get("object", {}).get("payment", {})
    if payment.get("status") != "COMPLETED":
        return {"status": "ignored", "reason": "payment_not_completed"}

    order_id = payment.get("order_id")
    line_items = payment.get("order_details", {}).get("line_items", [])
    recipes = load_recipes()

    # Fetch current item name -> item_id map from alpha-inventory
    items_resp = requests.get(f"{API_BASE_URL}/items", timeout=5)
    if items_resp.status_code >= 400:
        raise HTTPException(status_code=502, detail="Failed to fetch inventory items")
    item_id_map = {item["name"]: item["id"] for item in items_resp.json()}

    processed = []
    for line in line_items:
        menu_item = line.get("name", "").strip()
        qty = float(line.get("quantity", 1))
        bom = recipes.get(menu_item)
        if not bom:
            continue

        for ingredient_name, unit_qty in bom.items():
            item_id = item_id_map.get(ingredient_name)
            if not item_id:
                continue

            burn_qty = round(unit_qty * qty, 4)
            ticket_id = f"sq_{order_id}_{item_id}"

            burn_resp = requests.post(
                f"{API_BASE_URL}/burn",
                json={
                    "item_id": item_id,
                    "quantity": burn_qty,
                    "ticket_id": ticket_id,
                },
                timeout=5,
            )

            processed.append({
                "ingredient": ingredient_name,
                "item_id": item_id,
                "burned": burn_qty,
                "ticket_id": ticket_id,
                "status_code": burn_resp.status_code,
            })

    return {"status": "ok", "order_id": order_id, "deductions": processed}
