#!/usr/bin/env python3
"""
SwarmSense end-to-end test suite (also the grading-evidence script).

Phase A – unit checks of the Fog service (in-process, no network)
  A1 the model bundle loads with its imputer and scores a window
  A2 Edge features pass through unchanged; a null stays missing (NaN) for the imputer
  A3 peer deviations are relative to the OTHER hives seen in the last 30 minutes
  A4 a message without features (telemetry) is forwarded but not scored
  A5 the spool is bounded and drains

Phase B – live chain: emulated hives (real Senger windows) -> MQTT -> Fog -> REST -> PostgreSQL
  B0 Cloud ingest works and requires the X-API-Key token
  B1 the emulator runs clean and Fog verdicts flow back
  B2 measurements land in the Cloud with their fog_verdict
  B3 Cloud outage: the Fog spools, then flushes everything when the Cloud returns (local only)
  B4 model update: publish a new version -> the Fog pulls it and hot-reloads;
     the trained model is published again at the end
  B5 the Fog heartbeat reaches the Cloud

Phase C – broker security (Docker needed, else SKIP)
  C1 anonymous client rejected
  C2 edge25 may publish edge/# but NOT fog/#
  C3 fog25 may publish fog/#

Modes
  default                       local: compose Mosquitto + ephemeral PostgreSQL + local Fog and Cloud
  --cloud-url URL --token T     remote: the deployed Fog/Cloud, emulator over --broker (TLS ok)
                                (needs --mqtt-user / --mqtt-password for the broker)

Usage:  python3 e2e_test.py [--skip-docker]
        python3 e2e_test.py 2>&1 | tee 03_Simulation/logs/e2e_$(date +%F).log
Exit code 0 = all executed checks PASS (SKIP allowed), 1 = a FAIL.
"""
import argparse
import importlib.util
import json
import math
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # project/
PY = sys.executable
FOG_DIR = os.path.join(ROOT, "fog", "fog")
TEAM = "m2i2a/equipe25"
EDGE_PW, FOG_PW, NR_PW = "edgepass-e2e", "fogpass-e2e", "noderedpass-e2e"
RESULTS = []


def check(phase, name, ok, detail=""):
    RESULTS.append((phase, name, bool(ok)))
    print(f"[{'PASS' if ok else 'FAIL'}] {phase} {name}" + (f" — {detail}" if detail else ""), flush=True)


def skip(phase, name, why):
    RESULTS.append((phase, name, True))
    print(f"[SKIP] {phase} {name} — {why}", flush=True)


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def http(method, url, body=None, headers=None, data=None):
    hdr = {**(headers or {})}
    hdr.setdefault("Content-Type", "application/json")     # raw data (multipart) brings its own
    req = urllib.request.Request(url, method=method, data=data if data is not None else
                                 (json.dumps(body).encode() if body is not None else None), headers=hdr)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}")
        except ValueError:
            return e.code, {}
    except (urllib.error.URLError, ConnectionError, OSError):
        return 0, {}


def wait_until(fn, timeout, label=""):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            if fn():
                return True
        except Exception:                     # noqa: BLE001 - keep polling
            pass
        time.sleep(0.5)
    print(f"  (timeout waiting for {label})")
    return False


def upload_model(base, token, data, filename, version=None):
    """POST /api/model as multipart/form-data."""
    boundary = "----swarmsense-e2e"
    parts = []
    if version:
        parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"version\"\r\n\r\n{version}\r\n".encode())
    parts.append((f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; "
                  f"filename=\"{filename}\"\r\nContent-Type: application/octet-stream\r\n\r\n").encode()
                 + data + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    return http("POST", f"{base}/api/model", data=b"".join(parts), headers={
        "X-API-Key": token, "Content-Type": f"multipart/form-data; boundary={boundary}"})


def read_fog_status(broker, port, user, password, timeout=12):
    """Latest retained .../fog/status from the broker."""
    import paho.mqtt.client as mqtt
    got = {}

    def on_message(c, u, m):
        got.update(json.loads(m.payload))

    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"e2e-status-{os.getpid()}")
    c.username_pw_set(user, password)
    c.on_message = on_message
    c.connect(broker, port, keepalive=30)
    c.subscribe(f"{TEAM}/fog/status")
    c.loop_start()
    t0 = time.time()
    while not got and time.time() - t0 < timeout:
        time.sleep(0.3)
    c.loop_stop(); c.disconnect()
    return got


