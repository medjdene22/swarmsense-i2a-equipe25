#!/usr/bin/env python3
"""
SwarmSense Cloud platform (FastAPI + PostgreSQL) – spec 4.1 Cloud layer.

Public (read-only, feeds the dashboard)
  GET  /health                     liveness + DB ping
  GET  /api/overview               counts, Fog status, bot, current model, drift flags
  GET  /api/hives                  hives with their latest Edge / Fog verdict
  GET  /api/hives/{key}/series     sensor heartbeat + verdict history of one hive
  GET  /api/alerts                 alert log, newest first
  GET  /api/model/versions         model registry
  GET  /api/drift                  feature-drift flags (the retraining criterion)
  GET  /api/telegram/status        bot configured?
  GET  /   /ui                     dashboard (cloud/static/index.html)

Token (X-API-Key header, when CLOUD_API_TOKEN is set)
  POST /api/measurements           Fog ingest {hive_key, observed_at_ms, topic, fields, fog_verdict}
  POST /api/fog/status             Fog heartbeat
  GET  /api/measurements           raw measurements
  GET  /api/model/latest           newest model artifact (pulled by the Fog)
  POST /api/model                  publish a trained model (multipart "file")
  /api/apiaries...                 apiary, hive and Telegram-link management

Run (compose):   docker compose up --build
Run (local dev): DATABASE_URL=postgresql+psycopg://... uvicorn app:app --port 8000
"""
import hmac
import json
import os
import secrets
import threading
import time
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import (Depends, FastAPI, File, Form, Header, HTTPException, Query, UploadFile)
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import registry
import telegram_bot
from db import SessionLocal, get_db, init_db
from drift import FEATURE_NAMES, DriftMonitor
from models import AlertLog, Apiary, Hive, Measurement, ModelVersion, TelegramLink

API_TOKEN = os.environ.get("CLOUD_API_TOKEN", "")
MODEL_DIR = os.environ.get("MODEL_DIR", "models")
STATIC_DIR = Path(__file__).parent / "static"
FOG_STALE_S = 90                      # no Fog heartbeat for this long = offline

_fog_lock = threading.Lock()
_fog_status: dict = {}                # last Fog heartbeat of this process


def _load_reference():
    """Per-feature training statistics (drift) and the alert budget, written by
    ia/train_fog_model.py next to the bundled model."""
    try:
        with open(os.path.join(MODEL_DIR, "reference_stats.json")) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


REFERENCE = _load_reference()
DRIFT = DriftMonitor(REFERENCE.get("features"))


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    with SessionLocal() as db:
        bundled = registry.register_bundled(db, MODEL_DIR)
        if bundled:
            print(f"[cloud] published bundled model {bundled.version} ({bundled.file_name})", flush=True)
    if not DRIFT.enabled:
        print("[cloud] no reference_stats.json: drift monitor disabled", flush=True)
    telegram_bot.start_workers()
    yield


app = FastAPI(title="SwarmSense Cloud", version="2.0", lifespan=lifespan)


def require_token(x_api_key: str | None = Header(default=None)):
    if API_TOKEN and not hmac.compare_digest(x_api_key or "", API_TOKEN):
        raise HTTPException(status_code=401, detail="unauthorized")


# --------------------------------------------------------------- request models
class MeasurementIn(BaseModel):
    hive_key: str = Field(min_length=1)
    observed_at_ms: int
    topic: str | None = None
    fields: dict = Field(default_factory=dict)
    fog_verdict: dict | None = None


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


def _verdict_view(m: Measurement | None):
    """Latest Edge/Fog verdict of a hive, from its stored measurement."""
    if m is None:
        return None
    f = m.payload.get("fields") or {}
    v = m.payload.get("fog_verdict") or {}
    return {"observed_at": m.observed_at, "cls": f.get("cls"), "abnormal": f.get("abnormal"),
            "n_trees": f.get("n_trees"), "escalate": f.get("escalate"),
            "fog_cls": v.get("fog_cls"), "fog_class": v.get("fog_class"),
            "fog_score": v.get("fog_score"), "fog_alert": v.get("fog_alert")}


def alert_of(topic, fields, fog_verdict):
    """(class, message) if a measurement is an alert, else None.

    Two sources: the Edge's retained alert message, and a verdict whose Fog
    score crosses the calibrated threshold."""
    fields, fog = fields or {}, fog_verdict or {}
    if str(topic or "").endswith("/alerts"):
        cls = str(fields.get("class") or fields.get("cls") or "alert")
        return cls, str(fields.get("explain") or "").strip()
    if str(topic or "").endswith("/verdict") and fog.get("fog_alert"):
        return fog.get("fog_class") or "swarm", (
            f"Fog model: P(swarm window) = {fog.get('fog_score')}; "
            f"Edge: {fields.get('abnormal')}/{fields.get('n_trees')} trees vote abnormal")
    return None


# ---------------------------------------------------------------- endpoints
@app.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(select(1))
    return {"status": "ok", "db": "ok"}


