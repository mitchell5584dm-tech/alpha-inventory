from fastapi import APIRouter, Depends
from core.engine import InventoryEngine
from api.deps import get_engine
import core.queries as queries

router = APIRouter()


@router.get("/alerts")
async def get_alerts(engine: InventoryEngine = Depends(get_engine)):
    return queries.get_active_alerts(engine.db)


@router.post("/alerts/generate")
async def gen_alerts(engine: InventoryEngine = Depends(get_engine)):
    queries.generate_alerts(engine.db)
    return {"message": "Alerts generated", "active_count": len(queries.get_active_alerts(engine.db))}


@router.post("/alerts/{alert_id}/resolve")
async def resolve(alert_id: int, engine: InventoryEngine = Depends(get_engine)):
    queries.resolve_alert(engine.db, alert_id)
    return {"message": "Alert resolved", "id": alert_id}


@router.get("/alerts/expiring")
async def expiring(days: int = 7, engine: InventoryEngine = Depends(get_engine)):
    return queries.get_expiring_batches(engine.db, days)


@router.get("/alerts/expired")
async def expired(engine: InventoryEngine = Depends(get_engine)):
    return queries.get_expired_batches(engine.db)


@router.get("/alerts/low-stock")
async def low_stock(engine: InventoryEngine = Depends(get_engine)):
    return queries.get_low_stock_items(engine.db)


@router.get("/alerts/count-reminders")
async def reminders(days: int = 7, engine: InventoryEngine = Depends(get_engine)):
    return queries.get_count_reminders(engine.db, days)
