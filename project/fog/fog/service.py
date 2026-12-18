#!/usr/bin/env python3
"""SwarmSense fog service (Docker container).

Roles (spec 4.1, Fog layer):
  * subscribe to the Edge over MQTT (TEAM_PREFIX/edge/#)
  * run the Fog model on every Edge window (peer-relative fusion)
  * keep every message in SQLite until the Cloud has accepted it (store-and-forward)
  * forward measurements and verdicts to the Cloud over REST
  * publish verdicts and a status heartbeat, and apply the Cloud's model updates

Message contract: `edge/verdict` carries the 8 window features (`f`) and is
scored. Other messages (telemetry heartbeat, alerts) are forwarded and charted
only. Nothing is scored that does not carry the training features.
"""
import hashlib
import json
import logging
import math
import os
import signal
import sys
import threading
import time

import paho.mqtt.client as mqtt
import requests

from config import Config
from model import FEATURES, Scorer, features_of, fetch_latest, load_bytes, load_file
from spool import Spool

log = logging.getLogger("fog")
MAX_ATTEMPTS = 20
FEATURE_NAMES = tuple(FEATURES)


def ts_ms_of(payload):
    """Epoch-ms timestamp of a message; a device still on millis() uptime gets receipt time."""
    try:
        ts = int(payload.get("ts", 0))
    except (TypeError, ValueError):
        ts = 0
    return ts if ts >= 946_684_800_000 else int(time.time() * 1000)


def cloud_body(payload, topic):
    """Cloud ingest envelope: {hive_key, observed_at_ms, topic, fields, fog_verdict}."""
    return {
        "hive_key": str(payload.get("key") or payload.get("hive")
                        or payload.get("team") or "?"),
        "observed_at_ms": ts_ms_of(payload),
        "topic": topic,
        "fields": {k: v for k, v in payload.items() if k != "fog_verdict"},
        "fog_verdict": payload.get("fog_verdict"),
    }


def _escape(s):
    return "".join("\\" + c if c in " ,=" else c for c in str(s))


def influx_lines(payload):
    """InfluxDB line protocol for one message (Grafana dashboard). Empty list if nothing to chart."""
    hive = _escape(payload.get("key") or payload.get("hive") or "?")
    ts = ts_ms_of(payload) * 1_000_000
    lines = []
    num = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)   # noqa: E731

    if num(payload.get("w")):                   # sensor heartbeat
        ti = payload.get("t_i") or []
        fields = [f'w={payload["w"]}']
        if len(ti) > 2 and num(ti[2]):
            fields.append(f"t_center={ti[2]}")
        for name, v in (("t_out", payload.get("t_o")), ("h", payload.get("h"))):
            if num(v):
                fields.append(f"{name}={v}")
        lines.append(f"measurements,hive={hive} {','.join(fields)} {ts}")

    f = features_of(payload)                    # an Edge window
    if f is not None:
        vals = [f"{n}={v}" for n, v in zip(FEATURE_NAMES, f) if math.isfinite(v)]
        if vals:
            lines.append(f"features,hive={hive} {','.join(vals)} {ts}")
        v = payload.get("fog_verdict") or {}
        if v.get("fog_cls") is not None:
            lines.append(f'verdicts,hive={hive} edge_cls={payload.get("cls")},'
                         f'fog_cls={v["fog_cls"]},fog_score={v["fog_score"]},'
                         f'fog_alert={int(bool(v.get("fog_alert")))},'
                         f'escalated={int(bool(payload.get("escalate")))} {ts}')

    cls = payload.get("class") or payload.get("cls")
    if cls not in (None, "", "0", 0):
        lines.append(f'alerts,hive={hive} class="{_escape(cls)}" {ts}')
    return lines


