"""Shared Cloud helpers: hive/apiary lookups, counts, verdict views, alert rule."""
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from models import Apiary, Hive, Measurement, TelegramLink

VERDICT_TOPIC_SUFFIX = "/verdict"     # Edge window carrying the 8 features (+ Fog verdict)
ALERTS_TOPIC_SUFFIX = "/alerts"       # Edge local alert (retained)


def count_rows(db: Session, model) -> int:
    return db.scalar(select(func.count(model.id))) or 0


def get_hive(db: Session, hive_key: str, create: bool = False) -> Hive | None:
    hive = db.scalar(select(Hive).filter_by(hive_key=hive_key))
    if hive is None and create:
        hive = Hive(hive_key=hive_key)
        db.add(hive)
        db.flush()
    return hive


def get_apiary_or_404(db: Session, apiary_id: int) -> Apiary:
    apiary = db.get(Apiary, apiary_id)
    if apiary is None:
        raise HTTPException(status_code=404, detail="apiary not found")
    return apiary


def apiary_counts(db: Session, apiary: Apiary) -> dict:
    return {
        "id": apiary.id, "name": apiary.name, "link_code": apiary.link_code,
        "created_at": apiary.created_at,
        "hive_count": db.scalar(select(func.count(Hive.id)).filter_by(apiary_id=apiary.id)),
        "telegram_link_count": db.scalar(
            select(func.count(TelegramLink.id)).filter_by(apiary_id=apiary.id)),
    }


def verdict_view(m: Measurement | None):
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
    if str(topic or "").endswith(ALERTS_TOPIC_SUFFIX):
        cls = str(fields.get("class") or fields.get("cls") or "alert")
        return cls, str(fields.get("explain") or "").strip()
    if str(topic or "").endswith(VERDICT_TOPIC_SUFFIX) and fog.get("fog_alert"):
        return fog.get("fog_class") or "swarm", (
            f"Fog model: P(swarm window) = {fog.get('fog_score')}; "
            f"Edge: {fields.get('abnormal')}/{fields.get('n_trees')} trees vote abnormal")
    return None
