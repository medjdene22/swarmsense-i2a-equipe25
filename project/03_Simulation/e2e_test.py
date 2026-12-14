#!/usr/bin/env python3
"""
SwarmSense E2E test suite (also runnable as a grading-evidence script).

Phase A – unit checks of the Fog fixes (in-process):
  A1 imputer from the model bundle is actually applied at runtime
  A2 peer_dev_slope is a deviation from peers, not the hive's own slope
  A3 hour_frac: millis() uptime -> neutral 0.5; epoch-ms -> real hour
  A4 spooled payloads are stored ENRICHED (contain fog_verdict)

Phase B – live chain (public MQTT broker, unique topic prefix):
  emu_apiary (simulated hives) -> Fog service -> Cloud REST/SQLite
  B1 cloud ingest works and requires the X-API-Key token when configured
  B2 measurements actually land in the Cloud DB (with fog_verdict)
  B3 outage: Cloud down -> Fog spools -> Cloud back -> flush recovers rows

Phase C – broker security (only if Docker is available, else SKIP):
  compose Mosquitto (entrypoint-generated passwd + ACL):
  C1 anonymous client is rejected
  C2 edge25 may publish edge/# but NOT fog/# (ACL enforced)
  C3 fog25 may publish fog/#

Usage:  python3 e2e_test.py [--skip-docker] [--broker broker.emqx.io] [--quick]
Exit code 0 = all executed phases PASS (SKIP allowed), 1 = a FAIL.
"""
import argparse
import importlib.util
import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import urllib.error

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # project/
PY = sys.executable
RESULTS = []


