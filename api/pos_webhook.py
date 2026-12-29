import os, json, hmac, hashlib, base64, requests, asyncio
from pathlib import Path
from fastapi import APIRouter, Request, HTTPException, Header

router = APIRouter(prefix="/webhooks/square", tags=["POS Webhooks"])
RECIPE_PATH = Path(__file__).resolve().parent.parent / "config" / "pos_recipes.json"
API_BASE = os.getenv("API_BASE_URL", "http://localhost:8000/api/v1")

def verify_sig(raw: bytes, sig: str) -> bool:
    k = os.getenv("SQUARE_WEBHOOK_SIGNATURE_KEY", "")
    u = os.getenv("SQUARE_WEBHOOK_URL", "")
    if not k or not u or not sig:
        return False
    expected = base64.b64encode(hmac.new(k.encode(), u.encode() + raw, hashlib.sha256).digest()).decode()
    return hmac.compare_digest(expected, sig)

@router.post("/order-paid")
async def square_order_paid(request: Request, x_square_hmacsha256_signature: str = Header(None)):
    raw = await request.body()
    if not verify_sig(raw, x_square_hmacsha256_signature):
        raise HTTPException(status_code=401, detail="Invalid Square signature")
    event = await request.json()
    if event.get("type") != "payment.updated":
        return {"status": "ignored"}
    payment = event.get("data", {}).get("object", {}).get("payment", {})
    if payment.get("status") != "COMPLETED":
        return {"status": "ignored"}
    order_id = payment.get("order_id")
    recipes = json.loads(RECIPE_PATH.read_text()) if RECIPE_PATH.exists() else {}
    items_resp = await asyncio.to_thread(requests.get, f"{API_BASE}/stock", timeout=5)
    id_map = {i["name"]: i["id"] for i in items_resp.json()}
    out = []
    for line in payment.get("order_details", {}).get("line_items", []):
        bom = recipes.get(line.get("name", "").strip())
        if not bom:
            continue
        qty = float(line.get("quantity", 1))
        for ing, unit_qty in bom.items():
            iid = id_map.get(ing)
            if not iid:
                continue
            burn_qty = round(unit_qty * qty, 4)
            tid = f"sq_{order_id}_{iid}"
            r = await asyncio.to_thread(requests.post, f"{API_BASE}/burn", json={"item_id": iid, "quantity": burn_qty, "ticket_id": tid, "burn_uuid": tid}, timeout=5)
            out.append({"ingredient": ing, "burned": burn_qty if r.ok else 0, "ticket_id": tid, "code": r.status_code})
    return {"status": "ok", "order_id": order_id, "deductions": out}
