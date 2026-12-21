#!/usr/bin/env python3
"""SwarmSense fog service (Docker container) — the coordinator.

Roles (spec 4.1, Fog layer):
  * subscribe to the Edge over MQTT (TEAM_PREFIX/edge/#)
  * run the Fog model on every Edge window (peer-relative fusion, model.py)
  * keep every message in SQLite until the Cloud has accepted it (spool.py),
    drained by the forwarder thread (forwarder.py) over HTTP (cloud_client.py)
  * publish verdicts and a status heartbeat, and apply the Cloud's model updates

Message contract: `edge/verdict` carries the 8 window features (`f`, see
model.py) and is scored. Other messages (telemetry heartbeat, alerts) are
forwarded and charted only. Nothing is scored that does not carry the
training features. Wire translation lives in protocol.py.
"""
import hashlib
import json
import logging
import os
import signal
import sys
import threading
import time

import paho.mqtt.client as mqtt
import requests

from cloud_client import CloudClient
from config import Config
from forwarder import MAX_ATTEMPTS, Forwarder          # noqa: F401  (re-exported)
from model import FEATURES, Scorer, features_of, load_bytes, load_file
from protocol import cloud_body, influx_lines, ts_ms_of  # noqa: F401  (re-exported)
from protocol import hive_key_of
from spool import Spool

log = logging.getLogger("fog")
FEATURE_NAMES = tuple(FEATURES)          # re-exported (protocol.py owns the copies used internally)


class Fog:
    def __init__(self, cfg):
        self.cfg = cfg
        self.scorer = Scorer(load_file(cfg.model_path))
        self.spool = Spool(cfg.sqlite_path)
        self.cloud = CloudClient(cfg)
        self.started = time.time()
        self.stop = threading.Event()
        self.wake = threading.Event()          # set when the spool has work
        self.forwarder = Forwarder(self.cloud, self.spool,
                                   influx_url=cfg.influx_url, influx_db=cfg.influx_db,
                                   wake=self.wake, stop=self.stop)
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
        if getattr(rc, "value", rc) != 0:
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
        key = hive_key_of(d)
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

    # ---------------------------------------------------------------- status
    def status(self):
        bundle = self.scorer.bundle
        return {"ts": int(time.time() * 1000), "broker": f"{self.cfg.mqtt_host}:{self.cfg.mqtt_port}",
                "cloud_ok": self.cloud.health_ok(), "spool_pending": self.spool.pending(),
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
        self.cloud.push_fog_status(st)
        return st

    # ----------------------------------------------------------------- model
    def poll_model(self):
        """Pull the newest model from the Cloud and hot-swap it if it changed."""
        try:
            latest = self.cloud.fetch_latest_model()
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
        threading.Thread(target=self.forwarder.loop, name="forwarder", daemon=True).start()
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
