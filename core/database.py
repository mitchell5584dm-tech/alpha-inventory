import sqlite3
from datetime import datetime
from typing import Optional, List, Dict, Any, Tuple
from contextlib import contextmanager
from pathlib import Path
from core.models import BurnRecord, BurnStatus


class Database:
    def __init__(self, db_path: str = "data/alpha.db"):
        self.db_path = db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_database()

    @contextmanager
    def transaction(self):
        conn = sqlite3.connect(self.db_path, timeout=30.0)
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_database(self):
        with self.transaction() as conn:
            c = conn.cursor()
            c.execute("""CREATE TABLE IF NOT EXISTS items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL, unit TEXT NOT NULL DEFAULT 'each',
                stock REAL DEFAULT 0.0, par_level REAL DEFAULT 0.0,
                shelf_life_days INTEGER, category TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP)""")
            c.execute("""CREATE TABLE IF NOT EXISTS batches (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                item_id INTEGER NOT NULL, qty_received REAL NOT NULL,
                qty_remaining REAL NOT NULL, received_date TEXT NOT NULL,
                expiry_date TEXT,
                FOREIGN KEY (item_id) REFERENCES items(id) ON DELETE CASCADE)""")
            c.execute("""CREATE TABLE IF NOT EXISTS burns (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                burn_uuid TEXT UNIQUE NOT NULL, item_id INTEGER NOT NULL,
                qty_burned REAL NOT NULL, batch_id INTEGER NOT NULL,
                ticket_id TEXT NOT NULL, timestamp TEXT NOT NULL,
                status TEXT DEFAULT 'completed',
                FOREIGN KEY (item_id) REFERENCES items(id),
                FOREIGN KEY (batch_id) REFERENCES batches(id))""")
            c.execute("""CREATE TABLE IF NOT EXISTS counts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                item_id INTEGER NOT NULL, theoretical REAL NOT NULL,
                actual REAL NOT NULL, variance_percent REAL NOT NULL,
                timestamp TEXT DEFAULT CURRENT_TIMESTAMP, notes TEXT,
                FOREIGN KEY (item_id) REFERENCES items(id))""")
            c.execute("CREATE INDEX IF NOT EXISTS idx_burns_ticket ON burns(ticket_id)")
            c.execute("CREATE INDEX IF NOT EXISTS idx_burns_uuid ON burns(burn_uuid)")
            c.execute("CREATE INDEX IF NOT EXISTS idx_batches_item ON batches(item_id)")
            c.execute("CREATE INDEX IF NOT EXISTS idx_counts_item ON counts(item_id)")

    def get_all_items(self) -> List[Dict]:
        with self.transaction() as conn:
            c = conn.cursor()
            c.execute("SELECT id, name, unit, stock, par_level, shelf_life_days, category FROM items")
            cols = [d[0] for d in c.description]
            return [dict(zip(cols, r)) for r in c.fetchall()]

    def check_burn_exists(self, burn_uuid: str) -> bool:
        with self.transaction() as conn:
            c = conn.cursor()
            c.execute("SELECT 1 FROM burns WHERE burn_uuid = ?", (burn_uuid,))
            return c.fetchone() is not None

    def execute_burn(self, burn: BurnRecord) -> Tuple[bool, str]:
        with self.transaction() as conn:
            c = conn.cursor()
            c.execute("SELECT 1 FROM burns WHERE burn_uuid = ?", (burn.burn_uuid,))
            if c.fetchone():
                return True, "Already processed"
            c.execute("""SELECT id, qty_remaining FROM batches
                WHERE item_id = ? AND qty_remaining > 0
                ORDER BY received_date ASC, id ASC""", (burn.item_id,))
            batches = c.fetchall()
            if not batches:
                return False, "No stock available"
            total = sum(b[1] for b in batches)
            if total < burn.quantity:
                return False, f"Insufficient stock: need {burn.quantity}, have {total}"
            remaining = burn.quantity
            for batch_id, batch_qty in batches:
                if remaining <= 0:
                    break
                take = min(remaining, batch_qty)
                c.execute("UPDATE batches SET qty_remaining = ? WHERE id = ?",
                          (batch_qty - take, batch_id))
                c.execute("""INSERT INTO burns
                    (burn_uuid, item_id, qty_burned, batch_id, ticket_id, timestamp, status)
                    VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (burn.burn_uuid, burn.item_id, take, batch_id,
                     burn.ticket_id, burn.timestamp.isoformat(), "completed"))
                remaining -= take
            c.execute("""UPDATE items SET stock = 
                      (SELECT COALESCE(SUM(qty_remaining), 0) FROM batches WHERE item_id = ?),
                      updated_at = ? WHERE id = ?""",
                      (burn.item_id, datetime.now().isoformat(), burn.item_id))
            return True, "Burn completed"

    def record_count(self, item_id: int, actual: float, notes: str = None) -> Dict[str, Any]:
        with self.transaction() as conn:
            c = conn.cursor()
            c.execute("SELECT name, stock FROM items WHERE id = ?", (item_id,))
            row = c.fetchone()
            if not row:
                raise ValueError(f"Item {item_id} not found")
            item_name, theoretical = row
            variance = abs(theoretical - actual) / theoretical if theoretical > 0 else 0
            c.execute("""INSERT INTO counts
                (item_id, theoretical, actual, variance_percent, notes)
                VALUES (?, ?, ?, ?, ?)""", (item_id, theoretical, actual, variance, notes))
            c.execute("UPDATE items SET stock = ?, updated_at = ? WHERE id = ?",
                      (actual, datetime.now().isoformat(), item_id))
            return {"item_id": item_id, "item_name": item_name,
                    "theoretical": theoretical, "actual": actual,
                    "variance_percent": round(variance * 100, 2),
                    "within_tolerance": variance <= 0.04}

    def get_burns_by_ticket(self, ticket_id: str) -> List[Dict]:
        with self.transaction() as conn:
            c = conn.cursor()
            c.execute("""SELECT b.id, b.burn_uuid, b.item_id, b.qty_burned, b.batch_id,
                       b.ticket_id, b.timestamp, b.status, i.name
                       FROM burns b JOIN items i ON b.item_id = i.id
                       WHERE b.ticket_id = ? ORDER BY b.id ASC""", (ticket_id,))
            cols = [d[0] for d in c.description]
            return [dict(zip(cols, r)) for r in c.fetchall()]

    def get_variance_history(self, item_id: Optional[int] = None, limit: int = 100) -> List[Dict]:
        with self.transaction() as conn:
            c = conn.cursor()
            if item_id:
                c.execute("""SELECT c.id, c.item_id, c.theoretical, c.actual,
                    c.variance_percent, c.timestamp, c.notes, i.name
                    FROM counts c JOIN items i ON c.item_id = i.id
                    WHERE c.item_id = ? ORDER BY c.timestamp DESC LIMIT ?""", (item_id, limit))
            else:
                c.execute("""SELECT c.id, c.item_id, c.theoretical, c.actual,
                    c.variance_percent, c.timestamp, c.notes, i.name
                    FROM counts c JOIN items i ON c.item_id = i.id
                    ORDER BY c.timestamp DESC LIMIT ?""", (limit,))
            cols = [d[0] for d in c.description]
            return [dict(zip(cols, r)) for r in c.fetchall()]

    def export_all_data(self) -> Dict[str, Any]:
        with self.transaction() as conn:
            c = conn.cursor()
            export = {"export_date": datetime.utcnow().isoformat(),
                      "version": "1.0.0", "schema": "alpha_v1"}
            for table in ["items", "batches", "burns", "counts"]:
                c.execute(f"SELECT * FROM {table}")
                cols = [d[0] for d in c.description]
                export[table] = [dict(zip(cols, r)) for r in c.fetchall()]
            return export

    def add_item(self, name: str, unit: str = "each", par_level: float = 0,
                 shelf_life_days: int = None, category: str = None) -> int:
        with self.transaction() as conn:
            c = conn.cursor()
            c.execute("""INSERT INTO items (name, unit, par_level, shelf_life_days, category)
                VALUES (?, ?, ?, ?, ?)""", (name, unit, par_level, shelf_life_days, category))
            return c.lastrowid

    def receive_batch(self, item_id: int, quantity: float, expiry_date: str = None) -> int:
        with self.transaction() as conn:
            c = conn.cursor()
            c.execute("""INSERT INTO batches (item_id, qty_received, qty_remaining, received_date, expiry_date)
                VALUES (?, ?, ?, ?, ?)""",
                (item_id, quantity, quantity, datetime.now().isoformat(), expiry_date))
            batch_id = c.lastrowid
            c.execute("UPDATE items SET stock = stock + ? WHERE id = ?", (quantity, item_id))
            return batch_id
