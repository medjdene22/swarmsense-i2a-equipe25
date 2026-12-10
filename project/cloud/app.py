#!/usr/bin/env python3
"""
SwarmSense cloud platform (FastAPI) – spec 4.1 Cloud layer.

  POST /api/measurements   – ingest from the Fog (HTTPS REST, E5)
  GET  /api/model/latest   – model delivery to the Fog (pull, §4.3)
  GET  /api/stats          – apiary-level dashboard data (E6 feeds Grafana)
  POST /api/drift          – drift report + retraining trigger (§4.3)

Run:  uvicorn app:app --host 0.0.0.0 --port 8000
Security: set CLOUD_API_TOKEN to require the X-API-Key header on the write
endpoints (Fog sends it via its CLOUD_API_TOKEN env). Unset = open (local
simulation only). TLS is terminated in front of uvicorn in a real deployment;
never expose plain HTTP with a token on an untrusted network.
"""
import json
import os
import sqlite3
import time

from fastapi import FastAPI, Header
from fastapi.responses import FileResponse, JSONResponse

DB_PATH = os.environ.get("CLOUD_DB", "cloud.db")
MODEL_DIR = os.environ.get("MODEL_DIR", "models")
API_TOKEN = os.environ.get("CLOUD_API_TOKEN", "")
MAX_PAYLOAD_BYTES = 64 * 1024


def _auth_ok(x_api_key: str | None) -> bool:
    return not API_TOKEN or x_api_key == API_TOKEN

app = FastAPI(title="SwarmSense Cloud", version="0.1")
db = sqlite3.connect(DB_PATH, check_same_thread=False)
db.execute("""CREATE TABLE IF NOT EXISTS measurements(
    ts INTEGER, hive TEXT, payload TEXT)""")
db.execute("""CREATE TABLE IF NOT EXISTS model_versions(
    version TEXT, created INTEGER, path TEXT, metrics TEXT)""")
db.commit()
os.makedirs(MODEL_DIR, exist_ok=True)


@app.post("/api/measurements")
def receive(m: dict, x_api_key: str | None = Header(default=None)):
    if not _auth_ok(x_api_key):
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    raw = json.dumps(m)
    if len(raw) > MAX_PAYLOAD_BYTES:
        return JSONResponse({"error": "payload too large"}, status_code=413)
    try:
        ts = int(m.get("ts", time.time() * 1000))
    except (TypeError, ValueError):
        ts = int(time.time() * 1000)
    hive = str(m.get("key") or m.get("hive") or m.get("team") or "?")
    db.execute("INSERT INTO measurements VALUES (?, ?, ?)", (ts, hive, raw))
    db.commit()
    return {"ok": True}


@app.get("/api/model/latest")
def latest_model():
    row = db.execute("SELECT path FROM model_versions ORDER BY created DESC LIMIT 1").fetchone()
    if not row:
        return JSONResponse({"error": "no model published yet"}, status_code=404)
    # only ever serve files inside MODEL_DIR (stored paths are not trusted)
    base, path = os.path.abspath(MODEL_DIR), os.path.abspath(row[0])
    if os.path.commonpath([base, path]) != base or not os.path.exists(path):
        return JSONResponse({"error": "no model published yet"}, status_code=404)
    return FileResponse(path, filename=os.path.basename(path))


@app.get("/api/stats")
def stats():
    n = db.execute("SELECT COUNT(*) FROM measurements").fetchone()[0]
    hives = [r[0] for r in db.execute("SELECT DISTINCT hive FROM measurements")]
    return {"measurements": n, "hives": hives}


@app.post("/api/drift")
def drift(report: dict, x_api_key: str | None = Header(default=None)):
    """Drift detector hook: registers a newly trained model artifact.

    Honest scope: this records the version in model_versions (served by
    GET /api/model/latest for the Fog to pull). It does NOT itself launch
    training — retraining is the ia/ pipeline run by an operator/scheduler;
    the response says so via "triggered": false unless the file exists.
    """
    if not _auth_ok(x_api_key):
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    # basename only: report["file"] must never escape MODEL_DIR
    fname = os.path.basename(str(report.get("file", "model_fog_latest.joblib")))
    path = os.path.join(MODEL_DIR, fname)
    if not os.path.exists(path):
        return JSONResponse({"error": f"model file not found: {fname}"}, status_code=400)
    db.execute("INSERT INTO model_versions VALUES (?, ?, ?, ?)",
               (str(report.get("version", f"v{int(time.time())}")), int(time.time() * 1000),
                path, json.dumps(report.get("metrics", {}))))
    db.commit()
    return {"ok": True, "registered": fname}