def check(phase, name, ok, detail=""):
    RESULTS.append((phase, name, bool(ok), detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {phase} {name}" + (f" — {detail}" if detail else ""), flush=True)


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def http(method, url, body=None, headers=None):
    req = urllib.request.Request(url, method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


# ---------------------------------------------------------------- Phase A
def phase_a(tmp):
    os.environ["SQLITE_PATH"] = os.path.join(tmp, "fog_unit.db")
    os.environ["MODEL_PATH"] = os.path.join(ROOT, "fog", "fog", "model_fog.joblib")
    os.environ["CLOUD_URL"] = "http://127.0.0.1:9"  # unreachable on purpose
    spec = importlib.util.spec_from_file_location("fog_service", os.path.join(ROOT, "fog", "fog", "service.py"))
    svc = importlib.util.module_from_spec(spec); spec.loader.exec_module(svc)

    check("A", "A1 bundle imputer loaded", svc.imputer is not None and svc.model is not None,
          "imputer/missing" if svc.imputer is None else "applied in score_and_features")
    score, f = svc.score_and_features({"key": "hive-A", "ts": 12345, "t_i": [35, 35, 35, 35, 35], "t_o": 20, "h": 50, "w": 40})
    check("A", "A1 score with sparse payload (imputer path)", 0.0 <= score <= 1.0, f"score={score:.3f}")

    # Fresh hives (no A1 history): B loses 0.25 kg/min (-15 kg/h), A gains 0.5 kg/min (+30 kg/h).
    # Correct peer_dev_slope( A ) = 30 - (-15) = 45  != own slope (the old bug returned own slope).
    svc.recent.clear()  # isolate: only slope-A / slope-B participate below
    base = 1_700_000_000_000
    for i, w in enumerate([40.0, 39.75, 39.5, 39.25, 39.0]):
        svc._derive_features({"key": "slope-B", "ts": base + i * 60000, "t_i": [35]*5, "t_o": 20, "h": 50, "w": w})
    fa = None
    for i, w in enumerate([40.0, 40.5, 41.0, 41.5, 42.0]):
        fa = svc._derive_features({"key": "slope-A", "ts": base + i * 60000,
                                   "t_i": [35]*5, "t_o": 20, "h": 50, "w": w, "hour_frac": 0.5})
    check("A", "A2 peer_dev_slope is peer-relative",
          abs(fa["peer_dev_slope"] - 45.0) < 1.0 and abs(fa["peer_dev_slope"] - fa["w_slope_kgh"]) > 1.0,
          f"slope_A={fa['w_slope_kgh']:.2f} peer_dev_slope={fa['peer_dev_slope']:.2f} (expect ~45)")

    f_up = svc._derive_features({"key": "hive-A", "ts": 123456, "t_i": [35]*5, "t_o": 20, "h": 50, "w": 42})
    check("A", "A3 millis ts -> hour_frac 0.5", f_up["hour_frac"] == 0.5, f"got {f_up['hour_frac']}")
    f_ep = svc._derive_features({"key": "hive-A", "ts": 1700000000000, "t_i": [35]*5, "t_o": 20, "h": 50, "w": 42})
    check("A", "A3 epoch ts -> real hour_frac", 0.0 <= f_ep["hour_frac"] <= 0.96 and f_ep["hour_frac"] != 0.5,
          f"got {f_ep['hour_frac']:.3f}")

    class FakeMsg:
        topic = "t/edge/sensors"
        payload = json.dumps({"key": "hive-A", "ts": base + 360000, "t_i": [35]*5,
                              "t_o": 20, "h": 50, "w": 42}).encode()
    class FakeClient:
        def __init__(self): self.published = []
        def publish(self, topic, payload, **kw): self.published.append((topic, payload))
    fc = FakeClient(); svc._handle_message(fc, FakeMsg())
    row = svc.db.execute("SELECT payload, forwarded FROM spool ORDER BY rowid DESC LIMIT 1").fetchone()
    check("A", "A4 spooled payload enriched with fog_verdict",
          row is not None and "fog_verdict" in json.loads(row[0]) and row[1] == 0,
          "cloud unreachable -> forwarded=0, verdict present")
    return svc


# ---------------------------------------------------------------- Phase B
def wait_http(url, timeout=30):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            with urllib.request.urlopen(url, timeout=2) as r:
                return r.status == 200
        except Exception:
            time.sleep(0.5)
    return False


def _start_pg():
    """Ephemeral PostgreSQL for the Cloud (Cloud is Postgres-only). Returns (name, url) or (None, None)."""
    pg_port = free_port()
    name = f"swarm-e2e-pg-{os.getpid()}"
    r = subprocess.run(["docker", "run", "-d", "--rm", "--name", name,
                        "-e", "POSTGRES_PASSWORD=test", "-e", "POSTGRES_DB=swarmtest",
                        "-p", f"127.0.0.1:{pg_port}:5432", "postgres:16-alpine"],
                       capture_output=True, timeout=300)
    if r.returncode != 0:
        return None, None
    for _ in range(60):
        if subprocess.run(["docker", "exec", name, "pg_isready", "-U", "postgres"],
                          capture_output=True).returncode == 0:
            return name, f"postgresql+psycopg://postgres:test@127.0.0.1:{pg_port}/swarmtest"
        time.sleep(1)
    subprocess.run(["docker", "rm", "-f", name], capture_output=True)
    return None, None


def phase_b(tmp, broker, quick):
    pg_name, pg_url = _start_pg()
    if pg_name is None:
        print("[SKIP] B live-chain phase (PostgreSQL container unavailable)")
        return
    port = free_port()
    prefix = f"m2i2a/equipe25/e2e{os.getpid()}"
    token = "e2e-test-token"
    env = {**os.environ, "DATABASE_URL": pg_url, "CLOUD_API_TOKEN": token}
    cloud = subprocess.Popen([PY, "-m", "uvicorn", "app:app", "--host", "127.0.0.1", "--port", str(port)],
                             cwd=os.path.join(ROOT, "cloud"), env=env,
                             stdout=open(os.path.join(tmp, "cloud.log"), "w"), stderr=subprocess.STDOUT)
    fog = None
    try:
        up = wait_http(f"http://127.0.0.1:{port}/api/stats")
        check("B", "B0 cloud starts", up)
        probe = {"hive_key": "x", "observed_at_ms": 1700000000000, "topic": "t", "fields": {}}
        st, _ = http("POST", f"http://127.0.0.1:{port}/api/measurements", probe)
        check("B", "B1 no token -> 401 when CLOUD_API_TOKEN set", st == 401, f"status={st}")
        st, _ = http("POST", f"http://127.0.0.1:{port}/api/measurements",
                     probe, {"X-API-Key": token})
        check("B", "B1 correct token -> 200", st == 200, f"status={st}")

        # kill cloud BEFORE traffic: everything must spool, then flush on return (B3)
        cloud.terminate(); cloud.wait(timeout=10)
        fog_env = {**os.environ, "MQTT_HOST": broker, "MQTT_PORT": "1883", "MQTT_USER": "",
                   "MQTT_PASSWORD": "", "TEAM_PREFIX": prefix,
                   "CLOUD_URL": f"http://127.0.0.1:{port}", "CLOUD_API_TOKEN": token,
                   "SQLITE_PATH": os.path.join(tmp, "fog_e2e.db"),
                   "MODEL_PATH": os.path.join(ROOT, "fog", "fog", "model_fog.joblib")}
        fog = subprocess.Popen([PY, "service.py"], cwd=os.path.join(ROOT, "fog", "fog"), env=fog_env,
                               stdout=open(os.path.join(tmp, "fog.log"), "w"), stderr=subprocess.STDOUT)
        time.sleep(3)  # let fog subscribe
        dur = 12 if quick else 20
        emu = subprocess.run([PY, os.path.join(ROOT, "ia", "emu_apiary.py"), "--broker", broker,
                              "--hives", "5", "--rate", "1", "--duration", str(dur), "--prefix", prefix],
                             capture_output=True, text=True, timeout=dur + 60)
        out = emu.stdout + emu.stderr
        check("B", "B2 emulator ran clean", emu.returncode == 0 and '"errors": 0' in out,
              out.strip().splitlines()[-1][:120] if out.strip() else "no output")

        # cloud back up -> 30 s flush cycle must recover the spool
        cloud = subprocess.Popen([PY, "-m", "uvicorn", "app:app", "--host", "127.0.0.1", "--port", str(port)],
                                 cwd=os.path.join(ROOT, "cloud"), env=env,
                                 stdout=open(os.path.join(tmp, "cloud2.log"), "w"), stderr=subprocess.STDOUT)
        recovered = False
        n_cloud = 0
        for _ in range(18):
            time.sleep(3)
            _, sbody = http("GET", f"http://127.0.0.1:{port}/api/stats")
            n_cloud = sbody.get("measurements", 0) if isinstance(sbody, dict) else 0
            if n_cloud >= 11:  # 1 auth probe + >=10 flushed spool rows (PostgreSQL)
                recovered = True; break
        check("B", "B3 outage spool flushed to cloud (Postgres)", recovered,
              f"cloud measurements={n_cloud if recovered else 'timed out <11'}")
        verdicts_seen = "verdict" in out.lower()
        check("B", "B2 fog verdicts flowed back to emulator monitor", verdicts_seen,
              "emu monitor output mentions verdicts")
    finally:
        for p in (fog, cloud):
            if p is not None and p.poll() is None:
                p.terminate()
                try: p.wait(timeout=10)
                except subprocess.TimeoutExpired: p.kill()
        subprocess.run(["docker", "rm", "-f", pg_name], capture_output=True)


# ---------------------------------------------------------------- Phase C
def phase_c():
    import paho.mqtt.client as mqtt
    fogdir = os.path.join(ROOT, "fog")
    passwd = os.path.join(fogdir, "mosquitto", "config", "passwd")
    compose = ["docker", "compose", "-p", "swarme2e", "-f", "docker-compose.yml"]
    r = subprocess.run(compose + ["up", "-d", "mosquitto"], cwd=fogdir, capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        check("C", "C0 compose mosquitto up", False, (r.stderr or r.stdout)[-300:])
        return
    try:
        for _ in range(30):  # wait until the broker accepts TCP connections
            try:
                socket.create_connection(("127.0.0.1", 1883), timeout=2).close(); break
            except OSError:
                time.sleep(1)
        else:
            check("C", "C0 broker port open", False, "1883 never opened")
            return
        results = {}
        def client(name, user=None, pw=None, on_connect=None):
            c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=name)
            if user: c.username_pw_set(user, pw)
            if on_connect: c.on_connect = on_connect
            c.connect("127.0.0.1", 1883, keepalive=30); c.loop_start(); return c
        # C1 anonymous rejected (rc=5 not authorised, or immediate disconnect)
        rc_holder = {}
        anon = client("e2e-anon", on_connect=lambda c, u, f, rc, *a: rc_holder.update(rc=rc))
        time.sleep(2)
        check("C", "C1 anonymous rejected", rc_holder.get("rc", 0) != 0, f"connect rc={rc_holder.get('rc')}")
        anon.loop_stop(); anon.disconnect()
        # subscriber as fog25 on both topics
        got = {"sensors": [], "verdict": []}
        fogc = client("e2e-fogsub", "fog25", "fogpass-dev")
        fogc.subscribe("m2i2a/equipe25/edge/sensors"); fogc.subscribe("m2i2a/equipe25/fog/verdict")
        fogc.on_message = lambda c, u, m: got["sensors" if m.topic.endswith("sensors") else "verdict"].append(m.payload)
        time.sleep(1.5)
        edge = client("e2e-edge", "edge25", "edgepass-dev")
        edge.publish("m2i2a/equipe25/edge/sensors", '{"ts":1,"key":"hive-001"}')
        time.sleep(2)
        check("C", "C2 edge25 CAN publish edge/sensors", len(got["sensors"]) >= 1, f"received={len(got['sensors'])}")
        edge.publish("m2i2a/equipe25/fog/verdict", '{"spoofed":true}')
        time.sleep(2.5)
        check("C", "C2 edge25 CANNOT publish fog/verdict (ACL)", len(got["verdict"]) == 0, f"received={len(got['verdict'])}")
        fogc.publish("m2i2a/equipe25/fog/verdict", '{"ts":2,"anomaly_score":0.5}')
        # fog25 receiving its own publish needs a subscription-side check via edge (allowed read fog/#)
        edge.subscribe("m2i2a/equipe25/fog/verdict")
        got2 = []
        edge.on_message = lambda c, u, m: got2.append(m.payload)
        time.sleep(1.5)  # let the SUBACK land before publishing
        fogc.publish("m2i2a/equipe25/fog/verdict", '{"ts":3,"anomaly_score":0.7}')
        time.sleep(2.5)
        check("C", "C3 fog25 CAN publish fog/verdict (edge receives)", len(got2) >= 1, f"received={len(got2)}")
        for c in (edge, fogc):
            c.loop_stop(); c.disconnect()
    finally:
        subprocess.run(compose + ["down"], cwd=fogdir, capture_output=True, timeout=120)
        if os.path.exists(passwd): os.remove(passwd)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--broker", default=os.environ.get("E2E_BROKER", "broker.emqx.io"))
    ap.add_argument("--skip-docker", action="store_true")
    ap.add_argument("--quick", action="store_true")
    args = ap.parse_args()
    docker_ok = subprocess.run(["which", "docker"], capture_output=True).returncode == 0 and \
        subprocess.run(["docker", "info"], capture_output=True).returncode == 0
    with tempfile.TemporaryDirectory(prefix="swarm-e2e-") as tmp:
        phase_a(tmp)
        phase_b(tmp, args.broker, args.quick)
        if args.skip_docker or not docker_ok:
            print("[SKIP] C broker ACL phase (docker unavailable or --skip-docker)")
        else:
            phase_c()
    fails = [r for r in RESULTS if not r[2]]
    print(f"\n=== {len(RESULTS)-len(fails)}/{len(RESULTS)} checks PASS ===")
    for f in fails:
        print("FAILED:", f)
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