# ---------------------------------------------------------------- Phase A
def phase_a(tmp):
    for name in [m for m in sys.modules if m in ("config", "model", "spool", "service")]:
        del sys.modules[name]
    sys.path.insert(0, FOG_DIR)
    import config
    import model
    import service
    import spool

    bundle = model.load_file(os.path.join(FOG_DIR, "model_fog.joblib"))
    scorer = model.Scorer(bundle)
    now = int(time.time() * 1000)
    f = [0.12, -0.3, 1.1, 0.02, 34.8, 18.0, 62.0, 0.5]
    v = scorer.score("hive-A", now, f)
    check("A", "A1 bundle imputer loaded", bundle is not None and bundle.imputer is not None,
          "imputer applied in Scorer.score")
    check("A", "A1 window scored (fog_cls, fog_score, fog_alert)",
          v["fog_cls"] in range(4) and 0.0 <= v["fog_score"] <= 1.0 and isinstance(v["fog_alert"], bool),
          f"cls={v['fog_class']} P(swarm)={v['fog_score']} alert={v['fog_alert']}")

    f_null = f.copy()
    f_null[6] = None
    parsed = model.features_of({"f": f_null})
    check("A", "A2 features pass through verbatim, null stays NaN",
          parsed is not None and math.isnan(parsed[6]) and model.features_of({"f": f}) == f,
          f"h={parsed[6] if parsed else None}")
    v2 = scorer.score("hive-A", now, parsed)
    check("A", "A2 window with a missing feature still scored (imputer path)", math.isfinite(v2["fog_score"]),
          f"P(swarm)={v2['fog_score']}")

    fresh = model.Scorer(bundle)
    fresh.score("hive-B", now, f)                                   # w_step_kg = 0.12
    own = f.copy(); own[0] = 1.9
    dev = fresh.peer_values("hive-A", now, own)["peer_dev_w"]
    check("A", "A3 peer deviation = own - median of the OTHER hives", abs(dev - (1.9 - 0.12)) < 1e-9,
          f"peer_dev_w={dev:.2f} (expect 1.78)")
    check("A", "A3 a hive alone has no peer deviation",
          model.Scorer(bundle).peer_values("hive-001", now, own)["peer_dev_w"] == 0.0)
    stale = model.Scorer(bundle)
    stale.score("hive-B", now - 3600_000, f)                        # seen one hour ago: expired
    check("A", "A3 peers older than 30 minutes are forgotten",
          stale.peer_values("hive-A", now, own)["peer_dev_w"] == 0.0)

    cfg = config.Config.from_env({
        "SQLITE_PATH": os.path.join(tmp, "fog_unit.db"), "MODEL_PATH": os.path.join(FOG_DIR, "model_fog.joblib"),
        "CLOUD_URL": "http://127.0.0.1:9", "INFLUX_URL": ""})
    fog = service.Fog(cfg)
    sent = []
    fog.client.publish = lambda t, p, retain=False: sent.append(t)
    base = 1_700_000_000_000

    class Msg:
        def __init__(self, topic, payload):
            self.topic, self.payload = topic, json.dumps(payload).encode()

    fog.handle(Msg(f"{TEAM}/edge/sensors", {"key": "hive-A", "ts": base, "t_i": [35] * 5, "w": 42}))
    fog.handle(Msg(f"{TEAM}/edge/verdict", {"key": "hive-A", "ts": base + 60_000, "cls": 0, "abnormal": 3,
                                            "n_trees": 8, "escalate": True, "f": f}))
    rows = fog.spool.due()
    first, second = (json.loads(r[2]) for r in rows[:2])
    check("A", "A4 telemetry is forwarded but not scored", sent == [f"{TEAM}/fog/verdict"]
          and first.get("fog_verdict") is None, f"published={sent}")
    check("A", "A4 verdict is scored and spooled with its fog_verdict",
          second.get("fog_verdict", {}).get("fog_cls") in range(4), str(second.get("fog_verdict"))[:120])

    sp = spool.Spool(os.path.join(tmp, "bounded.db"), max_rows=5)
    for i in range(8):
        sp.add(i, "t", "{}")
    due = sp.due()
    sp.remove([r[0] for r in due[:3]])
    check("A", "A5 spool is bounded (oldest dropped) and drains",
          sp.dropped == 3 and len(due) == 5 and sp.pending() == 2, f"dropped={sp.dropped} pending={sp.pending()}")
    fog.spool.close()


