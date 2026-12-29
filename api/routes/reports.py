import io
import os
from datetime import datetime
import requests
from fastapi import APIRouter, Response
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle

router = APIRouter(prefix="/reports", tags=["Reports"])
API_BASE = os.getenv("API_BASE_URL", "http://localhost:8000/api/v1")

def safe_get(path, default):
    try:
        r = requests.get(f"{API_BASE}{path}", timeout=5)
        return r.json() if r.status_code < 400 else default
    except Exception:
        return default

@router.get("/pdf")
def generate_audit_pdf(client_name: str = "Brevard Kitchen Partner"):
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, rightMargin=36, leftMargin=36)
    st = getSampleStyleSheet()
    t_st = ParagraphStyle("T", parent=st["Heading1"], fontSize=15, spaceAfter=4)
    s_st = ParagraphStyle("S", parent=st["Normal"], fontSize=9, spaceAfter=12)
    h_st = ParagraphStyle("H", parent=st["Heading2"], fontSize=11, spaceBefore=8)

    now = datetime.now().strftime("%Y-%m-%d %I:%M %p")
    story = [
        Paragraph(f"Kitchen Margin &amp; Compliance Audit: {client_name}", t_st),
        Paragraph(f"Date: {now} | NRFSP Certified Food Safety Manager (Oct 2030)", s_st),
        Paragraph("1. Shrinkage &amp; Variance Audit (&gt;4.0% Flag Threshold)", h_st),
    ]

    v_rows = safe_get("/variance-history", [])
    flagged = [v for v in v_rows if abs(float(v.get("variance_percent", 0))) > 4.0]
    v_data = [["Item", "Theoretical", "Actual", "Variance %", "Status"]]
    for r in flagged[:12]:
        nm = str(r.get("item_name") or r.get("name") or r.get("item_id", "?"))
        th = f"{float(r.get('theoretical_qty', 0)):.2f}"
        ac = f"{float(r.get('actual_qty', 0)):.2f}"
        vp = f"{float(r.get('variance_percent', 0)):.2f}%"
        v_data.append([nm, th, ac, vp, "FLAGGED (>4%)"])
    if len(v_data) == 1:
        v_data.append(["All items within <= 4.0% tolerance", "-", "-", "0.00%", "PASS"])

    vt = Table(v_data, colWidths=[180, 80, 80, 80, 110])
    vt.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1B365D")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
    ]))
    story.extend([vt, Spacer(1, 8), Paragraph("2. Reorder &amp; Par-Level Guide", h_st)])

    rr = safe_get("/reorder", [])
    ri = rr.get("items", rr) if isinstance(rr, dict) else rr
    r_data = [["Ingredient", "Unit", "On Hand", "Par Level", "Order Qty"]]
    for i in (ri or [])[:15]:
        oq = float(i.get("order_qty", i.get("recommended_order", 0)))
        nm = str(i.get("name") or i.get("item_name") or "?")
        un = str(i.get("unit", ""))
        st_q = f"{float(i.get('current_stock', i.get('stock', 0))):.2f}"
        pr_q = f"{float(i.get('par_level', 0)):.2f}"
        r_data.append([nm, un, st_q, pr_q, f"{oq:.2f}" if oq > 0 else "OK"])
    if len(r_data) == 1:
        r_data.append(["No reorder items generated", "-", "-", "-", "-"])

    rt = Table(r_data, colWidths=[180, 60, 90, 90, 110])
    rt.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2B6CB0")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
    ]))
    story.extend([rt, Spacer(1, 8), Paragraph("3. Florida DBPR Checklist", h_st)])

    c_data = [
        ["Pass", "Critical Control Point (Florida DBPR)", "Notes"],
        ["[ ]", "Cold Holding: TCS foods <= 41 F; thermometers verified", ""],
        ["[ ]", "Hot Holding & Cooling: >= 135 F; 2-stage cooling active", ""],
        ["[ ]", "Date Marking & FIFO: 7-day labels on opened/prepped TCS", ""],
        ["[ ]", "Sanitizer Station: Quat/Chlorine PPM verified with strips", ""],
        ["[ ]", "Handwashing & Storage: Soap/towels stocked; raw below RTE", ""],
        ["[ ]", "Credentials: NRFSP/CFPM cert posted; illness log on file", ""],
    ]
    ct = Table(c_data, colWidths=[40, 310, 180])
    ct.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#276749")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
    ]))
    story.append(ct)
    doc.build(story)
    pdf = buf.getvalue()
    buf.close()
    hdrs = {"Content-Disposition": "attachment; filename=alpha_audit.pdf"}
    return Response(content=pdf, media_type="application/pdf", headers=hdrs)


import hashlib
import json
import zipfile
from pathlib import Path

@router.get("/arcana")
def export_arcana_vault(client_name: str = "Brevard Kitchen Partner"):
    ts = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
    ledger_data = safe_get("/export", {"items": [], "batches": [], "burns": [], "counts": []})
    ledger_bytes = json.dumps(ledger_data, indent=2).encode("utf-8")

    pdf_resp = generate_audit_pdf(client_name=client_name)
    pdf_bytes = pdf_resp.body

    recipe_path = Path(__file__).resolve().parent.parent.parent / "config" / "pos_recipes.json"
    recipe_bytes = recipe_path.read_bytes() if recipe_path.exists() else b"{}"

    def sha256_hex(b: bytes) -> str:
        return hashlib.sha256(b).hexdigest()

    manifest = {
        "vault_format": "arcana-custody-v1",
        "client_name": client_name,
        "generated_utc": ts,
        "auditor": "NRFSP Certified Food Safety Manager (Valid thru Oct 2030)",
        "artifacts": {
            "inventory_ledger.json": {"sha256": sha256_hex(ledger_bytes), "bytes": len(ledger_bytes)},
            "audit_compliance_report.pdf": {"sha256": sha256_hex(pdf_bytes), "bytes": len(pdf_bytes)},
            "pos_recipes.json": {"sha256": sha256_hex(recipe_bytes), "bytes": len(recipe_bytes)},
        },
    }
    manifest_bytes = json.dumps(manifest, indent=2).encode("utf-8")

    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("custody_manifest.json", manifest_bytes)
        zf.writestr("inventory_ledger.json", ledger_bytes)
        zf.writestr("audit_compliance_report.pdf", pdf_bytes)
        zf.writestr("pos_recipes.json", recipe_bytes)

    archive_bytes = zip_buf.getvalue()
    zip_buf.close()
    fname = f"{client_name.lower().replace(' ', '_')}_{ts}.arcana.zip"
    return Response(
        content=archive_bytes,
        media_type="application/zip",
        headers={"Content-Disposition": f"attachment; filename={fname}"},
    )
