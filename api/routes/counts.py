from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from typing import Optional
from core.engine import InventoryEngine
from api.deps import get_engine

router = APIRouter()


class CountRequest(BaseModel):
    item_id: int
    actual_qty: float = Field(..., gt=0)
    notes: Optional[str] = Field(default=None)


@router.post("/count")
async def record_count(request: CountRequest, engine: InventoryEngine = Depends(get_engine)):
    return engine.record_physical_count(item_id=request.item_id,
                                       actual=request.actual_qty, notes=request.notes)


@router.get("/variance-history")
async def get_variance_history(item_id: int = None, limit: int = 100,
                               engine: InventoryEngine = Depends(get_engine)):
    return engine.db.get_variance_history(item_id, limit)