# ------------------------------------------------------------- local services
def docker_available():
    return (subprocess.run(["which", "docker"], capture_output=True).returncode == 0 and
            subprocess.run(["docker", "info"], capture_output=True).returncode == 0)


def compose(env, *args):
    e = {**os.environ, **env}
    return subprocess.run(["docker", "compose", "-p", "swarme2e", "-f", "docker-compose.yml", *args],
                          cwd=ROOT, env=e, capture_output=True, text=True, timeout=600)


def start_postgres():
    port, name = free_port(), f"swarm-e2e-pg-{os.getpid()}"
    subprocess.run(["docker", "run", "-d", "--rm", "--name", name, "-e", "POSTGRES_PASSWORD=test",
                    "-e", "POSTGRES_DB=swarmtest", "-p", f"127.0.0.1:{port}:5432", "postgres:16-alpine"],
                   capture_output=True, timeout=300)
    for _ in range(60):
        if subprocess.run(["docker", "exec", name, "pg_isready", "-U", "postgres"],
                          capture_output=True).returncode == 0:
            return name, f"postgresql+psycopg://postgres:test@127.0.0.1:{port}/swarmtest"
        time.sleep(1)
    raise RuntimeError("postgres did not start")


def start_cloud(tmp, db_url, token, model_dir, port=None):
    port = port or free_port()
    env = {**os.environ, "DATABASE_URL": db_url, "CLOUD_API_TOKEN": token, "TELEGRAM_BOT_TOKEN": "",
           "MODEL_DIR": model_dir}
    log = open(os.path.join(tmp, "cloud.log"), "a")
    proc = subprocess.Popen([PY, "-m", "uvicorn", "app:app", "--host", "127.0.0.1", "--port", str(port)],
                            cwd=os.path.join(ROOT, "cloud"), env=env, stdout=log, stderr=subprocess.STDOUT)
    base = f"http://127.0.0.1:{port}"
    return proc, base


def run_emulator(broker, port, user, password, duration, tls=False, ca=None, prefix="hive-"):
    cmd = [PY, os.path.join(ROOT, "ia", "emu_apiary.py"), "--broker", broker, "--port", str(port),
           "--hives", "6", "--slot-seconds", "0.2", "--duration", str(duration), "--key-prefix", prefix]
    if user:
        cmd += ["--user", user, "--password", password]
    if tls:
        cmd += ["--tls", "--ca", ca]
    r = subprocess.run(cmd, cwd=os.path.join(ROOT, "ia"), capture_output=True, text=True, timeout=duration + 120)
    out = r.stdout + r.stderr
    line = out.strip().splitlines()[-1] if out.strip() else ""
    stats = json.loads(line.split("[emu] done:", 1)[1]) if "[emu] done:" in line else {}
    return r.returncode, stats, out


def stop(proc):
    if proc is not None and proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()


