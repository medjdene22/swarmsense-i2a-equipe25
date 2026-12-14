#!/usr/bin/env python3
"""
SwarmSense Cloud platform (FastAPI + PostgreSQL) – spec 4.1 Cloud layer.

Clean Postgres-only design (2026-12-14; no SQLite, no legacy endpoints):
  GET  /health                     liveness + DB ping
  POST /api/measurements           Fog ingest (v2 contract, see models.Measurement)
  GET  /api/measurements           recent measurements (token)
  GET  /api/stats                  global counts
  GET  /api/model/latest           model artifact pull for the Fog (§4.3)
  POST /api/drift                  register a trained model version (token)
  /api/apiaries...                 per-apiary management (token, see below)
  GET  /ui                         per-apiary console (Telegram linking)

Run (compose, recommended):  docker compose -f cloud/docker-compose.yml up --build
Run (local dev):             DATABASE_URL=postgresql+psycopg://... uvicorn app:app --port 8000
Auth: set CLOUD_API_TOKEN to require X-API-Key on protected endpoints.
"""
import os
import secrets
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

import telegram_bot
from db import SessionLocal, get_db, init_db
from models import AlertLog, Apiary, Hive, Measurement, ModelVersion, TelegramLink
from ui import UI_HTML

API_TOKEN = os.environ.get("CLOUD_API_TOKEN", "")
MODEL_DIR = os.environ.get("MODEL_DIR", "models")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    telegram_bot.start_poller()
    yield


app = FastAPI(title="SwarmSense Cloud", version="1.0", lifespan=lifespan)


def require_token(x_api_key: str | None = Header(default=None)) -> None:
    if API_TOKEN and x_api_key != API_TOKEN:
        raise HTTPException(status_code=401, detail="unauthorized")


# --------------------------------------------------------------- request models
class MeasurementIn(BaseModel):
    hive_key: str = Field(min_length=1)
    observed_at_ms: int
    topic: str | None = None
    fields: dict = Field(default_factory=dict)
    fog_verdict: dict | None = None


class DriftIn(BaseModel):
    version: str | None = None
    file: str = "model_fog_latest.joblib"
    metrics: dict = Field(default_factory=dict)


class ApiaryIn(BaseModel):
    name: str = Field(min_length=1)


class HiveAssignIn(BaseModel):
    hive_key: str = Field(min_length=1)
    label: str | None = None


class UnlinkIn(BaseModel):
    chat_id: int


# ------------------------------------------------------------------- helpers
def _get_hive(db: Session, hive_key: str, create: bool = False) -> Hive | None:
    hive = db.query(Hive).filter_by(hive_key=hive_key).one_or_none()
    if hive is None and create:
        hive = Hive(hive_key=hive_key)
        db.add(hive)
        db.flush()
    return hive


def _apiary_counts(db: Session, apiary: Apiary) -> dict:
    return {
        "id": apiary.id, "name": apiary.name, "link_code": apiary.link_code,
        "created_at": apiary.created_at,
        "hive_count": db.query(func.count(Hive.id)).filter_by(apiary_id=apiary.id).scalar(),
        "telegram_link_count": db.query(func.count(TelegramLink.id)).filter_by(apiary_id=apiary.id).scalar(),
    }


# ---------------------------------------------------------------- endpoints
@app.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(select(1))
    return {"status": "ok", "db": "ok"}


@app.post("/api/measurements", dependencies=[Depends(require_token)])
def ingest(body: MeasurementIn, db: Session = Depends(get_db)):
    hive = _get_hive(db, body.hive_key, create=True)
    hive.last_seen_at = datetime.now(timezone.utc)
    score = None
    if body.fog_verdict and isinstance(body.fog_verdict.get("anomaly_score"), (int, float)):
        score = float(body.fog_verdict["anomaly_score"])
    payload = {"fields": body.fields}
    if body.fog_verdict:
        payload["fog_verdict"] = body.fog_verdict
    measurement = Measurement(
        hive_id=hive.id,
        observed_at=datetime.fromtimestamp(body.observed_at_ms / 1000, tz=timezone.utc),
        topic=body.topic, fog_score=score, payload=payload)
    db.add(measurement)
    db.commit()
    db.refresh(measurement)
    if telegram_bot.BOT_TOKEN:
        telegram_bot.dispatch_alert(db, hive, body.fields, body.fog_verdict, body.topic)
    return {"ok": True, "measurement_id": measurement.id, "hive_id": hive.id}


@app.get("/api/measurements", dependencies=[Depends(require_token)])
def recent_measurements(hive_key: str | None = None, limit: int = Query(20, ge=1, le=200),
                        db: Session = Depends(get_db)):
    q = (select(Measurement).join(Hive)
         .order_by(Measurement.observed_at.desc()).limit(limit))
    if hive_key:
        q = q.where(Hive.hive_key == hive_key)
    rows = db.execute(q).scalars().all()
    return {"measurements": [
        {"id": m.id, "hive_key": m.hive.hive_key, "observed_at": m.observed_at,
         "topic": m.topic, "fog_score": m.fog_score, "payload": m.payload,
         "received_at": m.received_at} for m in rows]}


@app.get("/api/stats")
def stats(db: Session = Depends(get_db)):
    return {
        "measurements": db.query(func.count(Measurement.id)).scalar(),
        "hives": [r[0] for r in db.query(Hive.hive_key).order_by(Hive.hive_key).all()],
        "hive_count": db.query(func.count(Hive.id)).scalar(),
        "apiaries": db.query(func.count(Apiary.id)).scalar(),
        "alerts": db.query(func.count(AlertLog.id)).scalar(),
    }


