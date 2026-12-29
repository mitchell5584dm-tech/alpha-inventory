from fastapi import FastAPI
from api.pos_webhook import router as pos_webhook_router

app = FastAPI(title="alpha-inventory")

app.include_router(pos_webhook_router)


@app.get("/")
def root():
    return {"status": "alive"}