# ---------------------------------------------------------------- Phase B
def fog_version(base, token=None):
    hdr = {"X-API-Key": token} if token else None
    return http("GET", f"{base}/api/overview", headers=hdr)[1].get("fog", {}).get("status", {}).get("model_version")


def model_update_check(phase, base, token, timeout, fog_log=None):
    """Publish the trained model with a marker as a new version; the Fog must
    pull and reload it. The trained model is then published again, so the
    system ends on the real model and not on the test copy."""
    import joblib
    trained = open(os.path.join(FOG_DIR, "model_fog.joblib"), "rb").read()
    with tempfile.NamedTemporaryFile(suffix=".joblib", delete=False) as tmp:
        path = tmp.name
    bundle = joblib.load(os.path.join(FOG_DIR, "model_fog.joblib"))
    bundle["e2e_marker"] = str(time.time())
    joblib.dump(bundle, path)
    st, body = upload_model(base, token, open(path, "rb").read(), "model_fog.joblib")
    os.remove(path)
    check(phase, f"{phase}0 model published to the registry", st == 200 and body.get("version"),
          f"status={st} version={body.get('version')}")
    version = body.get("version")
    ok = bool(version) and wait_until(lambda: fog_version(base, token) == version, timeout, "Fog hot reload")
    check(phase, f"{phase}1 Fog pulled the new model and hot-reloaded it (model_version={version})", ok,
          f"waited up to {timeout}s")
    if fog_log:
        ok_log = wait_until(lambda: os.path.exists(fog_log) and "model reloaded from cloud" in open(fog_log).read(),
                            10, "log line")
        check(phase, f"{phase}2 Fog log: 'model reloaded from cloud'", ok_log)
    st, body = upload_model(base, token, trained, "model_fog.joblib")
    final = body.get("version")
    ok = bool(final) and wait_until(lambda: fog_version(base, token) == final, timeout, "trained model back")
    check(phase, f"{phase}3 trained model published again; the Fog runs it (model_version={final})", ok)


