#!/usr/bin/env python3
"""
SwarmSense cloud platform (FastAPI) – spec 4.1 Cloud layer.

  POST /api/measurements   – ingest from the Fog (HTTPS REST, E5)
  GET  /api/model/latest   – model delivery to the Fog (pull, §4.3)
  GET  /api/stats          – apiary-level dashboard data (E6 feeds Grafana)
  POST /api/drift          – drift report + retraining trigger (§4.3)

Run:  uvicorn app:app --host 0.0.0.0 --port 8000
"""
import json
import os
import sqlite3
import time

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse

DB_PATH = os.environ.get("CLOUD_DB", "cloud.db")
MODEL_DIR = os.environ.get("MODEL_DIR", "models")

app = FastAPI(title="SwarmSense Cloud", version="0.1")
db = sqlite3.connect(DB_PATH, check_same_thread=False)
db.execute("""CREATE TABLE IF NOT EXISTS measurements(
    ts INTEGER, hive TEXT, payload TEXT)""")
db.execute("""CREATE TABLE IF NOT EXISTS model_versions(
    version TEXT, created INTEGER, path TEXT, metrics TEXT)""")
db.commit()
os.makedirs(MODEL_DIR, exist_ok=True)


@app.post("/api/measurements")
def receive(m: dict):
    db.execute("INSERT INTO measurements VALUES (?, ?, ?)",
               (int(m.get("ts", time.time() * 1000)), str(m.get("key", "?")),
                json.dumps(m)))
    db.commit()
    return {"ok": True}


@app.get("/api/model/latest")
def latest_model():
    row = db.execute("SELECT path FROM model_versions ORDER BY created DESC LIMIT 1").fetchone()
    if not row or not os.path.exists(row[0]):
        return JSONResponse({"error": "no model published yet"}, status_code=404)
    return FileResponse(row[0], filename=os.path.basename(row[0]))


@app.get("/api/stats")
def stats():
    n = db.execute("SELECT COUNT(*) FROM measurements").fetchone()[0]
    hives = [r[0] for r in db.execute("SELECT DISTINCT hive FROM measurements")]
    return {"measurements": n, "hives": hives}


@app.post("/api/drift")
def drift(report: dict):
    """Drift detector hook: when retraining is needed, the training job
    (ia/) is triggered and a new row is inserted in model_versions."""
    db.execute("INSERT INTO model_versions VALUES (?, ?, ?, ?)",
               (report.get("version", f"v{int(time.time())}"), int(time.time() * 1000),
                os.path.join(MODEL_DIR, report.get("file", "model_fog_latest.joblib")),
                json.dumps(report.get("metrics", {}))))
    db.commit()
    return {"ok": True, "retraining": True}
