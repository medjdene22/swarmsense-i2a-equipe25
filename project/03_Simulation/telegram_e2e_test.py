#!/usr/bin/env python3
"""
SwarmSense Cloud per-apiary UI + Telegram linking E2E test.

Runs the real Cloud (uvicorn) against a LOCAL stub Telegram Bot API server
(TELEGRAM_API_BASE override), so no real Telegram traffic is needed:
  T1 UI served at /ui and / ; bot status reports configured + username
  T2 create apiary -> link_code; assign hive hive-001
  T3 telegram "/link <CODE>" from chat 424242 binds the chat (poller)
  T4 alert measurement for hive-001 -> sendMessage to the linked chat
  T5 normal measurement -> no Telegram message
  T6 "/unlink" removes the link; subsequent alert sends nothing

Usage: python3 telegram_e2e_test.py     (exit 0 = all PASS)
Requires: fastapi, uvicorn (cloud/requirements.txt).
"""
import json
import os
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


def http(method, url, body=None, app_port=None):
    req = urllib.request.Request(url, method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"})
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
    stub_port = free_port()
    stub = ThreadingHTTPServer(("127.0.0.1", stub_port), StubTelegram)
    threading.Thread(target=stub.serve_forever, daemon=True).start()
    cloud_port = free_port()
    tmp = tempfile.mkdtemp(prefix="swarm-tg-")
    # ephemeral PostgreSQL (the Cloud is Postgres-only since 2026-12-14)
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
           "TELEGRAM_POLL_INTERVAL_S": "1", "CLOUD_API_TOKEN": ""}
    cloud = subprocess.Popen([sys.executable, "-m", "uvicorn", "app:app", "--host", "127.0.0.1",
                              "--port", str(cloud_port)],
                             cwd=os.path.join(ROOT, "cloud"), env=env,
                             stdout=open(os.path.join(tmp, "cloud.log"), "w"), stderr=subprocess.STDOUT)
    base = f"http://127.0.0.1:{cloud_port}"
    try:
        up = wait_until(lambda: http("GET", f"{base}/api/telegram/status")[0] == 200, 30, "cloud up")
        check("T0 cloud starts", up)
        if not up:
            print(open(os.path.join(tmp, "cloud.log")).read()[-2000:])
            return 1
        st, body = http("GET", f"{base}/api/telegram/status")
        check("T1 bot status configured + username", body.get("configured") and body.get("bot_username") == "SwarmSense_Bot", str(body))

        st, html = http("GET", f"{base}/ui")
        check("T1 UI served", st == 200 and "per-apiary console" in html)

        st, apiary = http("POST", f"{base}/api/apiaries", {"name": "Apiary Nord"})
        code = apiary.get("link_code", "")
        check("T2 create apiary", st == 200 and bool(code), str(apiary))
        aid = apiary.get("id")
        st, _ = http("POST", f"{base}/api/apiaries/{aid}/hives", {"hive_key": "hive-001"})
        check("T2 assign hive-001", st == 200)

        StubTelegram.updates.append({"update_id": 101, "message": {
            "text": f"/link {code}", "chat": {"id": 424242},
            "from": {"username": "beekeeper"}}})
        linked = wait_until(lambda: bool(http("GET", f"{base}/api/apiaries/{aid}/telegram")[1].get("links")), 20, "telegram link")
        check("T3 /link bound chat 424242", linked)

        alert = {"hive_key": "hive-001", "observed_at_ms": 1700000000000,
                 "topic": "m2i2a/equipe25/edge/alerts",
                 "fields": {"class": "imminent",
                            "explain": "weight range 1.20 kg in window, gradient +1.00 C"},
                 "fog_verdict": {"topic": "m2i2a/equipe25/edge/alerts", "anomaly_score": 0.87, "model": "fog"}}
        http("POST", f"{base}/api/measurements", alert)
        got = wait_until(lambda: any(str(s.get("chat_id")) == "424242" and "ALERT" in s.get("text", "")
                                     and "hive-001" in s.get("text", "") for s in StubTelegram.sent), 15, "alert dispatch")
        check("T4 alert dispatched to linked chat", got, str(StubTelegram.sent)[:200])

        n0 = len(StubTelegram.sent)
        http("POST", f"{base}/api/measurements",
             {"hive_key": "hive-001", "observed_at_ms": 1700000060000,
              "topic": "m2i2a/equipe25/edge/sensors", "fields": {"w": 42.0},
              "fog_verdict": {"topic": "m2i2a/equipe25/edge/sensors", "anomaly_score": 0.99, "model": "fog"}})
        time.sleep(3)
        check("T5 normal telemetry sends nothing", len(StubTelegram.sent) == n0)

        StubTelegram.updates.append({"update_id": 102, "message": {
            "text": "/unlink", "chat": {"id": 424242}, "from": {"username": "beekeeper"}}})
        unlinked = wait_until(lambda: http("GET", f"{base}/api/apiaries/{aid}/telegram")[1].get("links") == [], 20, "unlink")
        check("T6 /unlink removed link", unlinked)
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
