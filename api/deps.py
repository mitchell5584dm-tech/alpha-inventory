import os
from fastapi import HTTPException
from core.database import Database
from core.engine import InventoryEngine

db = None
engine = None


def init_engine():
    global db, engine
    db_path = os.getenv("DB_PATH", "data/alpha.db")
    db = Database(db_path)
    engine = InventoryEngine(db)
    print(f"Database initialized: {db_path}")


def get_engine():
    if engine is None:
        raise HTTPException(500, "Engine not initialized")
    return engine
