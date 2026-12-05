#!/usr/bin/env python3
"""
SwarmSense fog service (Docker container).

Roles (spec 4.1, Fog layer):
  * subscribe Edge telemetry + escalations over MQTT (E5)
  * heavier inference: multi-hive fusion / peer-relative anomaly score
    (model_fog.joblib trained by ia/, ONNX acceptable too)
  * buffer to SQLite when the Cloud is unreachable (robustness, F.7)
  * forward measurements + verdicts to the Cloud over HTTPS REST (E5)
  * publish verdicts back on .../fog/verdict; OTA-sim model params on
    .../edge/commande/model (retained)

This is intentionally small and dependency-light: paho-mqtt + requests + joblib.
"""
import collections
import json
import os
import sqlite3
import ssl
import time

import joblib
import numpy as np
import paho.mqtt.client as mqtt
import requests

MQTT_HOST = os.environ.get("MQTT_HOST", "localhost")
MQTT_PORT = int(os.environ.get("MQTT_PORT", "1883"))
MQTT_USER = os.environ.get("MQTT_USER", "fog25")
MQTT_PASSWORD = os.environ.get("MQTT_PASSWORD", "")
MQTT_TLS = os.environ.get("MQTT_TLS", "0") == "1"
MQTT_CA_FILE = os.environ.get("MQTT_CA_FILE", "")   # CA bundle for TLS (E5)
CLOUD_URL = os.environ.get("CLOUD_URL", "http://localhost:8000")
SQLITE_PATH = os.environ.get("SQLITE_PATH", "fog.db")
MODEL_PATH = os.environ.get("MODEL_PATH", "model_fog.joblib")
TEAM_PREFIX = os.environ.get("TEAM_PREFIX", "m2i2a/equipe25")

FEATURES = ["w_step_kg", "w_slope_kgh", "grad_cm_mean", "grad_cm_var",
            "t_center_mean", "t_out_mean", "h_mean", "hour_frac"]

model = None
bundle_features = list(FEATURES) + ["peer_dev_w", "peer_dev_grad", "peer_dev_slope"]
if os.path.exists(MODEL_PATH):
    _bundle = joblib.load(MODEL_PATH)
    if isinstance(_bundle, dict):
        model = _bundle.get("model")
        bundle_features = list(_bundle.get("features", bundle_features))
    else:
        model = _bundle

# rolling per-hive state for window features + peer-relative comparison
recent = collections.defaultdict(collections.deque)   # hive -> [(ts, w, grad, slope)]
PEER_WINDOW = 60
db = sqlite3.connect(SQLITE_PATH, check_same_thread=False)
db.execute("""CREATE TABLE IF NOT EXISTS spool(
    ts INTEGER, topic TEXT, payload TEXT, forwarded INTEGER DEFAULT 0)""")
db.commit()


def _derive_features(payload: dict) -> dict:
    """Build the model feature vector from an edge message.

    * edge-computed window features, when present (payload['features']),
    * otherwise derived here from the raw telemetry (rolling window),
    * plus live peer-relative deviations vs the other hives of the apiary.
    """
    hive = str(payload.get("key", payload.get("team", "?")))
    ts = int(payload.get("ts", time.time() * 1000))
    f = dict(payload.get("features", {}))

    if "t_i" in payload and len(payload["t_i"]) >= 5:
        ti = [float(v) for v in payload["t_i"]]
        f.setdefault("grad_cm_mean", ti[2] - 0.5 * (ti[0] + ti[4]))
        f.setdefault("t_center_mean", ti[2])
    if "w" in payload:
        f.setdefault("w_step_kg", 0.0)
    f.setdefault("w_slope_kgh", 0.0)
    f.setdefault("grad_cm_var", 0.0)
    f.setdefault("t_out_mean", float(payload.get("t_o", 0.0)))
    f.setdefault("h_mean", float(payload.get("h", 0.0)))
    f.setdefault("hour_frac", (time.gmtime(ts / 1000).tm_hour) / 24.0)

    recent[hive].append((ts, float(payload.get("w", 0.0)),
                         f.get("grad_cm_mean", 0.0)))
    while len(recent[hive]) > PEER_WINDOW:
        recent[hive].popleft()

    ws = [r[1] for r in recent[hive]]
    if len(ws) >= 2:
        f["w_step_kg"] = max(ws) - min(ws)
        f["w_slope_kgh"] = (ws[-1] - ws[0]) / max((ts - recent[hive][0][0]) / 3.6e6, 1e-6)

    # peer-relative deviation vs apiary medians (innovation #2)
    def step_of(h):
        w = [r[1] for r in recent[h]]
        return (max(w) - min(w)) if len(w) >= 2 else 0.0

    def peer_dev(own, per_hive_fn):
        peers = [per_hive_fn(h) for h in recent if h != hive and recent[h]]
        return own - float(np.median(peers)) if peers else 0.0

    f["peer_dev_w"] = peer_dev(f.get("w_step_kg", 0.0), step_of)
    f["peer_dev_grad"] = peer_dev(f.get("grad_cm_mean", 0.0),
                                  lambda h: recent[h][-1][2])
    f["peer_dev_slope"] = f.get("w_slope_kgh", 0.0)
    return f