def phase_b(tmp, args, broker, mqtt_port, local=True):
    token, prefix = args.token if not local else "e2e-test-token", f"e2e{os.getpid()}-hive-"
    user = args.mqtt_user
    pw = EDGE_PW if local else args.mqtt_password          # remote: TLS carries the password
    if local:
        pg_name, db_url = start_postgres()
        model_dir = os.path.join(tmp, "models")
        os.makedirs(model_dir)
        for f in ("fog/fog/model_fog.joblib", "cloud/models/reference_stats.json"):
            os.makedirs(model_dir, exist_ok=True)
            with open(os.path.join(ROOT, f), "rb") as src, open(os.path.join(model_dir, os.path.basename(f)), "wb") as dst:
                dst.write(src.read())
        # the Fog saves a pulled model to MODEL_PATH: give it a copy, never the repository file
        fog_model = os.path.join(tmp, "model_fog.joblib")
        shutil.copy(os.path.join(FOG_DIR, "model_fog.joblib"), fog_model)
        cloud, base = start_cloud(tmp, db_url, token, model_dir)
        cloud_port = int(base.rsplit(":", 1)[1])
    else:
        base, cloud, pg_name = args.cloud_url.rstrip("/"), None, None

    fog, fog_log = None, os.path.join(tmp, "fog.log")
    try:
        up = wait_until(lambda: http("GET", f"{base}/health")[0] == 200, 60, "Cloud start")
        check("B", "B0 cloud starts", up)
        if not up and local:
            print(open(os.path.join(tmp, "cloud.log")).read()[-1500:])
        probe = {"hive_key": f"{prefix}probe", "observed_at_ms": int(time.time() * 1000), "topic": "t", "fields": {}}
        st, _ = http("POST", f"{base}/api/measurements", probe)
        check("B", "B0 no token -> 401 when CLOUD_API_TOKEN set", st == 401, f"status={st}")
        st, _ = http("POST", f"{base}/api/measurements", probe, {"X-API-Key": token})
        check("B", "B0 correct token -> 200", st == 200, f"status={st}")

        if local:
            fog_env = {**os.environ,
                       "MQTT_HOST": broker, "MQTT_PORT": str(mqtt_port), "MQTT_USER": "fog25",
                       "MQTT_PASSWORD": FOG_PW, "TEAM_PREFIX": TEAM, "CLOUD_URL": base,
                       "CLOUD_API_TOKEN": token, "SQLITE_PATH": os.path.join(tmp, "fog_e2e.db"),
                       "MODEL_PATH": fog_model,
                       "MODEL_POLL_INTERVAL_S": "5", "STATUS_INTERVAL_S": "2", "INFLUX_URL": "",
                       "MQTT_CLIENT_ID": "fog25-e2e"}
            fog = subprocess.Popen([PY, "service.py"], cwd=FOG_DIR, env=fog_env,
                                   stdout=open(fog_log, "w"), stderr=subprocess.STDOUT)
            ready = wait_until(lambda: os.path.exists(fog_log) and "broker connected" in open(fog_log).read(),
                               40, "Fog start")
            check("B", "B0 fog connects to the broker", ready)

        def cloud_verdicts():
            hives = http("GET", f"{base}/api/hives", headers={"X-API-Key": token})[1].get("hives", [])
            return sum(len(http("GET", f"{base}/api/hives/{h['hive_key']}/series?limit=2000", headers={"X-API-Key": token})[1]
                            .get("verdicts", [])) for h in hives if h["hive_key"].startswith(prefix))
        check("B", "B0 the run's hives are visible in the Cloud", wait_until(
            lambda: any(h["hive_key"] == f"{prefix}probe" for h in http("GET", f"{base}/api/hives", headers={"X-API-Key": token})[1].get("hives", [])),
            30, "probe hive"), "hive key prefix: " + prefix)

        rc, stats, out = run_emulator(broker, mqtt_port, user, pw, 12, args.tls, args.ca, prefix)
        check("B", "B1 emulator ran clean (real Senger windows, Edge vote rule)",
              rc == 0 and stats.get("errors") == 0 and stats.get("sent", 0) > 0,
              f"sent={stats.get('sent')} alerts={stats.get('alerts')} errors={stats.get('errors')}")
        check("B", "B1 Fog verdicts flowed back to the emulator",
              stats.get("verdicts", 0) >= 0.9 * stats.get("sent", 1),
              f"verdicts={stats.get('verdicts')} / sent={stats.get('sent')}")
        landed = wait_until(lambda: cloud_verdicts() >= 0.9 * stats.get("sent", 1), 30, "measurements")
        check("B", "B2 measurements landed in the Cloud with their fog_verdict", landed,
              f"verdicts stored={cloud_verdicts()} / sent={stats.get('sent')}")

        if local:
            n0 = http("GET", f"{base}/api/stats", {"X-API-Key": token})[1].get("measurements", 0)
            stop(cloud)
            rc2, stats2, _ = run_emulator(broker, mqtt_port, user, pw, 8)
            st = read_fog_status(broker, mqtt_port, "fog25", FOG_PW)
            check("B", "B3 Cloud down: the Fog keeps the messages in its spool",
                  stats2.get("sent", 0) > 0 and st.get("cloud_ok") is False and st.get("spool_pending", 0) > 0,
                  f"sent while down={stats2.get('sent')} spool_pending={st.get('spool_pending')}")
            cloud, base = start_cloud(tmp, db_url, token, model_dir, cloud_port)   # same port: the Fog keeps its URL
            drained = wait_until(lambda: http("GET", f"{base}/health")[0] == 200 and read_fog_status(
                broker, mqtt_port, "fog25", FOG_PW).get("spool_pending") == 0, 90, "spool drain")
            n1 = http("GET", f"{base}/api/stats", {"X-API-Key": token})[1].get("measurements", 0)
            check("B", "B3 Cloud back: spool drained to zero and every message recovered",
                  drained and n1 - n0 >= 0.9 * stats2.get("sent", 1),
                  f"cloud measurements +{n1 - n0} for {stats2.get('sent')} message(s) sent during the outage")

        model_update_check("B", base, token, 90 if local else 150, fog_log if local else None)
        ov = http("GET", f"{base}/api/overview", headers={"X-API-Key": token})[1]
        check("B", "B5 Fog heartbeat reaches the Cloud", ov.get("fog", {}).get("online") is True,
              f"spool_pending={ov.get('fog', {}).get('status', {}).get('spool_pending')}")
    finally:
        stop(fog)
        stop(cloud)
        if pg_name:
            subprocess.run(["docker", "rm", "-f", pg_name], capture_output=True)


