from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from core.engine import InventoryEngine
from api.deps import get_engine
import core.reorder as reorder
import csv
import io
from datetime import datetime

router = APIRouter()


@router.get("/reorder")
async def get_reorder_report(engine: InventoryEngine = Depends(get_engine)):
    return reorder.get_reorder_report(engine.db)


@router.get("/reorder/full")
async def get_full_report(engine: InventoryEngine = Depends(get_engine)):
    return reorder.get_full_reorder_report(engine.db)


@router.get("/reorder/receiving")
async def get_receiving(days: int = 30, engine: InventoryEngine = Depends(get_engine)):
    return reorder.get_receiving_log(engine.db, days)


@router.get("/reorder/burns")
async def get_burns(days: int = 30, engine: InventoryEngine = Depends(get_engine)):
    return reorder.get_burn_history(engine.db, days)


@router.get("/reorder/export/csv")
async def export_csv(engine: InventoryEngine = Depends(get_engine)):
    data = reorder.get_full_reorder_report(engine.db)
    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow(["RECEIVING & REORDER REPORT"])
    writer.writerow([f"Generated: {data['report_date'][:19]}"])
    writer.writerow([])

    writer.writerow(["SECTION 1: TRUCK RECEIVING LOG"])
    writer.writerow(["Item", "Qty Received", "Qty Remaining", "Received Date", "Expiry Date", "Status"])
    for b in data["receiving_log"]:
        writer.writerow([b["name"], b["qty_received"], b["qty_remaining"],
                        b["received_date"][:10], (b["expiry_date"] or "N/A")[:10], b["freshness"]])
    writer.writerow([])

    writer.writerow(["SECTION 2: BURN LOG"])
    writer.writerow(["Item", "Qty Burned", "Ticket", "Batch ID", "Timestamp"])
    for b in data["burn_history"]:
        writer.writerow([b["name"], b["qty_burned"], b["ticket_id"], b["batch_id"], b["timestamp"][:16]])
    writer.writerow([])

    writer.writerow(["SECTION 3: REORDER SHEET - ACTION NEEDED"])
    writer.writerow(["Item", "Current Stock", "Par Level", "Reorder Qty", "Daily Velocity", "Days of Stock", "Needs Reorder"])
    for i in data["reorder_items"]:
        writer.writerow([i["name"], i["current_stock"], i["par_level"], i["reorder_qty"],
                        i["daily_velocity"], i["days_of_stock"] if i["days_of_stock"] else "N/A",
                        "YES" if i["needs_reorder"] else "NO"])
    writer.writerow([])

    writer.writerow(["SECTION 4: FULL INVENTORY STATUS"])
    writer.writerow(["Item", "Stock", "Par", "Target", "7d Burns", "Vel/day", "Days Left", "Active Batches", "Reorder"])
    for i in data["reorder_items"]:
        writer.writerow([i["name"], i["current_stock"], i["par_level"], i["target_stock"],
                        i["burned_7d"], i["daily_velocity"],
                        i["days_of_stock"] if i["days_of_stock"] else "N/A",
                        len(i["active_batches"]), "REORDER" if i["needs_reorder"] else ""])
    writer.writerow([])

    writer.writerow(["SECTION 5: BATCH BREAKDOWN"])
    for i in data["reorder_items"]:
        if i["active_batches"]:
            writer.writerow([f"{i['name']} ({i['current_stock']} {i['unit']} total)"])
            writer.writerow(["Batch ID", "Qty Remaining", "Qty Received", "Received Date", "Expiry Date", "Status"])
            for b in i["active_batches"]:
                writer.writerow([b["id"], b["qty_remaining"], b["qty_received"],
                                b["received_date"][:10], (b["expiry_date"] or "N/A")[:10], b["freshness"]])
            writer.writerow([])

    output.seek(0)
    filename = f"reorder_report_{datetime.now().strftime('%Y%m%d_%H%M')}.csv"
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"})


