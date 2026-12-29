import os
import json
import hmac
import hashlib
import base64
from pathlib import Path
from fastapi import APIRouter, Request, HTTPException, Header

# Adjust this import to match your exact module/function name inside core/
# e.g., from core.fifo import deduct_fifo_batch
# or:   from core.engine import consume_stock

router = APIRouter(prefix="/webhooks/square", tags=["POS Webhooks"])

RECIPE_CONFIG_PATH = Path(__file__).resolve().parent.parent / "config" / "pos_recipes.json"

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
    processed = []

    for item in line_items:
        item_name = item.get("name", "").strip()
        qty = float(item.get("quantity", 1))
        bom = recipes.get(item_name)
        if not bom:
            continue

        for sku, oz_per_item in bom.items():
            deduct_oz = round(oz_per_item * qty, 4)
            idempotency_key = f"sq_{order_id}_{sku}"

            # WIRE YOUR CORE FIFO ENGINE CALL HERE:
            # result = deduct_fifo_batch(
            #     sku=sku,
            #     quantity=deduct_oz,
            #     idempotency_key=idempotency_key,
            #     source="square_pos"
            # )

            processed.append({
                "sku": sku,
                "deduct_oz": deduct_oz,
                "idempotency_key": idempotency_key,
            })

    return {"status": "ok", "order_id": order_id, "deductions": processed}

