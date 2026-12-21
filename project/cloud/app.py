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

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

import registry
import routes_apiaries
import routes_auth
import routes_dashboard
import routes_ingest
import routes_registry
import telegram_bot
from config import settings
from db import SessionLocal, init_db
from security import current_user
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


@app.exception_handler(Exception)
async def unhandled_error(_request: Request, exc: Exception):
    """Last-resort 500: log the traceback, answer a plain JSON detail (no stack traces leak)."""
    import traceback
    traceback.print_exc()
    from fastapi.responses import JSONResponse
    return JSONResponse(status_code=500, content={"detail": "internal server error"})


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if "text/html" in response.headers.get("content-type", ""):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


app.include_router(routes_auth.router)
app.include_router(routes_ingest.router)
app.include_router(routes_dashboard.router)
app.include_router(routes_registry.router)
app.include_router(routes_apiaries.router)


# --------------------------------------------------------------------- pages
# One HTML page per area (static/, no build step). When login is enabled,
# pages other than /login require a session and redirect there.
PAGES = {"index.html", "alerts.html", "apiaries.html", "models.html", "login.html"}


def _page(request: Request, html: str):
    logged_in = current_user(request) is not None
    if settings.auth_enabled and html != "login.html" and not logged_in:
        return RedirectResponse("/login")
    if settings.auth_enabled and html == "login.html" and logged_in:
        return RedirectResponse("/")
    return FileResponse(STATIC_DIR / html)


@app.get("/", include_in_schema=False)
@app.get("/overview", include_in_schema=False)
def overview_page(request: Request):
    return _page(request, "index.html")


@app.get("/alerts", include_in_schema=False)
def alerts_page(request: Request):
    return _page(request, "alerts.html")


@app.get("/apiaries", include_in_schema=False)
def apiaries_page(request: Request):
    return _page(request, "apiaries.html")


@app.get("/models", include_in_schema=False)
def models_page(request: Request):
    return _page(request, "models.html")


@app.get("/login", include_in_schema=False)
def login_page(request: Request):
    return _page(request, "login.html")


@app.get("/ui", include_in_schema=False)
def ui_alias(request: Request):
    """Legacy single-page URL: now the overview page."""
    return _page(request, "index.html")


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
