"""Public read endpoints: health, dashboard data (overview/hives/series/alerts),
drift flags and bot status. No token: reads are open, writes are not."""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

import registry
import telegram_bot
from db import get_db
from helpers import count_rows, verdict_view
from models import AlertLog, Apiary, Hive, Measurement
from security import require_read_auth
from state import DRIFT, FOG_STATUS, REFERENCE

router = APIRouter(tags=["dashboard"])  # health (public)
protected = APIRouter(dependencies=[Depends(require_read_auth)])  # everything below needs login or token


@router.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(select(1))
    return {"status": "ok", "db": "ok"}


@protected.get("/api/stats")
def stats(db: Session = Depends(get_db)):
    return {
        "measurements": count_rows(db, Measurement),
        "hives": [r[0] for r in db.execute(select(Hive.hive_key).order_by(Hive.hive_key)).scalars().all()],
        "hive_count": count_rows(db, Hive),
        "apiaries": count_rows(db, Apiary),
        "alerts": count_rows(db, AlertLog),
    }


@protected.get("/api/overview")
def overview(db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    since = now - timedelta(hours=24)
    fog = FOG_STATUS.snapshot()
    model = registry.latest(db)
    return {
        "server_time": now,
        "hives": count_rows(db, Hive),
        "apiaries": count_rows(db, Apiary),
        "measurements_24h": db.scalar(select(func.count(Measurement.id))
                                      .filter(Measurement.received_at >= since)),
        "alerts_24h": db.scalar(select(func.count(AlertLog.id))
                                 .filter(AlertLog.created_at >= since)),
        "model": None if model is None else {
            "version": model.version, "file_name": model.file_name,
            "created_at": model.created_at, "metrics": model.metrics},
        "fog": {**fog, "online": FOG_STATUS.online()},
        # the rule the Fog runs now (from its heartbeat), the budget it was set for
        "fog_rule": {"threshold": (fog.get("status") or {}).get("alert_threshold"),
                     "threshold_bundled": REFERENCE.get("alert_threshold"),
                     "false_alarms_per_hive_month": REFERENCE.get("false_alarms_per_hive_month_budget")},
        "bot": telegram_status(),
        "drift": {"enabled": DRIFT.enabled,
                  "flagged": [h["hive_key"] for h in DRIFT.status()["hives"] if h["flagged"]]},
    }


@protected.get("/api/hives")
def hives(db: Session = Depends(get_db)):
    latest = {}                       # hive id -> newest verdict measurement
    verdicts = (select(Measurement).where(Measurement.topic.like("%/edge/verdict"))
                .order_by(Measurement.observed_at.desc()).limit(1000))
    for m in db.execute(verdicts).scalars():
        latest.setdefault(m.hive_id, m)
    return {"hives": [
        {"hive_key": h.hive_key, "label": h.label, "apiary_id": h.apiary_id,
         "first_seen_at": h.first_seen_at, "last_seen_at": h.last_seen_at,
         "last_verdict": verdict_view(latest.get(h.id))}
        for h in db.execute(select(Hive).order_by(Hive.hive_key)).scalars().all()]}


@protected.get("/api/hives/{hive_key}/series")
def hive_series(hive_key: str, limit: int = Query(300, ge=2, le=2000),
                db: Session = Depends(get_db)):
    if db.scalar(select(Hive.id).filter_by(hive_key=hive_key)) is None:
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
        v = verdict_view(m)
        v["t"] = v.pop("observed_at")
        verdicts.append(v)
    return {"hive_key": hive_key, "sensors": sensors, "verdicts": verdicts}


@protected.get("/api/alerts")
def alerts(limit: int = Query(50, ge=1, le=500), db: Session = Depends(get_db)):
    rows = db.execute(
        select(AlertLog).order_by(AlertLog.created_at.desc()).limit(limit)).scalars().all()
    return {"alerts": [
        {"id": a.id, "created_at": a.created_at, "cls": a.cls, "message": a.message,
         "recipients": a.recipients,
         "hive_key": a.hive.hive_key if a.hive else None,
         "apiary": a.apiary.name if a.apiary else None} for a in rows]}


@protected.get("/api/drift")
def drift():
    return DRIFT.status()


@protected.get("/api/telegram/status")
def telegram_status():
    return {"configured": bool(telegram_bot.BOT_TOKEN),
            "bot_username": telegram_bot.bot_username()}


router.include_router(protected)