@app.post("/api/ping", dependencies=[Depends(require_token)])
def ping(db: Session = Depends(get_db)):
    """Latency probe: the full request path (auth + database round trip), nothing stored."""
    db.execute(select(1))
    return {"ok": True}


@app.post("/api/measurements", dependencies=[Depends(require_token)])
def ingest(body: MeasurementIn, db: Session = Depends(get_db)):
    hive = _get_hive(db, body.hive_key, create=True)
    hive.last_seen_at = datetime.now(timezone.utc)
    fog = body.fog_verdict or {}
    score = fog.get("fog_score") if isinstance(fog.get("fog_score"), (int, float)) else None
    measurement = Measurement(
        hive_id=hive.id,
        observed_at=datetime.fromtimestamp(body.observed_at_ms / 1000, tz=timezone.utc),
        topic=body.topic, fog_score=score,
        payload={"fields": body.fields, **({"fog_verdict": fog} if fog else {})})
    db.add(measurement)
    db.commit()

    if str(body.topic or "").endswith("/verdict") and isinstance(body.fields.get("f"), list):
        DRIFT.observe(body.hive_key, dict(zip(FEATURE_NAMES, body.fields["f"])))
    got = alert_of(body.topic, body.fields, fog)
    if got:
        telegram_bot.enqueue_alert(hive.id, hive.hive_key, got[0], got[1])
    return {"ok": True, "measurement_id": measurement.id, "hive_id": hive.id}


@app.get("/api/measurements", dependencies=[Depends(require_token)])
def recent_measurements(hive_key: str | None = None, limit: int = Query(20, ge=1, le=200),
                        db: Session = Depends(get_db)):
    q = select(Measurement).join(Hive).order_by(Measurement.observed_at.desc()).limit(limit)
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


# ------------------------------------------------------------- dashboard data
@app.get("/api/overview")
def overview(db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    since = now - timedelta(hours=24)
    with _fog_lock:
        fog = dict(_fog_status)
    model = registry.latest(db)
    return {
        "server_time": now,
        "hives": db.query(func.count(Hive.id)).scalar(),
        "apiaries": db.query(func.count(Apiary.id)).scalar(),
        "measurements_24h": db.query(func.count(Measurement.id))
                                 .filter(Measurement.received_at >= since).scalar(),
        "alerts_24h": db.query(func.count(AlertLog.id))
                         .filter(AlertLog.created_at >= since).scalar(),
        "model": None if model is None else {
            "version": model.version, "file_name": model.file_name,
            "created_at": model.created_at, "metrics": model.metrics},
        "fog": {**fog, "online": bool(fog) and (time.time() - fog.get("_received_at", 0)) < FOG_STALE_S},
        # the rule the Fog runs now (from its heartbeat), the budget it was set for
        "fog_rule": {"threshold": (fog.get("status") or {}).get("alert_threshold"),
                     "threshold_bundled": REFERENCE.get("alert_threshold"),
                     "false_alarms_per_hive_month": REFERENCE.get("false_alarms_per_hive_month_budget")},
        "bot": telegram_status(),
        "drift": {"enabled": DRIFT.enabled,
                  "flagged": [h["hive_key"] for h in DRIFT.status()["hives"] if h["flagged"]]},
    }


@app.get("/api/hives")
def hives(db: Session = Depends(get_db)):
    latest = {}                       # hive id -> newest verdict measurement
    verdicts = (select(Measurement).where(Measurement.topic.like("%/edge/verdict"))
                .order_by(Measurement.observed_at.desc()).limit(1000))
    for m in db.execute(verdicts).scalars():
        latest.setdefault(m.hive_id, m)
    return {"hives": [
        {"hive_key": h.hive_key, "label": h.label, "apiary_id": h.apiary_id,
         "first_seen_at": h.first_seen_at, "last_seen_at": h.last_seen_at,
         "last_verdict": _verdict_view(latest.get(h.id))}
        for h in db.query(Hive).order_by(Hive.hive_key).all()]}


@app.get("/api/hives/{hive_key}/series")
def hive_series(hive_key: str, limit: int = Query(300, ge=2, le=2000),
                db: Session = Depends(get_db)):
    if db.query(Hive.id).filter_by(hive_key=hive_key).one_or_none() is None:
        raise HTTPException(status_code=404, detail="unknown hive")

    def last(suffix):
        q = (select(Measurement).join(Hive)
             .where(Hive.hive_key == hive_key, Measurement.topic.like(f"%{suffix}"))
             .order_by(Measurement.observed_at.desc()).limit(limit))
        return list(reversed(db.execute(q).scalars().all()))

    sensors, verdicts = [], []
    for m in last("/edge/sensors"):
        f = m.payload.get("fields") or {}
        ti = f.get("t_i") or []
        sensors.append({"t": m.observed_at, "w": f.get("w"), "t_center": ti[2] if len(ti) > 2 else None,
                        "t_o": f.get("t_o"), "h": f.get("h")})
    for m in last("/edge/verdict"):
        v = _verdict_view(m)
        v["t"] = v.pop("observed_at")
        verdicts.append(v)
    return {"hive_key": hive_key, "sensors": sensors, "verdicts": verdicts}


@app.get("/api/alerts")
def alerts(limit: int = Query(50, ge=1, le=500), db: Session = Depends(get_db)):
    rows = (db.query(AlertLog).order_by(AlertLog.created_at.desc()).limit(limit)).all()
    return {"alerts": [
        {"id": a.id, "created_at": a.created_at, "cls": a.cls, "message": a.message,
         "recipients": a.recipients,
         "hive_key": a.hive.hive_key if a.hive else None,
         "apiary": a.apiary.name if a.apiary else None} for a in rows]}


@app.get("/api/drift")
def drift():
    return DRIFT.status()


# ------------------------------------------------------------ Fog + model registry
@app.post("/api/fog/status", dependencies=[Depends(require_token)])
def fog_status(body: dict):
    with _fog_lock:
        _fog_status.clear()
        _fog_status.update(status=body, _received_at=time.time())
    return {"ok": True}


@app.get("/api/model/versions")
def model_versions(db: Session = Depends(get_db)):
    rows = db.execute(select(ModelVersion).order_by(ModelVersion.created_at.desc())).scalars().all()
    return {"versions": [{"id": v.id, "version": v.version, "file_name": v.file_name,
                          "metrics": v.metrics, "created_at": v.created_at} for v in rows]}


@app.get("/api/model/latest", dependencies=[Depends(require_token)])
def latest_model(db: Session = Depends(get_db)):
    row = registry.latest(db)
    base = os.path.abspath(MODEL_DIR)
    path = os.path.abspath(os.path.join(base, row.file_name)) if row else base
    if row is None or os.path.commonpath([base, path]) != base or not os.path.exists(path):
        raise HTTPException(status_code=404, detail="no model published yet")
    return FileResponse(path, filename=row.file_name, headers={"X-Model-Version": row.version})


@app.post("/api/model", dependencies=[Depends(require_token)])
async def upload_model(file: UploadFile = File(...), version: str | None = Form(default=None),
                       metrics: str | None = Form(default=None), db: Session = Depends(get_db)):
    """Publish a trained Fog model (ia/train_fog_model.py output): multipart
    form with `file`, optional `version` (registry name) and `metrics` (JSON)."""
    try:
        parsed = json.loads(metrics) if metrics else {}
        if not isinstance(parsed, dict):
            raise ValueError("metrics must be a JSON object")
        name = registry.save_upload(MODEL_DIR, file.filename, await file.read())
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    try:
        row = registry.register_file(db, MODEL_DIR, name, version=version or None, metrics=parsed)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail=f"version already registered: {version}")
    return {"ok": True, "version": row.version, "file_name": row.file_name,
            "sha256": row.metrics.get("sha256")}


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
    out = _apiary_counts(db, apiary)
    out["hives"] = [{"hive_key": h.hive_key, "label": h.label, "last_seen_at": h.last_seen_at}
                    for h in db.query(Hive).filter_by(apiary_id=apiary.id).order_by(Hive.hive_key).all()]
    out["telegram_links"] = [{"chat_id": l.chat_id, "username": l.username, "created_at": l.created_at}
                             for l in apiary.telegram_links]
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


