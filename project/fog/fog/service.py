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
CLOUD_API_TOKEN = os.environ.get("CLOUD_API_TOKEN", "")  # X-API-Key, optional (cloud enforces only if set)
INFLUX_URL = os.environ.get("INFLUX_URL", "")            # e.g. http://influxdb:8086 (Grafana path, optional)
INFLUX_DB = os.environ.get("INFLUX_DB", "swarmsense")
SQLITE_PATH = os.environ.get("SQLITE_PATH", "fog.db")
MODEL_PATH = os.environ.get("MODEL_PATH", "model_fog.joblib")
TEAM_PREFIX = os.environ.get("TEAM_PREFIX", "m2i2a/equipe25")
OTA_SAMPLE_MS = os.environ.get("OTA_SAMPLE_MS", "")      # if set, publish retained OTA-sim config on connect
MODEL_POLL_INTERVAL_S = float(os.environ.get("MODEL_POLL_INTERVAL_S", "300"))  # 0 = disable cloud pull

FEATURES = ["w_step_kg", "w_slope_kgh", "grad_cm_mean", "grad_cm_var",
            "t_center_mean", "t_out_mean", "h_mean", "hour_frac"]

model = None
imputer = None
bundle_features = list(FEATURES) + ["peer_dev_w", "peer_dev_grad", "peer_dev_slope"]
_model_sha = None


def _file_sha(path):
    import hashlib
    try:
        return hashlib.sha256(open(path, "rb").read()).hexdigest()
    except OSError:
        return None


if os.path.exists(MODEL_PATH):
    _bundle = joblib.load(MODEL_PATH)
    if isinstance(_bundle, dict):
        model = _bundle.get("model")
        bundle_features = list(_bundle.get("features", bundle_features))
        imputer = _bundle.get("imputer")   # training used median imputation; runtime must match
    else:
        model = _bundle
    _model_sha = _file_sha(MODEL_PATH)

# rolling per-hive state for window features + peer-relative comparison
recent = collections.defaultdict(collections.deque)   # hive -> [(ts, w, grad, slope)]
PEER_WINDOW = 60
db = sqlite3.connect(SQLITE_PATH, check_same_thread=False)
db.execute("""CREATE TABLE IF NOT EXISTS spool(
    ts INTEGER, topic TEXT, payload TEXT, forwarded INTEGER DEFAULT 0)""")
db.commit()


def _f(v, default=0.0) -> float:
    """Safe float: telemetry from heterogeneous nodes may carry nulls/strings."""
    try:
        x = float(v)
        return x if x == x else default  # NaN guard
    except (TypeError, ValueError):
        return default


def _derive_features(payload: dict) -> dict:
    """Build the model feature vector from an edge message.

    * edge-computed window features, when present (payload['features']),
    * otherwise derived here from the raw telemetry (rolling window),
    * plus live peer-relative deviations vs the other hives of the apiary.
    """
    hive = str(payload.get("key") or payload.get("hive") or payload.get("team", "?"))
    try:
        ts = int(payload.get("ts", time.time() * 1000))
    except (TypeError, ValueError):
        ts = int(time.time() * 1000)
    f = dict(payload.get("features", {}))

    if "t_i" in payload and len(payload["t_i"]) >= 5:
        ti = [_f(v) for v in payload["t_i"]]
        f.setdefault("grad_cm_mean", ti[2] - 0.5 * (ti[0] + ti[4]))
        f.setdefault("t_center_mean", ti[2])
    if "w" in payload:
        f.setdefault("w_step_kg", 0.0)
    f.setdefault("w_slope_kgh", 0.0)
    f.setdefault("grad_cm_var", 0.0)
    f.setdefault("t_out_mean", _f(payload.get("t_o", 0.0)))
    f.setdefault("h_mean", _f(payload.get("h", 0.0)))
    if "hour_frac" not in f:
        # Edge sends epoch-ms when its NTP clock is synced, else millis() uptime.
        # millis() must NOT be fed to gmtime() (bogus hour feature) -> neutral 0.5,
        # the same value the firmware uses before NTP sync.
        f["hour_frac"] = (time.gmtime(ts / 1000).tm_hour / 24.0
                          if ts >= 946_684_800_000 else 0.5)

    recent[hive].append((ts, _f(payload.get("w", 0.0)),
                         _f(f.get("grad_cm_mean", 0.0)), 0.0))
    while len(recent[hive]) > PEER_WINDOW:
        recent[hive].popleft()

    ws = [r[1] for r in recent[hive]]
    if len(ws) >= 2:
        f["w_step_kg"] = max(ws) - min(ws)
        f["w_slope_kgh"] = (ws[-1] - ws[0]) / max((ts - recent[hive][0][0]) / 3.6e6, 1e-6)
    # remember own slope so peers' slopes can be compared like-for-like
    r_ts, r_w, r_g, _ = recent[hive][-1]
    recent[hive][-1] = (r_ts, r_w, r_g, f.get("w_slope_kgh", 0.0))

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
    f["peer_dev_slope"] = peer_dev(f.get("w_slope_kgh", 0.0),
                                   lambda h: recent[h][-1][3])
    return f


