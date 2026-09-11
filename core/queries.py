from typing import List, Dict, Optional


def create_alerts_table(db):
    with db.transaction() as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS alerts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            alert_type TEXT NOT NULL,
            item_id INTEGER,
            batch_id INTEGER,
            message TEXT NOT NULL,
            severity TEXT DEFAULT 'info',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            resolved_at TEXT,
            FOREIGN KEY (item_id) REFERENCES items(id),
            FOREIGN KEY (batch_id) REFERENCES batches(id))""")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_alerts_type ON alerts(alert_type)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_alerts_resolved ON alerts(resolved_at)")


def _alert_exists(conn, alert_type, item_id=None, batch_id=None):
    c = conn.cursor()
    if item_id and batch_id:
        c.execute("SELECT 1 FROM alerts WHERE alert_type=? AND item_id=? AND batch_id=? AND resolved_at IS NULL",
                  (alert_type, item_id, batch_id))
    elif item_id:
        c.execute("SELECT 1 FROM alerts WHERE alert_type=? AND item_id=? AND resolved_at IS NULL",
                  (alert_type, item_id))
    elif batch_id:
        c.execute("SELECT 1 FROM alerts WHERE alert_type=? AND batch_id=? AND resolved_at IS NULL",
                  (alert_type, batch_id))
    else:
        return False
    return c.fetchone() is not None


def get_expiring_batches(db, days=7):
    with db.transaction() as conn:
        c = conn.cursor()
        c.execute("""SELECT b.id, b.item_id, i.name, b.qty_remaining, b.expiry_date,
            CAST(julianday(b.expiry_date) - julianday('now') AS INTEGER) as days_until_expiry
            FROM batches b JOIN items i ON b.item_id = i.id
            WHERE b.qty_remaining > 0 AND b.expiry_date IS NOT NULL
            AND julianday(b.expiry_date) - julianday('now') <= ?
            AND julianday(b.expiry_date) - julianday('now') > 0
            ORDER BY days_until_expiry ASC""", (days,))
        cols = [d[0] for d in c.description]
        return [dict(zip(cols, r)) for r in c.fetchall()]


def get_expired_batches(db):
    with db.transaction() as conn:
        c = conn.cursor()
        c.execute("""SELECT b.id, b.item_id, i.name, b.qty_remaining, b.expiry_date
            FROM batches b JOIN items i ON b.item_id = i.id
            WHERE b.qty_remaining > 0 AND b.expiry_date IS NOT NULL
            AND b.expiry_date < datetime('now')
            ORDER BY b.expiry_date ASC""")
        cols = [d[0] for d in c.description]
        return [dict(zip(cols, r)) for r in c.fetchall()]


def get_low_stock_items(db):
    with db.transaction() as conn:
        c = conn.cursor()
        c.execute("""SELECT id, name, unit, stock, par_level
            FROM items WHERE stock <= par_level AND par_level > 0
            ORDER BY (par_level - stock) DESC""")
        cols = [d[0] for d in c.description]
        return [dict(zip(cols, r)) for r in c.fetchall()]


def get_count_reminders(db, days_threshold=7):
    with db.transaction() as conn:
        c = conn.cursor()
        c.execute("""SELECT i.id, i.name, i.stock, i.par_level, i.unit,
            MAX(c.timestamp) as last_count,
            CAST(julianday('now') - julianday(MAX(c.timestamp)) AS INTEGER) as days_since_count
            FROM items i LEFT JOIN counts c ON i.id = c.item_id
            GROUP BY i.id, i.name, i.stock, i.par_level, i.unit
            HAVING days_since_count IS NULL OR days_since_count >= ?
            ORDER BY CASE WHEN days_since_count IS NULL THEN 1 ELSE 0 END DESC,
                     days_since_count DESC""", (days_threshold,))
        cols = [d[0] for d in c.description]
        return [dict(zip(cols, r)) for r in c.fetchall()]


def _resolve_stale_alerts(conn):
    c = conn.cursor()
    c.execute("""UPDATE alerts SET resolved_at = datetime('now')
        WHERE alert_type = 'low_stock' AND resolved_at IS NULL
        AND item_id IN (SELECT id FROM items WHERE stock > par_level)""")
    c.execute("""UPDATE alerts SET resolved_at = datetime('now')
        WHERE alert_type IN ('expiry_warning', 'expiry_expired')
        AND resolved_at IS NULL
        AND batch_id IN (SELECT id FROM batches WHERE qty_remaining <= 0)""")
    c.execute("""UPDATE alerts SET resolved_at = datetime('now')
        WHERE alert_type = 'count_reminder' AND resolved_at IS NULL
        AND item_id IN (
            SELECT item_id FROM counts
            WHERE julianday('now') - julianday(timestamp) < 7
        )""")


def generate_alerts(db):
    create_alerts_table(db)
    reminders = get_count_reminders(db, 7)
    with db.transaction() as conn:
        _resolve_stale_alerts(conn)
        c = conn.cursor()
        c.execute("""SELECT b.id, b.item_id, i.name, b.qty_remaining, b.expiry_date
            FROM batches b JOIN items i ON b.item_id = i.id
            WHERE b.qty_remaining > 0 AND b.expiry_date IS NOT NULL
            AND b.expiry_date < datetime('now')""")
        for row in c.fetchall():
            batch_id, item_id, name, qty, exp = row
            if not _alert_exists(conn, 'expiry_expired', batch_id=batch_id):
                conn.execute("INSERT INTO alerts (alert_type, item_id, batch_id, message, severity) VALUES (?, ?, ?, ?, 'critical')",
                    ('expiry_expired', item_id, batch_id, f"{name} batch #{batch_id} EXPIRED ({qty} remaining, expired {exp})"))
        c.execute("""SELECT b.id, b.item_id, i.name, b.qty_remaining, b.expiry_date,
            CAST(julianday(b.expiry_date) - julianday('now') AS INTEGER) as days
            FROM batches b JOIN items i ON b.item_id = i.id
            WHERE b.qty_remaining > 0 AND b.expiry_date IS NOT NULL
            AND julianday(b.expiry_date) - julianday('now') <= 7
            AND julianday(b.expiry_date) - julianday('now') > 0""")
        for row in c.fetchall():
            batch_id, item_id, name, qty, exp, days = row
            if not _alert_exists(conn, 'expiry_warning', batch_id=batch_id):
                conn.execute("INSERT INTO alerts (alert_type, item_id, batch_id, message, severity) VALUES (?, ?, ?, ?, 'warning')",
                    ('expiry_warning', item_id, batch_id, f"{name} batch #{batch_id} expiring in {days} day(s) ({qty} remaining)"))
        c.execute("SELECT id, name, stock, par_level FROM items WHERE stock <= par_level AND par_level > 0")
        for row in c.fetchall():
            item_id, name, stock, par = row
            if not _alert_exists(conn, 'low_stock', item_id=item_id):
                conn.execute("INSERT INTO alerts (alert_type, item_id, message, severity) VALUES (?, ?, ?, 'warning')",
                    ('low_stock', item_id, f"{name} at {stock} (par: {par})"))
        for r in reminders:
            if not _alert_exists(conn, 'count_reminder', item_id=r['id']):
                last = r.get('last_count') or 'never'
                conn.execute("INSERT INTO alerts (alert_type, item_id, message, severity) VALUES (?, ?, ?, 'info')",
                    ('count_reminder', r['id'], f"{r['name']} needs physical count (last: {last})"))


def get_active_alerts(db):
    with db.transaction() as conn:
        c = conn.cursor()
        c.execute("""SELECT a.id, a.alert_type, a.item_id, a.batch_id,
            a.message, a.severity, a.created_at, i.name
            FROM alerts a LEFT JOIN items i ON a.item_id = i.id
            WHERE a.resolved_at IS NULL
            ORDER BY CASE a.severity WHEN 'critical' THEN 0 WHEN 'warning' THEN 1 ELSE 2 END,
            a.created_at DESC""")
        cols = [d[0] for d in c.description]
        return [dict(zip(cols, r)) for r in c.fetchall()]


def resolve_alert(db, alert_id):
    with db.transaction() as conn:
        conn.execute("UPDATE alerts SET resolved_at = datetime('now') WHERE id = ?", (alert_id,))


def get_variance_trends(db, days=30):
    with db.transaction() as conn:
        c = conn.cursor()
        c.execute("""SELECT date(c.timestamp) as date,
            AVG(c.variance_percent) as avg_variance,
            COUNT(*) as count_count,
            SUM(CASE WHEN c.variance_percent > 0.04 THEN 1 ELSE 0 END) as exceeded_count
            FROM counts c
            WHERE c.timestamp >= datetime('now', ?)
            GROUP BY date(c.timestamp)
            ORDER BY date ASC""", (f'-{days} days',))
        cols = [d[0] for d in c.description]
        return [dict(zip(cols, r)) for r in c.fetchall()]


def get_burn_velocity(db, days=30):
    with db.transaction() as conn:
        c = conn.cursor()
        c.execute("""SELECT i.id, i.name, i.unit,
            SUM(b.qty_burned) as total_burned,
            COUNT(b.id) as burn_count,
            ROUND(AVG(b.qty_burned), 2) as avg_per_burn
            FROM burns b JOIN items i ON b.item_id = i.id
            WHERE b.timestamp >= datetime('now', ?)
            GROUP BY i.id, i.name, i.unit
            ORDER BY total_burned DESC""", (f'-{days} days',))
        cols = [d[0] for d in c.description]
        return [dict(zip(cols, r)) for r in c.fetchall()]


def get_dashboard_summary(db):
    with db.transaction() as conn:
        c = conn.cursor()
        c.execute("SELECT COUNT(*) FROM items")
        total_items = c.fetchone()[0]
        c.execute("SELECT COUNT(*) FROM items WHERE stock <= par_level AND par_level > 0")
        low_stock = c.fetchone()[0]
        c.execute("SELECT COUNT(*) FROM batches WHERE qty_remaining > 0 AND expiry_date IS NOT NULL AND expiry_date < datetime('now')")
        expired = c.fetchone()[0]
        c.execute("""SELECT COUNT(*) FROM batches WHERE qty_remaining > 0
            AND expiry_date IS NOT NULL
            AND julianday(expiry_date) - julianday('now') <= 7
            AND julianday(expiry_date) - julianday('now') > 0""")
        expiring = c.fetchone()[0]
        c.execute("SELECT COUNT(*) FROM alerts WHERE resolved_at IS NULL")
        active_alerts = c.fetchone()[0]
        c.execute("SELECT AVG(variance_percent) FROM counts WHERE timestamp >= datetime('now', '-30 days')")
        avg_var = c.fetchone()[0] or 0
        c.execute("SELECT COUNT(*) FROM burns WHERE timestamp >= datetime('now', '-30 days')")
        total_burns = c.fetchone()[0]
        return {
            "total_items": total_items, "low_stock_count": low_stock,
            "expired_batch_count": expired, "expiring_soon_count": expiring,
            "active_alerts_count": active_alerts,
            "avg_variance_30d": round(avg_var * 100, 2) if avg_var else 0,
            "total_burns_30d": total_burns
        }


def get_dashboard_data(db):
    return {
        "summary": get_dashboard_summary(db),
        "variance_trends": get_variance_trends(db, 30),
        "burn_velocity": get_burn_velocity(db, 30),
        "low_stock": get_low_stock_items(db),
        "expiring_soon": get_expiring_batches(db, 7),
        "expired": get_expired_batches(db),
        "active_alerts": get_active_alerts(db),
        "count_reminders": get_count_reminders(db, 7)
    }
