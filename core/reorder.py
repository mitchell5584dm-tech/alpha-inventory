from datetime import datetime


def get_receiving_log(db, days=30):
    """What came off the truck - batch level receiving history."""
    with db.transaction() as conn:
        c = conn.cursor()
        c.execute("""SELECT b.id, b.item_id, i.name, i.unit, i.category,
            b.qty_received, b.qty_remaining, b.received_date, b.expiry_date,
            CASE
                WHEN b.expiry_date IS NOT NULL AND b.expiry_date < datetime('now') THEN 'EXPIRED'
                WHEN b.expiry_date IS NOT NULL AND julianday(b.expiry_date) - julianday('now') <= 7 THEN 'EXPIRING'
                ELSE 'FRESH'
            END as freshness
            FROM batches b JOIN items i ON b.item_id = i.id
            WHERE b.received_date >= datetime('now', ?)
            ORDER BY b.received_date DESC""", (f'-{days} days',))
        cols = [d[0] for d in c.description]
        return [dict(zip(cols, r)) for r in c.fetchall()]


def get_burn_history(db, days=30):
    """What was consumed - burn log for the period."""
    with db.transaction() as conn:
        c = conn.cursor()
        c.execute("""SELECT b.id, b.burn_uuid, b.item_id, i.name, i.unit,
            b.qty_burned, b.ticket_id, b.batch_id, b.timestamp, b.status
            FROM burns b JOIN items i ON b.item_id = i.id
            WHERE b.timestamp >= datetime('now', ?)
            ORDER BY b.timestamp DESC""", (f'-{days} days',))
        cols = [d[0] for d in c.description]
        return [dict(zip(cols, r)) for r in c.fetchall()]


def get_reorder_report(db):
    """The money report - what to order based on par levels, velocity, and current stock."""
    with db.transaction() as conn:
        c = conn.cursor()
        c.execute("""SELECT i.id, i.name, i.unit, i.category, i.stock,
            i.par_level, i.shelf_life_days,
            COALESCE(SUM(CASE WHEN b.timestamp >= datetime('now', '-7 days')
                THEN b.qty_burned ELSE 0 END), 0) as burned_7d,
            COALESCE(COUNT(CASE WHEN b.timestamp >= datetime('now', '-7 days')
                THEN 1 END), 0) as burn_count_7d,
            (SELECT MAX(received_date) FROM batches WHERE item_id = i.id) as last_received,
            (SELECT qty_received FROM batches WHERE item_id = i.id
                ORDER BY received_date DESC LIMIT 1) as last_received_qty
            FROM items i LEFT JOIN burns b ON i.id = b.item_id
            GROUP BY i.id, i.name, i.unit, i.category, i.stock,
            i.par_level, i.shelf_life_days
            ORDER BY CASE WHEN i.par_level > 0 AND i.stock <= i.par_level THEN 0 ELSE 1 END,
            i.name ASC""")
        cols = [d[0] for d in c.description]
        items = [dict(zip(cols, r)) for r in c.fetchall()]

    report = []
    for item in items:
        stock = item['stock'] or 0
        par = item['par_level'] or 0
        burned_7d = item['burned_7d'] or 0
        daily_velocity = burned_7d / 7 if burned_7d > 0 else 0
        days_of_stock = round(stock / daily_velocity, 1) if daily_velocity > 0 else None
        target_stock = par * 2
        reorder_qty = max(0, round(target_stock - stock, 2))
        needs_reorder = stock <= par and par > 0

        batch_summary = []
        with db.transaction() as conn:
            bc = conn.cursor()
            bc.execute("""SELECT id, qty_received, qty_remaining, received_date,
                expiry_date,
                CASE
                    WHEN expiry_date IS NOT NULL AND expiry_date < datetime('now') THEN 'EXPIRED'
                    WHEN expiry_date IS NOT NULL AND julianday(expiry_date) - julianday('now') <= 7 THEN 'EXPIRING'
                    ELSE 'FRESH'
                END as freshness
                FROM batches WHERE item_id = ? AND qty_remaining > 0
                ORDER BY received_date ASC""", (item['id'],))
            bcols = [d[0] for d in bc.description]
            batch_summary = [dict(zip(bcols, r)) for r in bc.fetchall()]

        report.append({
            "item_id": item['id'],
            "name": item['name'],
            "unit": item['unit'],
            "category": item['category'],
            "current_stock": stock,
            "par_level": par,
            "target_stock": target_stock,
            "needs_reorder": needs_reorder,
            "reorder_qty": reorder_qty,
            "burned_7d": burned_7d,
            "burn_count_7d": item['burn_count_7d'],
            "daily_velocity": round(daily_velocity, 2),
            "days_of_stock": days_of_stock,
            "last_received": item['last_received'],
            "last_received_qty": item['last_received_qty'],
            "active_batches": batch_summary
        })

    return report


def get_full_reorder_report(db):
    return {
        "report_date": datetime.now().isoformat(),
        "receiving_log": get_receiving_log(db, 30),
        "burn_history": get_burn_history(db, 30),
        "reorder_items": get_reorder_report(db)
    }
