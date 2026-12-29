from fastapi import FastAPI
from api.routes import (
    alerts,
    burns,
    counts,
    dashboard,
    inventory,
    reconcile,
    reorder,
)
from api.pos_webhook import router as pos_webhook_router

app = FastAPI(title="alpha-inventory")

for module in (inventory, burns, counts, alerts, dashboard, reconcile, reorder):
    app.include_router(module.router, prefix="/api/v1")

app.include_router(pos_webhook_router, prefix="/api/v1")


@app.get("/")
def root():
    return {"status": "alive"}


@app.get("/health")
def health():
    return {"status": "healthy"}
