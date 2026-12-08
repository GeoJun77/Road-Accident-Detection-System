"""Road Accident Hotspots API (FastAPI).

Serves the PostGIS database and the severity model to the Next.js front end (frontend/).
Run from the repo root:   uvicorn backend.app.main:app --reload --port 8000
Interactive docs:          http://localhost:8000/docs
"""
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from sqlalchemy import text

from .db import engine
from .model import load_model
from .routers import geocode, hotspots, meta, predict, search, stats

app = FastAPI(
    title="Road Accident Hotspots API",
    version="1.0.0",
    description="Hotspots, spatial search, statistics and severity prediction over 1.25 M collisions "
                "in Great Britain (STATS19, 2015-2025).",
)
# Browsers only call the API from the front end's origin(s): comma-separated in ALLOWED_ORIGINS.
origins = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "http://localhost:3000").split(",") if o.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET", "POST"], allow_headers=["*"])
app.add_middleware(GZipMiddleware, minimum_size=1000)    # hotspot and search lists compress ~10x

for r in (meta.router, hotspots.router, search.router, geocode.router, stats.router, predict.router):
    app.include_router(r, prefix="/api")


@app.get("/api/health", tags=["meta"])
def health():
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return {"status": "ok", "model": load_model() is not None}
