"""Model registry endpoints: list versions (public), pull latest (Fog, token),
publish a trained model (token)."""
import json
import os

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import registry
from config import settings
from db import get_db
from models import ModelVersion
from security import require_auth

router = APIRouter(tags=["model-registry"])


@router.get("/api/model/versions")
def model_versions(db: Session = Depends(get_db)):
    rows = db.execute(select(ModelVersion).order_by(ModelVersion.created_at.desc())).scalars().all()
    return {"versions": [{"id": v.id, "version": v.version, "file_name": v.file_name,
                          "metrics": v.metrics, "created_at": v.created_at} for v in rows]}


@router.get("/api/model/latest", dependencies=[Depends(require_auth)])
def latest_model(db: Session = Depends(get_db)):
    row = registry.latest(db)
    base = os.path.abspath(settings.model_dir)
    path = os.path.abspath(os.path.join(base, row.file_name)) if row else base
    if row is None or os.path.commonpath([base, path]) != base or not os.path.exists(path):
        raise HTTPException(status_code=404, detail="no model published yet")
    return FileResponse(path, filename=row.file_name, headers={"X-Model-Version": row.version})


@router.post("/api/model", dependencies=[Depends(require_auth)])
async def upload_model(file: UploadFile = File(...), version: str | None = Form(default=None),
                       metrics: str | None = Form(default=None), db: Session = Depends(get_db)):
    """Publish a trained Fog model (ia/train_fog_model.py output): multipart
    form with `file`, optional `version` (registry name) and `metrics` (JSON)."""
    async def chunks():
        while chunk := await file.read(1024 * 1024):
            yield chunk

    try:
        parsed = json.loads(metrics) if metrics else {}
        if not isinstance(parsed, dict):
            raise ValueError("metrics must be a JSON object")
        name = await registry.save_upload_stream(settings.model_dir, file.filename, chunks())
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    try:
        row = registry.register_file(db, settings.model_dir, name, version=version or None, metrics=parsed)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail=f"version already registered: {version}")
    return {"ok": True, "version": row.version, "file_name": row.file_name,
            "sha256": row.metrics.get("sha256")}