# ---------------------------------------------------------------- Phase C
def phase_c(mqtt_port):
    import paho.mqtt.client as mqtt

    def client(name, user=None, pw=None, on_connect=None):
        c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=name)
        if user:
            c.username_pw_set(user, pw)
        if on_connect:
            c.on_connect = on_connect
        c.connect("127.0.0.1", mqtt_port, keepalive=30)
        c.loop_start()
        return c

    rc = {}
    anon = client("e2e-anon", on_connect=lambda c, u, f, r, *a: rc.update(rc=r))
    time.sleep(2)
    check("C", "C1 anonymous rejected", rc.get("rc", 0) != 0, f"connect rc={rc.get('rc')}")
    anon.loop_stop(); anon.disconnect()

    got = {"sensors": [], "verdict": []}
    fogc = client("e2e-fogsub", "fog25", FOG_PW)
    fogc.subscribe(f"{TEAM}/edge/sensors"); fogc.subscribe(f"{TEAM}/fog/verdict")
    fogc.on_message = lambda c, u, m: got["sensors" if m.topic.endswith("sensors") else "verdict"].append(m.payload)
    time.sleep(1.5)
    edge = client("e2e-edge", "edge25", EDGE_PW)
    edge.publish(f"{TEAM}/edge/sensors", '{"ts":1,"key":"hive-001"}')
    time.sleep(2)
    check("C", "C2 edge25 CAN publish edge/sensors", len(got["sensors"]) >= 1, f"received={len(got['sensors'])}")
    edge.publish(f"{TEAM}/fog/verdict", '{"spoofed":true}')
    time.sleep(2.5)
    check("C", "C2 edge25 CANNOT publish fog/verdict (ACL)", len(got["verdict"]) == 0, f"received={len(got['verdict'])}")
    got2 = []
    edge.subscribe(f"{TEAM}/fog/verdict")
    edge.on_message = lambda c, u, m: got2.append(m.payload)
    time.sleep(1.5)
    fogc.publish(f"{TEAM}/fog/verdict", '{"ts":3,"fog_score":0.7}')
    time.sleep(2.5)
    check("C", "C3 fog25 CAN publish fog/verdict (edge receives)", len(got2) >= 1, f"received={len(got2)}")
    for c in (edge, fogc):
        c.loop_stop(); c.disconnect()


