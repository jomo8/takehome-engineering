from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from src.api.routes import router as traces_router
from src.db import models
from src.db.database import engine


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Create tables on startup (dev/testing; use migrations in prod)."""
    models.Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title="Telemetry Pipeline API", version="0.1.0", lifespan=lifespan)


@app.get("/health")
def health():
    return {"status": "ok"}


app.include_router(traces_router)