class Fog:
    def __init__(self, cfg):
        self.cfg = cfg
        self.scorer = Scorer(load_file(cfg.model_path))
        self.spool = Spool(cfg.sqlite_path)
        self.started = time.time()
        self.stop = threading.Event()
        self.wake = threading.Event()          # set when the spool has work
        self.retry_at = 0.0                    # monotonic time of the next Cloud attempt
        self.fails = 0                         # consecutive failed Cloud attempts
        self.influx_fail = False
        self._bad_sha = None                   # last registry artifact that failed to load
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                                  client_id=cfg.mqtt_client_id)
        if cfg.mqtt_user:
            self.client.username_pw_set(cfg.mqtt_user, cfg.mqtt_password)
        self.client.on_connect = self._on_connect
        self.client.on_disconnect = self._on_disconnect
        self.client.on_message = self._on_message
        self.client.reconnect_delay_set(min_delay=1, max_delay=30)

    # ------------------------------------------------------------------ MQTT
    def _on_connect(self, client, userdata, flags, rc, properties=None):
        if rc != 0:
            log.error("broker connect failed rc=%s (retrying)", rc)
            return
        client.subscribe(f"{self.cfg.team_prefix}/edge/#")
        log.info("broker connected, subscribed %s/edge/# -> %s",
                 self.cfg.team_prefix, self.cfg.cloud_url)

    def _on_disconnect(self, client, userdata, flags, rc, properties=None):
        log.warning("broker disconnected rc=%s (auto-reconnect)", rc)

    def _on_message(self, client, userdata, msg):
        try:
            self.handle(msg)
        except Exception:                      # never kill paho's network thread
            log.exception("handler error on %s", msg.topic)

    def handle(self, msg):
        try:
            d = json.loads(msg.payload)
        except ValueError:
            log.warning("non-JSON message on %s, ignored", msg.topic)
            return
        if not isinstance(d, dict):
            return
        key = str(d.get("key") or d.get("hive") or "?")
        ts = ts_ms_of(d)
        f = features_of(d)
        if f is not None:                      # an Edge window: score it
            verdict = {"ts": ts, "key": key, "edge_cls": d.get("cls"),
                       "escalated": bool(d.get("escalate")),
                       **self.scorer.score(key, ts, f)}
            self.publish(f"{self.cfg.team_prefix}/fog/verdict", verdict)
            d = {**d, "fog_verdict": verdict}
        self.spool.add(ts, msg.topic, json.dumps(d, separators=(",", ":")))
        self.wake.set()

    def publish(self, topic, payload, retain=False):
        self.client.publish(topic, json.dumps(payload, separators=(",", ":")), retain=retain)

    # ------------------------------------------------------------- forwarding
    def _post(self, payload, topic):
        headers = {"X-API-Key": self.cfg.cloud_api_token} if self.cfg.cloud_api_token else {}
        try:
            r = requests.post(f"{self.cfg.cloud_url}/api/measurements",
                              json=cloud_body(payload, topic), headers=headers, timeout=5)
        except requests.RequestException as e:
            return "retry", str(e)
        if r.ok:
            return "ok", ""
        # a row the Cloud will never accept must not block the queue forever
        if 400 <= r.status_code < 500 and r.status_code not in (401, 408, 429):
            return "drop", f"HTTP {r.status_code} {r.text[:120]}"
        return "retry", f"HTTP {r.status_code}"

    def forward_once(self):
        """Push every due row to the Cloud. Returns the number still waiting."""
        rows = self.spool.due(200)
        if not rows:
            return 0
        if self.cfg.influx_url:
            self._influx(rows)
        done, drop, failed = [], [], []
        for row_id, topic, raw, attempts in rows:
            try:
                payload = json.loads(raw)
            except ValueError:
                drop.append(row_id)
                continue
            state, detail = self._post(payload, topic)
            if state == "ok":
                done.append(row_id)
            elif state == "drop" or attempts + 1 >= MAX_ATTEMPTS:
                drop.append(row_id)
                log.error("message dropped after %d attempt(s): %s", attempts + 1, detail)
            else:
                failed.append((row_id, detail))
        self.spool.remove(done + drop)
        if failed:
            self.spool.bump([r for r, _ in failed])
            self.fails += 1
            self.retry_at = time.monotonic() + min(30.0, 2.0 ** min(self.fails, 5))
            log.warning("cloud unreachable -> %d message(s) kept in spool (%s)",
                        len(failed), failed[0][1])
        else:
            self.fails = 0
        return self.spool.pending()

    def _influx(self, rows):
        lines = []
        for _, _, raw, _ in rows:
            try:
                lines += influx_lines(json.loads(raw))
            except ValueError:
                continue
        if not lines:
            return
        try:
            requests.post(f"{self.cfg.influx_url}/write", params={"db": self.cfg.influx_db},
                          data="\n".join(lines), timeout=3)
            self.influx_fail = False
        except requests.RequestException as e:
            if not self.influx_fail:
                log.warning("influx write failed (dashboard only): %s", e)
            self.influx_fail = True

    def forward_loop(self):
        while not self.stop.is_set():
            self.wake.wait(timeout=1.0)
            self.wake.clear()
            pause = self.retry_at - time.monotonic()
            if pause > 0:
                self.stop.wait(pause)
                continue
            self.forward_once()

    # ---------------------------------------------------------------- status
    def status(self):
        bundle = self.scorer.bundle
        cloud_ok = False
        try:
            r = requests.get(f"{self.cfg.cloud_url}/health", timeout=2)
            cloud_ok = r.ok
        except requests.RequestException:
            pass
        return {"ts": int(time.time() * 1000), "broker": f"{self.cfg.mqtt_host}:{self.cfg.mqtt_port}",
                "cloud_ok": cloud_ok, "spool_pending": self.spool.pending(),
                "model": "fog" if bundle else "fallback",
                "model_source": bundle.source if bundle else None,
                "model_sha": bundle.sha[:12] if bundle else None,
                "model_version": getattr(bundle, "version", None) if bundle else None,
                "alert_threshold": bundle.threshold if bundle else None,
                "uptime_s": int(time.time() - self.started)}

    def publish_status(self):
        """Retained MQTT heartbeat, plus the same status pushed to the Cloud UI."""
        st = self.status()
        self.publish(f"{self.cfg.team_prefix}/fog/status", st, retain=True)
        try:
            requests.post(f"{self.cfg.cloud_url}/api/fog/status", json=st, timeout=2,
                          headers={"X-API-Key": self.cfg.cloud_api_token})
        except requests.RequestException:
            pass
        return st

    # ----------------------------------------------------------------- model
    def poll_model(self):
        """Pull the newest model from the Cloud and hot-swap it if it changed."""
        try:
            latest = fetch_latest(self.cfg.cloud_url, self.cfg.cloud_api_token)
        except requests.RequestException as e:
            log.warning("model pull failed (keeping current model): %s", e)
            return
        if latest is None:
            return
        data, version = latest
        sha = hashlib.sha256(data).hexdigest()
        if sha == self._bad_sha:               # already rejected: wait for the next publication
            return
        if self.scorer.bundle and sha == self.scorer.bundle.sha:
            if version and version != self.scorer.bundle.version:
                self.scorer.bundle.version = version       # same model: the registry name is now known
                log.info("model confirmed from cloud (version=%s, sha256=%s…)", version, sha[:12])
            return
        try:
            bundle = load_bytes(data, "cloud")
        except Exception as e:                 # noqa: BLE001 - a bad artifact keeps the old model
            self._bad_sha = sha
            log.error("pulled artifact is not a valid model, keeping current one: %s", e)
            return
        self.scorer.replace(bundle)            # atomic: one reference swap
        tmp = self.cfg.model_path + ".tmp"
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, self.cfg.model_path)
        log.info("model reloaded from cloud (version=%s, sha256=%s…, features=%d)",
                 version or "?", sha[:12], len(bundle.features))

    # ------------------------------------------------------------------- run
    def start(self):
        if self.scorer.bundle:
            log.info("model loaded (%s, sha256=%s…)", self.scorer.bundle.source,
                     self.scorer.bundle.sha[:12])
        else:
            log.warning("no model file at %s: forwarding without scoring", self.cfg.model_path)
        self.client.connect_async(self.cfg.mqtt_host, self.cfg.mqtt_port, keepalive=60)
        self.client.loop_start()
        threading.Thread(target=self.forward_loop, name="forwarder", daemon=True).start()
        if self.cfg.ota_sample_ms:             # OTA-sim (spec F.5 step 4)
            self.publish(f"{self.cfg.team_prefix}/edge/commande/model",
                         {"sample_ms": self.cfg.ota_sample_ms}, retain=True)

    def run(self):
        log.info("fog starting, broker=%s:%s, cloud=%s, model_poll=%ss",
                 self.cfg.mqtt_host, self.cfg.mqtt_port, self.cfg.cloud_url,
                 self.cfg.model_poll_interval_s)
        next_status = 0.0
        next_poll = 0.0
        while not self.stop.is_set():
            now = time.monotonic()
            if now >= next_status:
                self.publish_status()
                next_status = now + self.cfg.status_interval_s
            if self.cfg.model_poll_interval_s > 0 and now >= next_poll:
                self.poll_model()
                next_poll = now + self.cfg.model_poll_interval_s
            self.stop.wait(0.5)

    def close(self):
        self.stop.set()
        try:
            self.client.loop_stop()
            self.client.disconnect()
        finally:
            self.spool.close()


def main():
    logging.basicConfig(level=logging.INFO, format="[fog] %(message)s")
    fog = Fog(Config.from_env())
    signal.signal(signal.SIGTERM, lambda *_: fog.stop.set())
    fog.start()
    try:
        fog.run()
    except KeyboardInterrupt:
        pass
    finally:
        fog.close()


if __name__ == "__main__":
    sys.exit(main())