@app.delete("/api/apiaries/{apiary_id}", dependencies=[Depends(require_token)])
def delete_apiary(apiary_id: int, db: Session = Depends(get_db)):
    """Delete an apiary. Its hives are unassigned and stay registered."""
    apiary = db.get(Apiary, apiary_id)
    if apiary is None:
        raise HTTPException(status_code=404, detail="apiary not found")
    for hive in db.query(Hive).filter_by(apiary_id=apiary.id).all():
        hive.apiary_id = None
    db.query(TelegramLink).filter_by(apiary_id=apiary.id).delete()
    db.query(AlertLog).filter_by(apiary_id=apiary.id).update({"apiary_id": None})
    db.delete(apiary)
    db.commit()
    return {"ok": True}


@app.get("/api/apiaries/{apiary_id}/telegram", dependencies=[Depends(require_token)])
def apiary_telegram(apiary_id: int, db: Session = Depends(get_db)):
    if db.get(Apiary, apiary_id) is None:
        raise HTTPException(status_code=404, detail="apiary not found")
    return {"links": [{"chat_id": l.chat_id, "username": l.username, "created_at": l.created_at}
                      for l in db.query(TelegramLink).filter_by(apiary_id=apiary_id).all()]}


@app.post("/api/apiaries/{apiary_id}/telegram/unlink", dependencies=[Depends(require_token)])
def unlink_telegram(apiary_id: int, body: UnlinkIn, db: Session = Depends(get_db)):
    n = db.query(TelegramLink).filter_by(apiary_id=apiary_id, chat_id=body.chat_id).delete()
    db.commit()
    return {"ok": True, "removed": n}


@app.get("/api/telegram/status")
def telegram_status():
    return {"configured": bool(telegram_bot.BOT_TOKEN),
            "bot_username": telegram_bot.bot_username()}


# ------------------------------------------------------------------- dashboard
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
def root():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/ui", include_in_schema=False)
def ui():
    return FileResponse(STATIC_DIR / "index.html")