def score_and_features(payload: dict):
    """Return (anomaly_score, feature_dict). Applies the bundle imputer — the
    HGB was trained on median-imputed features, raw NaNs/zeros would skew it."""
    f = _derive_features(payload)
    if model is None:
        return 0.0, f
    x = np.array([[f.get(name, np.nan) for name in bundle_features]], dtype=float)
    if imputer is not None:
        x = imputer.transform(x)
    return float(model.predict_proba(x)[0].max()), f


def peer_relative_score(payload: dict) -> float:
    return score_and_features(payload)[0]


def cloud_body(enriched: dict, topic: str | None = None) -> dict:
    """Build the Cloud ingest v2 envelope (PostgreSQL cloud, 2026-12-14):
    {hive_key, observed_at_ms, topic, fields:{device payload}, fog_verdict}."""
    fields = {k: v for k, v in enriched.items() if k != "fog_verdict"}
    try:
        ts = int(enriched.get("ts", time.time() * 1000))
    except (TypeError, ValueError):
        ts = int(time.time() * 1000)
    return {
        "hive_key": str(enriched.get("key") or enriched.get("hive")
                        or enriched.get("team") or "?"),
        # device millis() uptime is not a wall clock: stamp receipt time instead
        "observed_at_ms": ts if ts >= 946_684_800_000 else int(time.time() * 1000),
        "topic": topic or (enriched.get("fog_verdict") or {}).get("topic"),
        "fields": fields,
        "fog_verdict": enriched.get("fog_verdict"),
    }


def forward_cloud(payload: dict, topic: str | None = None) -> bool:
    try:
        headers = {"X-API-Key": CLOUD_API_TOKEN} if CLOUD_API_TOKEN else {}
        r = requests.post(f"{CLOUD_URL}/api/measurements", json=cloud_body(payload, topic),
                          headers=headers, timeout=5)
        return r.ok
    except requests.RequestException:
        return False


def _lp_escape(s) -> str:
    return "".join("\\" + c if c in " ,=" else c for c in str(s))


def influx_write(payload: dict, verdict: dict, feats: dict) -> None:
    """Best-effort InfluxDB line-protocol write feeding the Grafana dashboard
    (measurements/verdicts/alerts). No-op unless INFLUX_URL is configured."""
    if not INFLUX_URL:
        return
    hive = _lp_escape(payload.get("key") or payload.get("hive") or payload.get("team", "?"))
    ts = verdict.get("ts", 0)
    ts_ns = ts * 1_000_000 if ts >= 946_684_800_000 else time.time_ns()
    lines = [
        f"measurements,hive={hive} weight={float(payload.get('w', 0.0))},"
        f"t_center={float(feats.get('t_center_mean', 0.0))},"
        f"grad={float(feats.get('grad_cm_mean', 0.0))} {ts_ns}",
        f"verdicts,hive={hive} peer_dev_w={float(feats.get('peer_dev_w', 0.0))},"
        f"model=\"{_lp_escape(verdict.get('model', 'fog'))}\" {ts_ns}",
    ]
    cls = str(payload.get("class") or payload.get("cls") or "")
    if cls and cls not in ("0", "normal"):
        lines.append(f'alerts,hive={hive} class="{_lp_escape(cls)}" {ts_ns}')
    try:
        requests.post(f"{INFLUX_URL}/write", params={"db": INFLUX_DB},
                      data="\n".join(lines), timeout=3)
    except requests.RequestException as e:
        print(f"[fog] influx write failed (dashboard only): {e}", flush=True)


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

    try:
        ts = int(d.get("ts", time.time() * 1000))
    except (TypeError, ValueError):
        ts = int(time.time() * 1000)

    # score first, then spool the ENRICHED payload so flush_spool() re-forwards
    # exactly what the live path sent (incl. fog_verdict) after an outage.
    score, feats = score_and_features(d)
    verdict = {"ts": ts, "topic": msg.topic, "anomaly_score": round(score, 3),
               "model": "fog" if model is not None else "fallback"}
    enriched = {**d, "fog_verdict": verdict}
    db.execute("INSERT INTO spool(ts, topic, payload) VALUES (?, ?, ?)",
               (ts, msg.topic, json.dumps(enriched)))
    db.commit()

    # verdict back to the edge / dashboards
    client.publish(f"{TEAM_PREFIX}/fog/verdict", json.dumps(verdict))
    influx_write(d, verdict, feats)

    # forward to cloud (REST) or keep spooled
    if forward_cloud(enriched, msg.topic):
        db.execute("UPDATE spool SET forwarded=1 WHERE ts=? AND topic=?", (ts, msg.topic))
        db.commit()
    else:
        print("[fog] cloud unreachable -> buffered in sqlite")


