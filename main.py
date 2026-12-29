from fastapi import FastAPI
from api.routes import router as inventory_router  # <-- Replace 'routes' with your filename inside api/
from api.pos_webhook import router as pos_webhook_router

app = FastAPI(title="alpha-inventory")

app.include_router(inventory_router, prefix="/api/v1")
app.include_router(pos_webhook_router, prefix="/api/v1")


@app.get("/")
def root():
    return {"status": "alive"}


@app.get("/health")
def health():
    return {"status": "healthy"}
