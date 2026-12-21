"""Ingest endpoints: Fog measurements in, Fog heartbeat in (token-protected writes)."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

import telegram_bot
from db import get_db
from drift import FEATURE_NAMES
from helpers import VERDICT_TOPIC_SUFFIX, alert_of, get_hive
from models import Hive, Measurement
from schemas import MeasurementIn
from security import require_token
from state import DRIFT, FOG_STATUS

router = APIRouter(tags=["ingest"])


@router.post("/api/ping", dependencies=[Depends(require_token)])
def ping(db: Session = Depends(get_db)):
    """Latency probe: the full request path (auth + database round trip), nothing stored."""
    db.execute(select(1))
    return {"ok": True}


@router.post("/api/measurements", dependencies=[Depends(require_token)])
def ingest(body: MeasurementIn, db: Session = Depends(get_db)):
    hive = get_hive(db, body.hive_key, create=True)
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

    if str(body.topic or "").endswith(VERDICT_TOPIC_SUFFIX) and isinstance(body.fields.get("f"), list):
        DRIFT.observe(body.hive_key, dict(zip(FEATURE_NAMES, body.fields["f"])))
    got = alert_of(body.topic, body.fields, fog)
    if got:
        telegram_bot.enqueue_alert(hive.id, hive.hive_key, got[0], got[1])
    return {"ok": True, "measurement_id": measurement.id, "hive_id": hive.id}


@router.get("/api/measurements", dependencies=[Depends(require_token)])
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


@router.post("/api/fog/status", dependencies=[Depends(require_token)])
def fog_status(body: dict):
    FOG_STATUS.update(body)
    return {"ok": True}
