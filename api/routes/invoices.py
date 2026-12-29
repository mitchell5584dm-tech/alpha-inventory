import csv, io, json
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from core.engine import InventoryEngine
from api.deps import get_engine

router = APIRouter(prefix="/invoices", tags=["Vendor Invoices"])
PRICE_BOOK_PATH = Path(__file__).resolve().parent.parent.parent / "config" / "vendor_prices.json"

class InvoiceLine(BaseModel):
    item_name: str = Field(..., min_length=1)
    quantity: float = Field(..., gt=0)
    unit_cost: float = Field(..., ge=0)
    expiry_date: Optional[str] = None

class InvoicePayload(BaseModel):
    vendor_name: str = Field(default="Primary Distributor")
    invoice_number: str = Field(..., min_length=1)
    lines: List[InvoiceLine]

def load_price_book() -> dict:
    if not PRICE_BOOK_PATH.exists():
        return {}
    return json.loads(PRICE_BOOK_PATH.read_text(encoding="utf-8"))

def process_lines(vendor_name: str, invoice_number: str, lines: List[InvoiceLine], engine: InventoryEngine) -> dict:
    stock_report = engine.get_stock_report()
    item_lookup = {row["name"].strip().lower(): row for row in stock_report}
    price_book = load_price_book()
    received, price_alerts, skipped = [], [], []

    for line in lines:
        key = line.item_name.strip().lower()
        match = item_lookup.get(key)
        if not match:
            skipped.append({"item_name": line.item_name, "reason": "Not in catalog"})
            continue

        expiry = line.expiry_date or (datetime.now() + timedelta(days=int(match.get("shelf_life_days") or 7))).strftime("%Y-%m-%d")
        batch_id = engine.receive_batch(item_id=match["id"], quantity=line.quantity, expiry_date=expiry)

        baseline_cost = float(price_book.get(match["name"], {}).get("baseline_unit_cost", 0))
        hike_pct = 0.0
        flagged_hike = False
        if baseline_cost > 0 and line.unit_cost > baseline_cost:
            hike_pct = round(((line.unit_cost - baseline_cost) / baseline_cost) * 100, 2)
            if hike_pct > 3.0:
                flagged_hike = True
                price_alerts.append({
                    "item_name": match["name"],
                    "baseline_cost": baseline_cost,
                    "billed_cost": line.unit_cost,
                    "hike_percent": hike_pct,
                    "extra_invoice_cost": round((line.unit_cost - baseline_cost) * line.quantity, 2),
                })

        received.append({
            "batch_id": batch_id,
            "item_id": match["id"],
            "item_name": match["name"],
            "quantity": line.quantity,
            "unit": match.get("unit", ""),
            "unit_cost": line.unit_cost,
            "expiry_date": expiry,
            "price_hike_flagged": flagged_hike,
            "hike_percent": hike_pct,
        })

    return {
        "status": "processed",
        "vendor_name": vendor_name,
        "invoice_number": invoice_number,
        "batches_received": len(received),
        "price_hike_alerts": price_alerts,
        "received": received,
        "skipped": skipped,
    }

@router.post("/ingest")
async def ingest_invoice(payload: InvoicePayload, engine: InventoryEngine = Depends(get_engine)):
    return process_lines(payload.vendor_name, payload.invoice_number, payload.lines, engine)

@router.post("/upload-csv")
async def upload_invoice_csv(
    vendor_name: str = Form("Sysco Central FL"),
    invoice_number: str = Form("INV-CSV-001"),
    file: UploadFile = File(...),
    engine: InventoryEngine = Depends(get_engine),
):
    raw = (await file.read()).decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(raw))
    lines = [
        InvoiceLine(
            item_name=row["item_name"].strip(),
            quantity=float(row.get("quantity", 0)),
            unit_cost=float(row.get("unit_cost", 0)),
            expiry_date=(row.get("expiry_date") or "").strip() or None,
        )
        for row in reader if row.get("item_name")
    ]
    if not lines:
        raise HTTPException(status_code=400, detail="No valid invoice rows found in CSV")
    return process_lines(vendor_name, invoice_number, lines, engine)
