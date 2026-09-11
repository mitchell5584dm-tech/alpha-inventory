from fastapi import APIRouter, Depends
from core.engine import InventoryEngine
from api.deps import get_engine
import core.queries as queries

router = APIRouter()


@router.get("/dashboard")
async def get_dashboard(engine: InventoryEngine = Depends(get_engine)):
    return queries.get_dashboard_data(engine.db)


@router.get("/dashboard/summary")
async def get_summary(engine: InventoryEngine = Depends(get_engine)):
    return queries.get_dashboard_summary(engine.db)


@router.get("/dashboard/variance-trends")
async def get_trends(days: int = 30, engine: InventoryEngine = Depends(get_engine)):
    return queries.get_variance_trends(engine.db, days)


@router.get("/dashboard/burn-velocity")
async def get_velocity(days: int = 30, engine: InventoryEngine = Depends(get_engine)):
    return queries.get_burn_velocity(engine.db, days)
