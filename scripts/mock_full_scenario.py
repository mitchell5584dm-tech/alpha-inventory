import base64, hashlib, hmac, json, os
from datetime import datetime
from pathlib import Path
import requests

HOST = "localhost"
PORT = "8001"
BASE = os.getenv("API_BASE_URL", f"http://{HOST}:{PORT}/api/v1")
SQ_KEY = os.getenv("SQUARE_WEBHOOK_SIGNATURE_KEY", "testsecret").encode()
SQ_URL = os.getenv("SQUARE_WEBHOOK_URL", f"http://{HOST}:{PORT}/api/v1/webhooks/square/order-paid").encode()
CLIENT = "Melbourne Corner Diner (TWIN DEMO)"

def banner(t):
    print("\n" + "=" * 60 + f"\n  {t}\n" + "=" * 60)

def send_sq(oid, items):
    payload = json.dumps({
        "type": "payment.updated",
        "data": {"object": {"payment": {
            "status": "COMPLETED",
            "order_id": oid,
            "order_details": {"line_items": items}
        }}}
    }).encode("utf-8")
    sig = base64.b64encode(hmac.new(SQ_KEY, SQ_URL + payload, hashlib.sha256).digest()).decode("utf-8")
    r = requests.post(SQ_URL.decode("utf-8"), data=payload, headers={"x-square-hmacsha256-signature": sig, "Content-Type": "application/json"}, timeout=5)
    return r.status_code, r.json()