@app.get("/api/model/latest")
def latest_model(db: Session = Depends(get_db)):
    row = db.query(ModelVersion).order_by(ModelVersion.created_at.desc()).first()
    if row is None:
        raise HTTPException(status_code=404, detail="no model published yet")
    base = os.path.abspath(MODEL_DIR)
    path = os.path.abspath(os.path.join(base, row.file_name))
    if os.path.commonpath([base, path]) != base or not os.path.exists(path):
        raise HTTPException(status_code=404, detail="no model published yet")
    return FileResponse(path, filename=row.file_name)


@app.post("/api/drift", dependencies=[Depends(require_token)])
def drift(body: DriftIn, db: Session = Depends(get_db)):
    """Register a trained model artifact. Training itself is the ia/ pipeline;
    this endpoint only records the version (served by /api/model/latest)."""
    fname = os.path.basename(body.file)
    if not os.path.exists(os.path.join(MODEL_DIR, fname)):
        raise HTTPException(status_code=400, detail=f"model file not found: {fname}")
    version = body.version or f"v{int(datetime.now(timezone.utc).timestamp())}"
    if db.query(ModelVersion).filter_by(version=version).one_or_none():
        raise HTTPException(status_code=409, detail=f"version already registered: {version}")
    db.add(ModelVersion(version=version, file_name=fname, metrics=body.metrics))
    db.commit()
    return {"ok": True, "registered": fname, "version": version}


# ------------------------------------------------------------------- apiaries
@app.post("/api/apiaries", dependencies=[Depends(require_token)])
def create_apiary(body: ApiaryIn, db: Session = Depends(get_db)):
    apiary = Apiary(name=body.name.strip(), link_code=secrets.token_hex(4).upper())
    db.add(apiary)
    db.commit()
    db.refresh(apiary)
    return {"id": apiary.id, "name": apiary.name, "link_code": apiary.link_code}


@app.get("/api/apiaries", dependencies=[Depends(require_token)])
def list_apiaries(db: Session = Depends(get_db)):
    rows = db.query(Apiary).order_by(Apiary.id).all()
    return {"apiaries": [_apiary_counts(db, a) for a in rows]}


@app.get("/api/apiaries/{apiary_id}", dependencies=[Depends(require_token)])
def get_apiary(apiary_id: int, db: Session = Depends(get_db)):
    apiary = db.get(Apiary, apiary_id)
    if apiary is None:
        raise HTTPException(status_code=404, detail="apiary not found")
    hives = db.query(Hive).filter_by(apiary_id=apiary.id).order_by(Hive.hive_key).all()
    recent = (db.execute(select(Measurement).join(Hive)
                         .where(Hive.apiary_id == apiary.id)
                         .order_by(Measurement.observed_at.desc()).limit(10))
              .scalars().all())
    out = _apiary_counts(db, apiary)
    out["hives"] = [{"hive_key": h.hive_key, "label": h.label,
                     "last_seen_at": h.last_seen_at} for h in hives]
    out["telegram_links"] = [
        {"chat_id": l.chat_id, "username": l.username, "created_at": l.created_at}
        for l in apiary.telegram_links]
    out["recent_measurements"] = [
        {"id": m.id, "hive_key": m.hive.hive_key, "observed_at": m.observed_at,
         "topic": m.topic, "fog_score": m.fog_score, "payload": m.payload} for m in recent]
    return out


@app.post("/api/apiaries/{apiary_id}/hives", dependencies=[Depends(require_token)])
def assign_hive(apiary_id: int, body: HiveAssignIn, db: Session = Depends(get_db)):
    if db.get(Apiary, apiary_id) is None:
        raise HTTPException(status_code=404, detail="apiary not found")
    hive = _get_hive(db, body.hive_key, create=True)
    hive.apiary_id = apiary_id
    if body.label:
        hive.label = body.label
    db.commit()
    return {"ok": True, "hive_key": hive.hive_key, "apiary_id": apiary_id}


@app.delete("/api/apiaries/{apiary_id}/hives/{hive_key}", dependencies=[Depends(require_token)])
def unassign_hive(apiary_id: int, hive_key: str, db: Session = Depends(get_db)):
    hive = db.query(Hive).filter_by(hive_key=hive_key, apiary_id=apiary_id).one_or_none()
    if hive is None:
        raise HTTPException(status_code=404, detail="hive not assigned to this apiary")
    hive.apiary_id = None
    db.commit()
    return {"ok": True}


@app.get("/api/apiaries/{apiary_id}/telegram", dependencies=[Depends(require_token)])
def apiary_telegram(apiary_id: int, db: Session = Depends(get_db)):
    if db.get(Apiary, apiary_id) is None:
        raise HTTPException(status_code=404, detail="apiary not found")
    rows = db.query(TelegramLink).filter_by(apiary_id=apiary_id).all()
    return {"links": [{"chat_id": l.chat_id, "username": l.username,
                        "created_at": l.created_at} for l in rows]}


@app.post("/api/apiaries/{apiary_id}/telegram/unlink", dependencies=[Depends(require_token)])
def unlink_telegram(apiary_id: int, body: UnlinkIn, db: Session = Depends(get_db)):
    n = (db.query(TelegramLink)
         .filter_by(apiary_id=apiary_id, chat_id=body.chat_id).delete())
    db.commit()
    return {"ok": True, "removed": n}


@app.get("/api/telegram/status")
def telegram_status():
    return {"configured": bool(telegram_bot.BOT_TOKEN),
            "bot_username": telegram_bot.bot_username()}


@app.get("/ui", response_class=HTMLResponse)
def ui():
    return HTMLResponse(UI_HTML)


@app.get("/", response_class=HTMLResponse)
def root():
    return HTMLResponse(UI_HTML)
