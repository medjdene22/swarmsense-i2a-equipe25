"""Model registry: which trained Fog model the Fog service should run.

A registry row points at a file in MODEL_DIR. The Fog polls GET /api/model/latest
and hot-reloads whenever the artifact's SHA-256 changes (spec 4.3 deployment
and model life cycle, F.5 step 4).
"""
import hashlib
import os
import re

from sqlalchemy import func, select

from models import ModelVersion

MAX_UPLOAD_BYTES = 50 * 1024 * 1024


def file_sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def register_file(session, model_dir, file_name, version=None, metrics=None):
    """Record a model file that already sits in MODEL_DIR."""
    if version is None:
        used = [int(m.group(1)) for v, in session.query(ModelVersion.version).all()
                if (m := re.fullmatch(r"v(\d+)", v))]
        version = f"v{max(used, default=0) + 1}"
    sha = file_sha(os.path.join(model_dir, file_name))
    row = ModelVersion(version=version, file_name=file_name, metrics=metrics or {})
    row.metrics = {**(metrics or {}), "sha256": sha}
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def register_bundled(session, model_dir):
    """First start with an empty registry: publish the model shipped with the
    repository as v1, so the Fog can pull it."""
    if session.query(ModelVersion).first() is not None:
        return None
    candidates = sorted(f for f in os.listdir(model_dir) if f.endswith(".joblib"))
    if not candidates:
        return None
    return register_file(session, model_dir, candidates[0], version="v1",
                         metrics={"source": "bundled with the repository"})


def save_upload(model_dir, filename, data):
    """Store an uploaded model; returns the stored file name. A published file
    is never overwritten: a second upload with the same name gets -2, -3, ..."""
    name = os.path.basename(filename or "")
    if not name.endswith(".joblib"):
        raise ValueError("the model file must be named *.joblib")
    if len(data) > MAX_UPLOAD_BYTES:
        raise ValueError("model file larger than 50 MB")
    stem, target, n = name[:-len(".joblib")], os.path.join(model_dir, name), 1
    while os.path.exists(target):
        n += 1
        target = os.path.join(model_dir, f"{stem}-{n}.joblib")
    with open(target, "wb") as f:
        f.write(data)
    return os.path.basename(target)


def latest(session):
    return session.execute(
        select(ModelVersion).order_by(ModelVersion.created_at.desc()).limit(1)).scalars().first()
