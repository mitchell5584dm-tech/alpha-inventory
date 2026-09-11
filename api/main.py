from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from api.deps import init_engine
from api.routes import inventory, burns, counts, reconcile


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_engine()
    yield
    print("Shutting down")


app = FastAPI(title="alpha-inventory API", version="1.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])
app.include_router(inventory.router, prefix="/api/v1", tags=["inventory"])
app.include_router(burns.router, prefix="/api/v1", tags=["burns"])
app.include_router(counts.router, prefix="/api/v1", tags=["counts"])
app.include_router(reconcile.router, prefix="/api/v1", tags=["reconcile"])
app.mount("/static", StaticFiles(directory="web"), name="static")


@app.get("/")
async def root():
    return {"message": "alpha-inventory API", "version": "1.0.0",
            "docs": "/docs", "ui": "/static/index.html"}


@app.get("/health")
async def health_check():
    from api.deps import db
    return {"status": "healthy", "database": db is not None}