def peer_relative_score(payload: dict) -> float:
    if model is None:
        return 0.0
    f = _derive_features(payload)
    x = np.array([[f.get(name, 0.0) for name in bundle_features]])
    return float(model.predict_proba(x)[0].max())


def forward_cloud(payload: dict) -> bool:
    try:
        r = requests.post(f"{CLOUD_URL}/api/measurements", json=payload, timeout=5)
        return r.ok
    except requests.RequestException:
        return False


def on_message(client, userdata, msg):
    print(f"[fog] RAW msg {msg.topic} {len(msg.payload)}B", flush=True)
    try:
        _handle_message(client, msg)
    except Exception:                                # never kill paho's network thread
        import traceback
        print(f"[fog] handler error on {msg.topic}:", flush=True)
        traceback.print_exc()


def _handle_message(client, msg):
    try:
        d = json.loads(msg.payload)
    except (ValueError, TypeError):
        print(f"[fog] non-JSON message on {msg.topic}, ignored")
        return

    ts = int(d.get("ts", time.time() * 1000))
    db.execute("INSERT INTO spool(ts, topic, payload) VALUES (?, ?, ?)",
               (ts, msg.topic, json.dumps(d)))
    db.commit()

    # verdict back to the edge / dashboards
    score = peer_relative_score(d)
    verdict = {"ts": ts, "topic": msg.topic, "anomaly_score": round(score, 3),
               "model": "fog" if model is not None else "fallback"}
    client.publish(f"{TEAM_PREFIX}/fog/verdict", json.dumps(verdict))

    # forward to cloud (REST) or keep spooled
    if forward_cloud({**d, "fog_verdict": verdict}):
        db.execute("UPDATE spool SET forwarded=1 WHERE ts=? AND topic=?", (ts, msg.topic))
        db.commit()
    else:
        print("[fog] cloud unreachable -> buffered in sqlite")


def flush_spool(client):
    """Retry buffered rows when the Cloud comes back."""
    for ts, topic, payload in db.execute(
            "SELECT ts, topic, payload FROM spool WHERE forwarded=0 LIMIT 200"):
        if forward_cloud(json.loads(payload)):
            db.execute("UPDATE spool SET forwarded=1 WHERE ts=? AND topic=?", (ts, topic))
    db.commit()


def main():
    print(f"[fog] starting, broker={MQTT_HOST}:{MQTT_PORT}, cloud={CLOUD_URL}, "
          f"model={'yes' if model is not None else 'no'}", flush=True)
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    if MQTT_USER:
        client.username_pw_set(MQTT_USER, MQTT_PASSWORD)
    if MQTT_TLS:
        client.tls_set(ca_certs=MQTT_CA_FILE or None,
                       tls_version=ssl.PROTOCOL_TLS_CLIENT)
    client.on_message = on_message
    client.on_connect = lambda *a: print('TRACE on_connect', a[3] if len(a)>3 else '?', flush=True)
    client.on_disconnect = lambda *a: print('TRACE on_disconnect', a[3] if len(a)>3 else '?', flush=True)
    client.on_subscribe = lambda *a: print('TRACE on_subscribe', a[3] if len(a)>3 else '?', flush=True)
    client.connect(MQTT_HOST, MQTT_PORT, keepalive=60)
    res = client.subscribe(f"{TEAM_PREFIX}/edge/#")
    print(f"[fog] subscribe result: {res}", flush=True)
    print(f"[fog] subscribed {TEAM_PREFIX}/edge/# -> {CLOUD_URL}", flush=True)

    last_flush = 0.0
    client.loop_start()
    while True:
        if time.time() - last_flush > 30:
            flush_spool(client)
            last_flush = time.time()
        time.sleep(1)


if __name__ == "__main__":
    main()
