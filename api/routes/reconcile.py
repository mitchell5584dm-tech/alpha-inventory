from fastapi import APIRouter, Depends
from core.engine import InventoryEngine
from api.deps import get_engine

router = APIRouter()


@router.get("/reconcile/{ticket_id}")
async def reconcile_ticket(ticket_id: str, engine: InventoryEngine = Depends(get_engine)):
    return engine.reconcile_ticket(ticket_id)


@router.get("/export")
async def export_data(engine: InventoryEngine = Depends(get_engine)):
    return engine.db.export_all_data()
