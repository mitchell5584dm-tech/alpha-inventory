from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from typing import Optional
from core.engine import InventoryEngine
from api.deps import get_engine

router = APIRouter()


class ItemCreate(BaseModel):
    name: str = Field(..., min_length=1)
    unit: str = Field(default="each")
    par_level: float = Field(default=0.0)
    shelf_life_days: Optional[int] = Field(default=None)
    category: Optional[str] = Field(default=None)


class BatchReceive(BaseModel):
    item_id: int
    quantity: float = Field(..., gt=0)
    expiry_date: Optional[str] = Field(default=None)


@router.get("/stock")
async def get_stock(engine: InventoryEngine = Depends(get_engine)):
    return engine.get_stock_report()


@router.post("/items")
async def create_item(item: ItemCreate, engine: InventoryEngine = Depends(get_engine)):
    item_id = engine.add_item(name=item.name, unit=item.unit, par_level=item.par_level,
                              shelf_life_days=item.shelf_life_days, category=item.category)
    return {"id": item_id, "message": "Item created"}


@router.post("/batches")
async def receive_batch(batch: BatchReceive, engine: InventoryEngine = Depends(get_engine)):
    batch_id = engine.receive_batch(item_id=batch.item_id, quantity=batch.quantity,
                                    expiry_date=batch.expiry_date)
    return {"id": batch_id, "message": "Batch received"}


@router.post("/reset")
async def reset_database(engine: InventoryEngine = Depends(get_engine)):
    """Wipe all data - use with caution."""
    with engine.db.transaction() as conn:
        c = conn.cursor()
        c.execute("DELETE FROM burns")
        c.execute("DELETE FROM counts")
        c.execute("DELETE FROM alerts")
        c.execute("DELETE FROM batches")
        c.execute("DELETE FROM items")
    return {"status": "reset", "message": "All inventory data wiped"}
