#!/usr/bin/env python3
"""
SwarmSense Cloud platform (FastAPI + PostgreSQL) — spec 4.1 Cloud layer.

This module only assembles the application; the code lives in:

  config.py            settings (environment, parsed once)
  state.py             in-memory Fog heartbeat + drift monitor
  db.py / models.py    PostgreSQL session + schema
  registry.py          model registry (files in MODEL_DIR)
  telegram_bot.py      Telegram poller + alert worker
  helpers.py           shared lookups, counts, verdict view, alert rule
  schemas.py           request bodies
  security.py          X-API-Key check for writes
  routes_ingest.py     POST measurements/ping/fog-status, GET measurements
  routes_dashboard.py  public reads: health, overview, hives, series, alerts, drift
  routes_registry.py   model versions / latest / upload
  routes_apiaries.py   apiaries, hive assignment, Telegram links

Run (compose):   docker compose up --build
Run (local dev): DATABASE_URL=postgresql+psycopg://... uvicorn app:app --port 8000
"""
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

import registry
import routes_apiaries
import routes_dashboard
import routes_ingest
import routes_registry
import telegram_bot
from config import settings
from db import SessionLocal, init_db
from state import DRIFT

# Backwards-compatible re-exports (older scripts referenced app.<name>).
STATIC_DIR = Path(settings.static_dir)
API_TOKEN = settings.api_token
MODEL_DIR = settings.model_dir


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    with SessionLocal() as db:
        bundled = registry.register_bundled(db, settings.model_dir)
        if bundled:
            print(f"[cloud] published bundled model {bundled.version} ({bundled.file_name})", flush=True)
    if not DRIFT.enabled:
        print("[cloud] no reference_stats.json: drift monitor disabled", flush=True)
    telegram_bot.start_workers()
    yield


app = FastAPI(title="SwarmSense Cloud", version="2.0", lifespan=lifespan)
app.include_router(routes_ingest.router)
app.include_router(routes_dashboard.router)
app.include_router(routes_registry.router)
app.include_router(routes_apiaries.router)


@app.get("/", include_in_schema=False)
def root():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/ui", include_in_schema=False)
def ui():
    return FileResponse(STATIC_DIR / "index.html")


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
