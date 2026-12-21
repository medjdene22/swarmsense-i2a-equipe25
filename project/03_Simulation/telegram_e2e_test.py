#!/usr/bin/env python3
"""
SwarmSense Cloud E2E test: dashboard API, apiaries, Telegram linking, model registry.

Runs the real Cloud (uvicorn) against a LOCAL stub Telegram Bot API server
(TELEGRAM_API_BASE override), so no real Telegram traffic is needed:
  T0 cloud starts; writes/reads need the API token or a login session
  T1 UI served at / and /ui (after login); bot status reports configured + username
  T2 create apiary -> link_code; assign hives
  T3 telegram "/link <CODE>" from chat 424242 binds the chat (poller)
  T4 an Edge alert message -> sendMessage to the linked chat
  T5 a Fog alert (verdict with fog_alert) -> sendMessage too
  T6 normal telemetry sends nothing; "/unlink" removes the link
  T7 the bundled Fog model is published as v1; overview reports it

Usage: python3 telegram_e2e_test.py     (exit 0 = all PASS)
Requires: fastapi, uvicorn (cloud/requirements.txt), joblib, Docker.
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULTS = []
TOKEN = "tg-e2e-token"


def check(name, ok, detail=""):
    RESULTS.append(ok)
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""), flush=True)


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


class StubTelegram(BaseHTTPRequestHandler):
    updates = []   # queued getUpdates results (test-controlled)
    sent = []      # sendMessage payloads recorded

    def log_message(self, *a):
        pass

    def _reply(self, result):
        body = json.dumps({"ok": True, "result": result}).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body))); self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        payload = json.loads(self.rfile.read(n) or b"{}")
        if self.path.endswith("/getMe"):
            self._reply({"id": 1, "username": "SwarmSense_Bot", "first_name": "SwarmSense"})
        elif self.path.endswith("/getUpdates"):
            out, StubTelegram.updates = StubTelegram.updates, []
            self._reply(out)
        elif self.path.endswith("/sendMessage"):
            StubTelegram.sent.append(payload)
            self._reply({"message_id": len(StubTelegram.sent)})
        else:
            self._reply({})


COOKIE = None       # session cookie after login (main sets it; used when token=None)


def http(method, url, body=None, token=TOKEN, headers=None):
    hdr = {"Content-Type": "application/json", **(headers or {})}
    if token:
        hdr["X-API-Key"] = token
    elif COOKIE:
        hdr["Cookie"] = COOKIE
    req = urllib.request.Request(url, method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers=hdr)
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            raw = r.read()
            try:
                return r.status, json.loads(raw)
            except ValueError:
                return r.status, raw.decode(errors="replace")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")
    except urllib.error.URLError:
        return 0, {"error": "connection refused"}


def wait_until(fn, timeout=20, label=""):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if fn():
            return True
        time.sleep(0.5)
    print(f"  (timeout waiting: {label})")
    return False


def main():
    import platform
    print(f"# SwarmSense Cloud / Telegram end-to-end test (stub Bot API, no real Telegram traffic)"
          f"\n# date: {time.strftime('%Y-%m-%d %H:%M:%S UTC', time.gmtime())}"
          f"\n# host: {platform.node()} ({sys.version.split()[0]})", flush=True)
    stub_port = free_port()
    stub = ThreadingHTTPServer(("127.0.0.1", stub_port), StubTelegram)
    threading.Thread(target=stub.serve_forever, daemon=True).start()
    cloud_port = free_port()
    tmp = tempfile.mkdtemp(prefix="swarm-tg-")
    model_dir = os.path.join(tmp, "models")
    os.makedirs(model_dir)
    shutil.copy(os.path.join(ROOT, "fog", "fog", "model_fog.joblib"), model_dir)
    shutil.copy(os.path.join(ROOT, "cloud", "models", "reference_stats.json"), model_dir)

    pg_port = free_port()
    pg_name = f"swarm-tg-pg-{os.getpid()}"
    subprocess.run(["docker", "run", "-d", "--rm", "--name", pg_name,
                    "-e", "POSTGRES_PASSWORD=test", "-e", "POSTGRES_DB=swarmtest",
                    "-p", f"127.0.0.1:{pg_port}:5432", "postgres:16-alpine"],
                   capture_output=True, timeout=300, check=True)
    for _ in range(60):
        r = subprocess.run(["docker", "exec", pg_name, "pg_isready", "-U", "postgres"],
                           capture_output=True)
        if r.returncode == 0:
            break
        time.sleep(1)
    env = {**os.environ,
           "DATABASE_URL": f"postgresql+psycopg://postgres:test@127.0.0.1:{pg_port}/swarmtest",
           "TELEGRAM_BOT_TOKEN": "test-token-not-real",
           "TELEGRAM_API_BASE": f"http://127.0.0.1:{stub_port}",
           "TELEGRAM_POLL_INTERVAL_S": "1", "CLOUD_API_TOKEN": TOKEN,
           "CLOUD_ADMIN_USER": "admin", "CLOUD_ADMIN_PASSWORD": "test-admin-pass",
           "CLOUD_LOGIN_LOCKOUT_S": "2",
           "MODEL_DIR": model_dir}
    cloud = subprocess.Popen([sys.executable, "-m", "uvicorn", "app:app", "--host", "127.0.0.1",
                              "--port", str(cloud_port)],
                             cwd=os.path.join(ROOT, "cloud"), env=env,
                             stdout=open(os.path.join(tmp, "cloud.log"), "w"), stderr=subprocess.STDOUT)
    base = f"http://127.0.0.1:{cloud_port}"
    try:
        up = wait_until(lambda: http("GET", f"{base}/health", token=None)[0] == 200, 30, "cloud up")
        check("T0 cloud starts", up)
        if not up:
            print(open(os.path.join(tmp, "cloud.log")).read()[-2000:])
            return 1
        st, _ = http("POST", f"{base}/api/apiaries", {"name": "x"}, token=None)
        st_ov, _ = http("GET", f"{base}/api/overview", token=None)
        wrong = [http("POST", f"{base}/api/auth/login",
                      {"username": "admin", "password": "wrong"}, token=None)[0] for _ in range(5)]
        st_lock, _ = http("POST", f"{base}/api/auth/login",
                          {"username": "admin", "password": "test-admin-pass"}, token=None)
        check("T0 write/overview without credentials -> 401, login throttled after 5 failures -> 429",
              st == 401 and st_ov == 401 and wrong == [401] * 5 and st_lock == 429,
              f"write={st} overview={st_ov} wrong={wrong} locked={st_lock}")
        time.sleep(3)   # lockout (2 s in this test's env) expires
        # login with user/password: the session cookie covers the rest of the test
        global COOKIE
        import http.cookiejar as cookiejar
        jar = cookiejar.CookieJar()
        opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
        login_req = urllib.request.Request(
            f"{base}/api/auth/login", method="POST",
            data=json.dumps({"username": "admin", "password": "test-admin-pass"}).encode(),
            headers={"Content-Type": "application/json"})
        opener.open(login_req, timeout=5).read()
        COOKIE = "; ".join(f"{c.name}={c.value}" for c in jar)

        st, body = http("GET", f"{base}/api/telegram/status", token=None)
        check("T1 bot status configured + username",
              body.get("configured") and body.get("bot_username") == "SwarmSense_Bot", str(body))
        st, html = http("GET", f"{base}/ui", token=None)
        st2, html2 = http("GET", f"{base}/", token=None)
        check("T1 dashboard served at /ui and / (after login)",
              st == 200 and st2 == 200 and "SwarmSense" in html and "SwarmSense" in html2)
        st, ov = http("GET", f"{base}/api/overview", token=None)
        check("T1 overview (after login) reports the bot and model v1",
              st == 200 and ov.get("bot", {}).get("configured") and ov.get("model", {}).get("version") == "v1",
              str(ov)[:200])

        st, apiary = http("POST", f"{base}/api/apiaries", {"name": "Apiary Nord"})
        code = apiary.get("link_code", "")
        check("T2 create apiary", st == 200 and bool(code), str(apiary))
        aid = apiary.get("id")
        for hive in ("hive-001", "hive-002"):
            st, _ = http("POST", f"{base}/api/apiaries/{aid}/hives", {"hive_key": hive})
            check(f"T2 assign {hive}", st == 200)

        StubTelegram.updates.append({"update_id": 101, "message": {
            "text": f"/link {code}", "chat": {"id": 424242},
            "from": {"username": "beekeeper"}}})
        linked = wait_until(lambda: bool(http("GET", f"{base}/api/apiaries/{aid}/telegram")[1].get("links")),
                            20, "telegram link")
        check("T3 /link bound chat 424242", linked)

        http("POST", f"{base}/api/measurements", {
            "hive_key": "hive-001", "observed_at_ms": 1700000000000,
            "topic": "m2i2a/equipe25/edge/alerts",
            "fields": {"class": "imminent", "explain": "5 of 8 trees vote abnormal"}})
        got = wait_until(lambda: any(str(s.get("chat_id")) == "424242" and "ALERT" in s.get("text", "")
                                     and "hive-001" in s.get("text", "") for s in StubTelegram.sent),
                         15, "alert dispatch")
        check("T4 Edge alert message dispatched to the linked chat", got, str(StubTelegram.sent)[:160])

        http("POST", f"{base}/api/measurements", {
            "hive_key": "hive-002", "observed_at_ms": 1700000030000,
            "topic": "m2i2a/equipe25/edge/verdict",
            "fields": {"cls": 0, "abnormal": 3, "n_trees": 8, "escalate": True,
                       "f": [0.1, -0.2, 1.0, 0.01, 34.8, 18.0, 62.0, 0.5]},
            "fog_verdict": {"fog_cls": 2, "fog_class": "imminent", "fog_score": 0.91, "fog_alert": True}})
        got = wait_until(lambda: any(str(s.get("chat_id")) == "424242" and "hive-002" in s.get("text", "")
                                     and "0.91" in s.get("text", "") for s in StubTelegram.sent),
                         15, "fog alert dispatch")
        check("T5 Fog alert (verdict with fog_alert) dispatched", got, str(StubTelegram.sent)[-160:])

        n0 = len(StubTelegram.sent)
        http("POST", f"{base}/api/measurements", {
            "hive_key": "hive-002", "observed_at_ms": 1700000060000,
            "topic": "m2i2a/equipe25/edge/verdict",
            "fields": {"cls": 0, "abnormal": 1, "n_trees": 8, "escalate": False,
                       "f": [0.1, -0.2, 1.0, 0.01, 34.8, 18.0, 62.0, 0.5]},
            "fog_verdict": {"fog_cls": 0, "fog_class": "normal", "fog_score": 0.05, "fog_alert": False}})
        time.sleep(3)
        check("T6 normal window sends nothing", len(StubTelegram.sent) == n0)
        st, alerts = http("GET", f"{base}/api/alerts", token=None)
        check("T6 alert log (after login) lists both alerts",
              st == 200 and len(alerts.get("alerts", [])) == 2, str(alerts)[:200])

        StubTelegram.updates.append({"update_id": 102, "message": {
            "text": "/unlink", "chat": {"id": 424242}, "from": {"username": "beekeeper"}}})
        unlinked = wait_until(lambda: http("GET", f"{base}/api/apiaries/{aid}/telegram")[1].get("links") == [],
                              20, "unlink")
        check("T6 /unlink removed link", unlinked)

        st, hives = http("GET", f"{base}/api/hives", token=None)
        v = next((h["last_verdict"] for h in hives.get("hives", []) if h["hive_key"] == "hive-002"), None)
        check("T7 hive list carries the latest verdict (fog_score, fog_alert)",
              v is not None and v.get("fog_score") == 0.05 and v.get("fog_alert") is False, str(v))
        st, series = http("GET", f"{base}/api/hives/hive-002/series", token=None)
        st2, versions = http("GET", f"{base}/api/model/versions", token=None)
        check("T7 series endpoint + model registry (1 version)",
              st == 200 and len(series.get("verdicts", [])) == 2 and len(versions.get("versions", [])) == 1)
        st, drift = http("GET", f"{base}/api/drift", token=None)
        check("T7 drift monitor enabled with the training reference", drift.get("enabled") is True, str(drift)[:120])
    finally:
        cloud.terminate()
        try:
            cloud.wait(timeout=10)
        except subprocess.TimeoutExpired:
            cloud.kill()
        subprocess.run(["docker", "rm", "-f", pg_name], capture_output=True)
        stub.shutdown()
    print(f"\n=== {sum(RESULTS)}/{len(RESULTS)} checks PASS ===")
    return 0 if all(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