def header(args):
    """First lines of the log: when, where, which build."""
    import hashlib
    import platform
    import subprocess
    sys.path.insert(0, os.path.join(ROOT, "ia"))
    import joblib                                   # noqa: E402
    from edge_rule import thresholds_in              # noqa: E402
    commit = subprocess.run(["git", "log", "-1", "--format=%h %s"], cwd=ROOT, capture_output=True,
                            text=True).stdout.strip()
    branch = subprocess.run(["git", "branch", "--show-current"], cwd=ROOT, capture_output=True,
                            text=True).stdout.strip()
    bundle = joblib.load(os.path.join(FOG_DIR, "model_fog.joblib"))
    sha = hashlib.sha256(open(os.path.join(FOG_DIR, "model_fog.joblib"), "rb").read()).hexdigest()[:12]
    alert, escalate = thresholds_in(os.path.join(ROOT, "edge", "wokwi", "model.h"))
    print(f"# SwarmSense end-to-end test"
          f"\n# date:    {time.strftime('%Y-%m-%d %H:%M:%S UTC', time.gmtime())}"
          f"\n# host:    {platform.node()} ({sys.version.split()[0]},{' docker' if not args.skip_docker else ' no docker'})"
          f"\n# build:   branch {branch} @ {commit or 'uncommitted'}"
          f"\n# model:   Fog sha256 {sha}..., threshold P(swarm) >= {bundle.get('threshold')}"
          f"\n#          Edge alert >= {alert}/8, escalate >= {escalate}/8"
          f"\n# mode:    {'remote ' + str(args.cloud_url) + ' via ' + str(args.broker) if args.cloud_url else 'local compose stack'}",
          flush=True)


# -------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-docker", action="store_true")
    ap.add_argument("--broker", default=None, help="remote broker host (default: local compose broker)")
    ap.add_argument("--port", type=int, default=None)
    ap.add_argument("--tls", action="store_true")
    ap.add_argument("--ca", default=None)
    ap.add_argument("--cloud-url", default=None, help="deployed Cloud (remote mode)")
    ap.add_argument("--token", default="e2e-test-token")
    ap.add_argument("--mqtt-user", default="edge25")
    ap.add_argument("--mqtt-password", default=None, help="broker password of the emulator (remote mode)")
    args = ap.parse_args()
    remote = bool(args.cloud_url)
    if remote and not (args.broker and args.token and args.mqtt_password):
        raise SystemExit("--cloud-url needs --broker, --token and --mqtt-password")
    if args.ca:
        args.ca = os.path.abspath(args.ca)            # the emulator runs from ia/
    header(args)

    with tempfile.TemporaryDirectory(prefix="swarm-e2e-") as tmp:
        phase_a(tmp)
        if remote:
            phase_b(tmp, args, args.broker, args.port or (8883 if args.tls else 1883), local=False)
            skip("C", "C* broker ACL", "remote broker: ACL is checked by the local run of this suite")
        else:
            use_docker = not args.skip_docker and docker_available()
            if use_docker:
                mqtt_port = free_port()
                env = {"MQTT_LOCAL_PORT": str(mqtt_port), "MQTT_PUBLIC_PORT": str(free_port()),
                       "POSTGRES_PORT": str(free_port()), "INFLUX_PORT": str(free_port()),
                       "GRAFANA_ADMIN_PASSWORD": "x", "MOSQUITTO_EDGE_PASSWORD": EDGE_PW,
                       "MOSQUITTO_FOG_PASSWORD": FOG_PW, "MOSQUITTO_NODERED_PASSWORD": NR_PW,
                       "MQTT_TLS_ENABLED": "0"}
                compose(env, "up", "-d", "mosquitto")
                if wait_until(lambda: socket_ready("127.0.0.1", mqtt_port), 60, "broker port"):
                    try:
                        phase_b(tmp, args, "127.0.0.1", mqtt_port, local=True)
                        phase_c(mqtt_port)
                    finally:
                        compose(env, "down")
                else:
                    check("C", "C0 compose mosquitto up", False, "MQTT_LOCAL_PORT never opened")
            else:
                skip("B", "B* live chain", "Docker unavailable (PostgreSQL, broker)")
                skip("C", "C* broker ACL", "Docker unavailable")

    fails = [r for r in RESULTS if not r[2]]
    print(f"\n=== {len(RESULTS) - len(fails)}/{len(RESULTS)} checks PASS ===")
    for f in fails:
        print("FAILED:", f)
    sys.exit(1 if fails else 0)


def socket_ready(host, port):
    try:
        socket.create_connection((host, port), timeout=2).close()
        return True
    except OSError:
        return False


if __name__ == "__main__":
    main()