def flush_spool(client):
    """Retry buffered rows when the Cloud comes back (payloads were spooled
    already enriched with fog_verdict, so retries match the live path)."""
    for ts, topic, payload in db.execute(
            "SELECT ts, topic, payload FROM spool WHERE forwarded=0 LIMIT 200"):
        if forward_cloud(json.loads(payload), topic):
            db.execute("UPDATE spool SET forwarded=1 WHERE ts=? AND topic=?", (ts, topic))
    db.commit()


def _on_connect(client, userdata, flags, rc, *args):
    print(f"[fog] broker connect rc={rc} {'OK' if rc == 0 else 'FAILED'}", flush=True)


def _on_disconnect(client, userdata, flags, rc, *args):
    print(f"[fog] broker disconnect rc={rc} (paho will auto-reconnect)", flush=True)


def _on_subscribe(client, userdata, mid, granted_qos, *args):
    print(f"[fog] subscribed, granted QoS={list(granted_qos)}", flush=True)


def poll_model() -> bool:
    """Pull the latest model artifact from the Cloud (spec F.5 step 4, WP6.4)
    and hot-reload it if changed. The artifact is validated (joblib bundle with
    a model + feature list) before swapping; any failure keeps the old model.
    Trust note: only poll a trusted CLOUD_URL — a joblib file is pickle code."""
    global model, imputer, bundle_features, _model_sha
    import hashlib
    import tempfile
    try:
        headers = {"X-API-Key": CLOUD_API_TOKEN} if CLOUD_API_TOKEN else {}
        r = requests.get(f"{CLOUD_URL}/api/model/latest", headers=headers, timeout=10)
        if r.status_code == 404:
            return False
        r.raise_for_status()
        data = r.content
    except requests.RequestException as e:
        print(f"[fog] model pull failed (keeping current model): {e}", flush=True)
        return False
    sha = hashlib.sha256(data).hexdigest()
    if sha == _model_sha:
        return False
    tmp = None
    try:
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(MODEL_PATH)), suffix=".joblib.tmp")
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        bundle = joblib.load(tmp)
        if not isinstance(bundle, dict) or bundle.get("model") is None or not bundle.get("features"):
            print("[fog] model pull: downloaded artifact is not a fog bundle, ignored", flush=True)
            return False
        model = bundle["model"]
        bundle_features = list(bundle["features"])
        imputer = bundle.get("imputer")
        _model_sha = sha
        os.replace(tmp, MODEL_PATH)
        tmp = None
        print(f"[fog] model reloaded from cloud (sha256={sha[:12]}…, features={len(bundle_features)})", flush=True)
        return True
    except Exception as e:
        print(f"[fog] model pull: reload failed (keeping current model): {e}", flush=True)
        return False
    finally:
        if tmp and os.path.exists(tmp):
            os.remove(tmp)


def publish_status(client):
    """Retained Fog health on .../fog/status every 30 s: dashboards and humans
    can see model/cloud/spool state at a glance (E6 interface, WP4)."""
    try:
        pending = db.execute("SELECT COUNT(*) FROM spool WHERE forwarded=0").fetchone()[0]
    except sqlite3.Error:
        pending = -1
    cloud_ok = False
    try:
        cloud_ok = requests.get(f"{CLOUD_URL}/api/stats", timeout=2).ok
    except requests.RequestException:
        pass
    status = {"ts": int(time.time() * 1000), "model": "fog" if model is not None else "fallback",
              "model_sha": (_model_sha or "")[:12] or None,
              "cloud_ok": cloud_ok, "spool_pending": pending, "broker": f"{MQTT_HOST}:{MQTT_PORT}"}
    client.publish(f"{TEAM_PREFIX}/fog/status", json.dumps(status), retain=True)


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
    client.on_connect = _on_connect
    client.on_disconnect = _on_disconnect
    client.on_subscribe = _on_subscribe
    client.connect(MQTT_HOST, MQTT_PORT, keepalive=60)
    res = client.subscribe(f"{TEAM_PREFIX}/edge/#")
    if OTA_SAMPLE_MS:  # OTA-sim (spec F.5 step 4): retained params the Edge applies
        try:
            client.publish(f"{TEAM_PREFIX}/edge/commande/model",
                           json.dumps({"sample_ms": int(OTA_SAMPLE_MS)}), retain=True)
        except ValueError:
            print(f"[fog] OTA_SAMPLE_MS={OTA_SAMPLE_MS!r} is not an integer, ignored")
    print(f"[fog] subscribe result: {res}", flush=True)
    print(f"[fog] subscribed {TEAM_PREFIX}/edge/# -> {CLOUD_URL}", flush=True)

    publish_status(client)
    last_flush = time.time()
    last_poll = 0.0
    client.loop_start()
    while True:
        if MODEL_POLL_INTERVAL_S > 0 and time.time() - last_poll >= MODEL_POLL_INTERVAL_S:
            poll_model()
            last_poll = time.time()
        if time.time() - last_flush > 30:
            flush_spool(client)
            publish_status(client)
            last_flush = time.time()
        time.sleep(1)


if __name__ == "__main__":
    main()