@router.get("/reorder/export/pdf")
async def export_pdf(engine: InventoryEngine = Depends(get_engine)):
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import letter, landscape
        from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.lib.units import inch
    except ImportError:
        raise HTTPException(status_code=500, detail="reportlab not installed. Run: pip install reportlab")

    data = reorder.get_full_reorder_report(engine.db)
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=landscape(letter),
                          leftMargin=0.4*inch, rightMargin=0.4*inch,
                          topMargin=0.4*inch, bottomMargin=0.4*inch)
    styles = getSampleStyleSheet()
    elements = []

    elements.append(Paragraph("<b>Receiving &amp; Reorder Report</b>", styles['Title']))
    elements.append(Paragraph(f"Generated: {data['report_date'][:19]}", styles['Normal']))
    elements.append(Spacer(1, 12))

    # Section 1: Receiving Log
    elements.append(Paragraph("<b>Truck Receiving Log (Last 30 Days)</b>", styles['Heading2']))
    recv_data = [["Item", "Qty In", "Qty Left", "Received", "Expires", "Status"]]
    for b in data["receiving_log"]:
        recv_data.append([b["name"], f"{b['qty_received']:.1f}", f"{b['qty_remaining']:.1f}",
                         b["received_date"][:10], (b["expiry_date"] or "N/A")[:10], b["freshness"]])
    recv_table = Table(recv_data, colWidths=[1.5*inch, 0.8*inch, 0.8*inch, 1.0*inch, 1.0*inch, 1.0*inch])
    recv_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#2c3e50')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTSIZE', (0, 0), (-1, -1), 8),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f0f0f0')]),
    ]))
    elements.append(recv_table)
    elements.append(Spacer(1, 12))

    # Section 2: Reorder Sheet
    elements.append(Paragraph("<b>Reorder Sheet - Action Needed</b>", styles['Heading2']))
    reorder_data = [["Item", "Stock", "Par", "Order Qty", "Vel/day", "Days Stock", "Reorder"]]
    for i in data["reorder_items"]:
        days = str(i["days_of_stock"]) if i["days_of_stock"] else "N/A"
        reorder_data.append([i["name"], f"{i['current_stock']:.1f}", f"{i['par_level']:.1f}",
                            f"{i['reorder_qty']:.1f}", f"{i['daily_velocity']:.2f}", days,
                            "*** YES ***" if i["needs_reorder"] else ""])
    reorder_table = Table(reorder_data, colWidths=[1.5*inch, 0.8*inch, 0.6*inch, 0.9*inch, 0.8*inch, 0.8*inch, 1.0*inch])
    table_style = [
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#2c3e50')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTSIZE', (0, 0), (-1, -1), 8),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f0f0f0')]),
    ]
    for idx, i in enumerate(data["reorder_items"], 1):
        if i["needs_reorder"]:
            table_style.append(('BACKGROUND', (0, idx), (-1, idx), colors.HexColor('#ffe0e0')))
            table_style.append(('TEXTCOLOR', (6, idx), (6, idx), colors.red))
    reorder_table.setStyle(TableStyle(table_style))
    elements.append(reorder_table)
    elements.append(Spacer(1, 12))

    # Section 3: Full Inventory
    elements.append(Paragraph("<b>Full Inventory Status</b>", styles['Heading2']))
    inv_data = [["Item", "Stock", "Par", "Target", "7d Burns", "Vel/day", "Days Left", "Batches", "Reorder"]]
    for i in data["reorder_items"]:
        days = str(i["days_of_stock"]) if i["days_of_stock"] else "N/A"
        inv_data.append([i["name"], f"{i['current_stock']:.1f}", f"{i['par_level']:.1f}",
                        f"{i['target_stock']:.1f}", f"{i['burned_7d']:.1f}", f"{i['daily_velocity']:.2f}",
                        days, str(len(i["active_batches"])), "REORDER" if i["needs_reorder"] else ""])
    inv_table = Table(inv_data, colWidths=[1.3*inch, 0.7*inch, 0.5*inch, 0.7*inch, 0.8*inch, 0.7*inch, 0.7*inch, 0.7*inch, 0.9*inch])
    inv_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#2c3e50')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTSIZE', (0, 0), (-1, -1), 8),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f0f0f0')]),
    ]))
    elements.append(inv_table)
    elements.append(Spacer(1, 12))

    # Section 4: Batch Breakdown
    elements.append(Paragraph("<b>Batch Breakdown (Active Stock)</b>", styles['Heading2']))
    for i in data["reorder_items"]:
        if i["active_batches"]:
            elements.append(Paragraph(f"<b>{i['name']}</b> ({i['current_stock']:.1f} {i['unit']} total)", styles['Normal']))
            batch_data = [["Batch ID", "Qty Remaining", "Qty Received", "Received", "Expires", "Status"]]
            for b in i["active_batches"]:
                batch_data.append([str(b["id"]), f"{b['qty_remaining']:.1f}", f"{b['qty_received']:.1f}",
                                  b["received_date"][:10], (b["expiry_date"] or "N/A")[:10], b["freshness"]])
            batch_table = Table(batch_data, colWidths=[0.8*inch, 1.2*inch, 1.2*inch, 1.0*inch, 1.0*inch, 1.0*inch])
            batch_style = [
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#34495e')),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
                ('FONTSIZE', (0, 0), (-1, -1), 8),
                ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
                ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f0f0f0')]),
            ]
            for idx, b in enumerate(i["active_batches"], 1):
                if b["freshness"] == "EXPIRED":
                    batch_style.append(('TEXTCOLOR', (5, idx), (5, idx), colors.red))
                elif b["freshness"] == "EXPIRING":
                    batch_style.append(('TEXTCOLOR', (5, idx), (5, idx), colors.orange))
            batch_table.setStyle(TableStyle(batch_style))
            elements.append(batch_table)
            elements.append(Spacer(1, 8))

    doc.build(elements)
    buffer.seek(0)
    filename = f"reorder_report_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf"
    return StreamingResponse(
        iter([buffer.getvalue()]),
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={filename}"})