def main():
    if ":8000" in BASE and "twin-api" not in BASE:
        raise RuntimeError("ABORT: Refusing to reset production port 8000!")

    audit = {"environment": "digital_twin", "target": BASE, "client": CLIENT, "run_utc": datetime.utcnow().isoformat() + "Z", "events": []}

    banner(f"1. INITIALIZING ISOLATED TWIN CATALOG: {CLIENT}")
    requests.post(f"{BASE}/reset", timeout=5)
    catalog = [
        ("Chicken Breast", "lbs", 20, 7, "protein"),
        ("Romaine Lettuce", "heads", 10, 5, "produce"),
        ("Mozzarella Cheese", "lbs", 15, 14, "dairy"),
        ("Tomato Sauce", "oz", 60, 180, "dry"),
        ("Burger Buns", "each", 50, 5, "bakery"),
        ("Ground Beef", "lbs", 25, 3, "protein"),
        ("Olive Oil", "oz", 60, 365, "dry"),
        ("Fresh Basil", "oz", 8, 4, "produce"),
    ]
    ids = {}
    for name, unit, par, shelf, cat in catalog:
        res = requests.post(f"{BASE}/items", json={"name": name, "unit": unit, "par_level": par, "shelf_life_days": shelf, "category": cat}, timeout=5).json()
        ids[name] = res["id"]
        print(f"  [+] Added {name} ({unit}, par={par}) -> ID #{res['id']}")

    banner("2. BACK-DOOR VENDOR INVOICE INGESTION & PRICE-CREEP AUDIT")
    inv_payload = {
        "vendor_name": "Sysco Central Florida",
        "invoice_number": "INV-SYS-2026-8841",
        "lines": [
            {"item_name": "Mozzarella Cheese", "quantity": 40.0, "unit_cost": 3.36},
            {"item_name": "Ground Beef", "quantity": 30.0, "unit_cost": 4.42},
            {"item_name": "Chicken Breast", "quantity": 25.0, "unit_cost": 2.85},
            {"item_name": "Burger Buns", "quantity": 80.0, "unit_cost": 0.32},
            {"item_name": "Tomato Sauce", "quantity": 120.0, "unit_cost": 0.08},
            {"item_name": "Romaine Lettuce", "quantity": 18.0, "unit_cost": 1.40},
            {"item_name": "Olive Oil", "quantity": 96.0, "unit_cost": 0.24},
            {"item_name": "Fresh Basil", "quantity": 12.0, "unit_cost": 1.75},
        ],
    }
    inv_res = requests.post(f"{BASE}/invoices/ingest", json=inv_payload, timeout=5).json()
    audit["events"].append({"stage": "invoice_ingestion", "result": inv_res})
    print(f"  Invoice #{inv_res.get('invoice_number')}: {inv_res.get('batches_received')} FIFO batches received.")
    for a in inv_res.get("price_hike_alerts", []):
        print(f"  [!] PRICE CREEP FLAG: {a['item_name']} jumped ${a['baseline_cost']:.2f} -> ${a['billed_cost']:.2f} (+{a['hike_percent']}%, +${a['extra_invoice_cost']:.2f})")

    banner("3. NO-CONTACT SQUARE POS LUNCH RUSH (WEBHOOK DEDUCTIONS)")
    orders = [
        ("SQ-RUSH-101", [{"name": "16in Cheese Pizza", "quantity": "6"}, {"name": "Grilled Chicken Salad", "quantity": "3"}]),
        ("SQ-RUSH-102", [{"name": "Classic Smash Burger", "quantity": "14"}]),
        ("SQ-RUSH-103", [{"name": "16in Cheese Pizza", "quantity": "8"}, {"name": "Classic Smash Burger", "quantity": "6"}]),
    ]
    for oid, items in orders:
        code, resp = send_sq(oid, items)
        audit["events"].append({"stage": "pos_webhook", "order_id": oid, "http_code": code, "response": resp})
        print(f"  Order {oid} -> HTTP {code} | Deducted {len(resp.get('deductions', []))} lines")

    banner("4. WALK-IN PHYSICAL COUNT & SUB-4% VARIANCE CHECK")
    stock_map = {s["name"]: s["stock"] for s in requests.get(f"{BASE}/stock", timeout=5).json()}
    mozz_theo = stock_map["Mozzarella Cheese"]
    mozz_act = round(mozz_theo * 0.932, 2)
    c1 = requests.post(f"{BASE}/count", json={"item_id": ids["Mozzarella Cheese"], "actual_qty": mozz_act, "notes": "Heavy Friday/Saturday cheese pulls"}, timeout=5).json()
    print(f"  Mozzarella Cheese: theo={mozz_theo:.2f} | actual={mozz_act:.2f} | var={c1['variance_percent']}% | OK={c1['within_tolerance']}")

    beef_theo = stock_map["Ground Beef"]
    beef_act = round(beef_theo * 0.99, 2)
    c2 = requests.post(f"{BASE}/count", json={"item_id": ids["Ground Beef"], "actual_qty": beef_act, "notes": "Portioned patties on spec"}, timeout=5).json()
    print(f"  Ground Beef:       theo={beef_theo:.2f} | actual={beef_act:.2f} | var={c2['variance_percent']}% | OK={c2['within_tolerance']}")

    requests.post(f"{BASE}/alerts/generate", timeout=5)
    audit["events"].append({"stage": "physical_counts", "counts": [c1, c2]})
    audit["final_ledger_snapshot"] = requests.get(f"{BASE}/export", timeout=5).json()

    banner("5. PRESERVING FORENSIC LOGS, AUDIT PDF & ARCANA CUSTODY VAULT")
    log_dir = Path("twin_data/audit_logs")
    log_dir.mkdir(parents=True, exist_ok=True)
    ts_f = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
    log_path = log_dir / f"twin_audit_log_{ts_f}.json"
    log_bytes = json.dumps(audit, indent=2).encode("utf-8")
    log_path.write_bytes(log_bytes)
    print(f"  [OK] Preserved Questioned Event Log -> {log_path}")
    print(f"       Log SHA-256: {hashlib.sha256(log_bytes).hexdigest()}")

    desktop = os.path.expanduser("~/Desktop")
    pdf_r = requests.get(f"{BASE}/reports/pdf", params={"client_name": CLIENT}, timeout=10)
    pdf_out = os.path.join(desktop, "Twin_Demo_Audit.pdf")
    open(pdf_out, "wb").write(pdf_r.content)
    print(f"  [OK] Saved Twin Audit PDF ({len(pdf_r.content):,} bytes) -> {pdf_out}")

    arc_r = requests.get(f"{BASE}/reports/arcana", params={"client_name": CLIENT}, timeout=10)
    arc_out = os.path.join(desktop, "Twin_Demo_Vault.arcana.zip")
    open(arc_out, "wb").write(arc_r.content)
    print(f"  [OK] Saved Twin Arcana Vault ({len(arc_r.content):,} bytes) -> {arc_out}")

if __name__ == "__main__":
    main()
