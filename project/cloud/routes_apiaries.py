"""Apiary management (all token-protected): apiaries, hive assignment,
Telegram chat links."""
import secrets

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from db import get_db
from helpers import apiary_counts, get_apiary_or_404, get_hive
from models import AlertLog, Apiary, Hive, TelegramLink
from schemas import ApiaryIn, HiveAssignIn, UnlinkIn
from security import require_token

router = APIRouter(tags=["apiaries"], dependencies=[Depends(require_token)])


@router.post("/api/apiaries")
def create_apiary(body: ApiaryIn, db: Session = Depends(get_db)):
    apiary = Apiary(name=body.name.strip(), link_code=secrets.token_hex(4).upper())
    db.add(apiary)
    db.commit()
    db.refresh(apiary)
    return {"id": apiary.id, "name": apiary.name, "link_code": apiary.link_code}


@router.get("/api/apiaries")
def list_apiaries(db: Session = Depends(get_db)):
    rows = db.execute(select(Apiary).order_by(Apiary.id)).scalars().all()
    return {"apiaries": [apiary_counts(db, a) for a in rows]}


@router.get("/api/apiaries/{apiary_id}")
def get_apiary(apiary_id: int, db: Session = Depends(get_db)):
    apiary = get_apiary_or_404(db, apiary_id)
    out = apiary_counts(db, apiary)
    out["hives"] = [{"hive_key": h.hive_key, "label": h.label, "last_seen_at": h.last_seen_at}
                    for h in db.execute(select(Hive).filter_by(apiary_id=apiary.id)
                                        .order_by(Hive.hive_key)).scalars().all()]
    out["telegram_links"] = [{"chat_id": l.chat_id, "username": l.username, "created_at": l.created_at}
                             for l in apiary.telegram_links]
    return out


@router.post("/api/apiaries/{apiary_id}/hives")
def assign_hive(apiary_id: int, body: HiveAssignIn, db: Session = Depends(get_db)):
    get_apiary_or_404(db, apiary_id)
    hive = get_hive(db, body.hive_key, create=True)
    hive.apiary_id = apiary_id
    if body.label:
        hive.label = body.label
    db.commit()
    return {"ok": True, "hive_key": hive.hive_key, "apiary_id": apiary_id}


@router.delete("/api/apiaries/{apiary_id}/hives/{hive_key}")
def unassign_hive(apiary_id: int, hive_key: str, db: Session = Depends(get_db)):
    hive = db.scalar(select(Hive).filter_by(hive_key=hive_key, apiary_id=apiary_id))
    if hive is None:
        raise HTTPException(status_code=404, detail="hive not assigned to this apiary")
    hive.apiary_id = None
    db.commit()
    return {"ok": True}


@router.delete("/api/apiaries/{apiary_id}")
def delete_apiary(apiary_id: int, db: Session = Depends(get_db)):
    """Delete an apiary. Its hives are unassigned and stay registered."""
    apiary = get_apiary_or_404(db, apiary_id)
    for hive in db.execute(select(Hive).filter_by(apiary_id=apiary.id)).scalars().all():
        hive.apiary_id = None
    db.execute(delete(TelegramLink).where(TelegramLink.apiary_id == apiary.id))
    db.execute(update(AlertLog).where(AlertLog.apiary_id == apiary.id).values(apiary_id=None))
    db.delete(apiary)
    db.commit()
    return {"ok": True}


@router.get("/api/apiaries/{apiary_id}/telegram")
def apiary_telegram(apiary_id: int, db: Session = Depends(get_db)):
    get_apiary_or_404(db, apiary_id)
    return {"links": [{"chat_id": l.chat_id, "username": l.username, "created_at": l.created_at}
                      for l in db.execute(select(TelegramLink)
                                          .filter_by(apiary_id=apiary_id)).scalars().all()]}


@router.post("/api/apiaries/{apiary_id}/telegram/unlink")
def unlink_telegram(apiary_id: int, body: UnlinkIn, db: Session = Depends(get_db)):
    result = db.execute(delete(TelegramLink)
                        .where(TelegramLink.apiary_id == apiary_id,
                               TelegramLink.chat_id == body.chat_id))
    db.commit()
    return {"ok": True, "removed": result.rowcount}
