from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
import api.deps as deps
from api.routes import inventory, burns, counts, reconcile, dashboard, alerts, reorder
from api.pos_webhook import router as pos_webhook_router
from core.scheduler import AlertScheduler

scheduler = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global scheduler
    deps.init_engine()
    scheduler = AlertScheduler(deps.db, check_interval=300)
    await scheduler.start()
    yield
    if scheduler:
        await scheduler.stop()
    print("Shutting down")


app = FastAPI(title="alpha-inventory API", version="2.1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])
app.include_router(inventory.router, prefix="/api/v1", tags=["inventory"])
app.include_router(burns.router, prefix="/api/v1", tags=["burns"])
app.include_router(counts.router, prefix="/api/v1", tags=["counts"])
app.include_router(reconcile.router, prefix="/api/v1", tags=["reconcile"])
app.include_router(dashboard.router, prefix="/api/v1", tags=["dashboard"])
app.include_router(alerts.router, prefix="/api/v1", tags=["alerts"])
app.include_router(reorder.router, prefix="/api/v1", tags=["reorder"])
app.include_router(pos_webhook_router, prefix="/api/v1")
app.mount("/static", StaticFiles(directory="web"), name="static")


@app.get("/")
async def root():
    return {"message": "alpha-inventory API", "version": "2.1.0",
            "docs": "/docs", "ui": "/static/index.html"}


@app.get("/health")
async def health_check():
    return {"status": "healthy", "database": deps.db is not None}


from api.routes.reports import router as reports_router
from api.pos_webhook import router as pos_webhook_router

app.include_router(reports_router, prefix="/api/v1")

from api.routes.invoices import router as invoices_router
app.include_router(invoices_router, prefix="/api/v1")
