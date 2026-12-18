#!/usr/bin/env python3
"""
Broker authentication and topic ACL, seen from a client (spec 4.2 "Security").

  A1 anonymous login is refused
  A2 edge25 can publish under <team>/edge/#
  A3 edge25 CANNOT publish <team>/fog/#          (a node must not forge a Fog verdict)
  A4 fog25 can publish <team>/fog/#

Usage:
  python3 broker_acl_test.py --broker HOST --port 9521 --tls --ca ca.crt \
      --edge-password-file e.pass --fog-password-file f.pass
Passwords come from files (or env MQTT_EDGE_PASSWORD / MQTT_FOG_PASSWORD),
never from the command line. Exit code 0 = all PASS.
"""
import argparse
import json
import os
import ssl
import threading
import time

import paho.mqtt.client as mqtt

TEAM = os.environ.get("TEAM_PREFIX", "m2i2a/equipe25")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--broker", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=1885)
    ap.add_argument("--tls", action="store_true")
    ap.add_argument("--ca", help="CA certificate PEM (pinned)")
    ap.add_argument("--edge-password-file")
    ap.add_argument("--fog-password-file")
    ap.add_argument("--user-edge", default="edge25")
    ap.add_argument("--user-fog", default="fog25")
    args = ap.parse_args()

    def password(path, env):
        if path:
            with open(path) as f:
                return f.read().strip()
        return os.environ.get(env, "")

    edge_pw = password(args.edge_password_file, "MQTT_EDGE_PASSWORD")
    fog_pw = password(args.fog_password_file, "MQTT_FOG_PASSWORD")
    fails = []

    def check(name, ok, detail=""):
        print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""), flush=True)
        if not ok:
            fails.append(name)

    def client(name, user, pw):
        c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"{name}-{os.getpid()}")
        if user:
            c.username_pw_set(user, pw)
        if args.tls:
            c.tls_set(ca_certs=args.ca or None, tls_version=ssl.PROTOCOL_TLS_CLIENT)
        return c

    def connect_rc(c, wait=8):
        rc, ev = {}, threading.Event()
        def on_connect(cl, u, f, reason, props):
            rc["rc"] = getattr(reason, "value", reason)
            ev.set()
        c.on_connect = on_connect
        try:
            c.connect(args.broker, args.port, keepalive=30)
        except OSError as e:
            return f"socket error: {e}"
        c.loop_start()
        ev.wait(wait)
        c.loop_stop()
        c.disconnect()
        return rc.get("rc", "no CONNACK")

    rc = connect_rc(client("acl-anon", None, None))
    check("A1 anonymous login refused", rc != 0, f"CONNACK rc={rc} (5 = not authorised)")

    # the reader sees everything under the team prefix, including the real Fog's
    # own traffic: only the probe messages count (each carries its `probe` id)
    seen = set()

    def on_message(c, u, m):
        try:
            seen.add(json.loads(m.payload).get("probe"))
        except ValueError:
            pass

    reader = client("acl-reader", args.user_fog, fog_pw)
    reader.on_connect = lambda c, u, f, r, p: c.subscribe(f"{TEAM}/#")
    reader.on_message = on_message
    reader.connect(args.broker, args.port, keepalive=30)
    reader.loop_start()
    time.sleep(2)

    edge = client("acl-edge", args.user_edge, edge_pw)
    edge.connect(args.broker, args.port, keepalive=30)
    edge.loop_start()
    time.sleep(2)
    edge.publish(f"{TEAM}/edge/sensors", json.dumps({"ts": 1, "key": "hive-acl", "probe": "edge-ok"}))
    edge.publish(f"{TEAM}/fog/verdict", json.dumps({"ts": 1, "probe": "edge-spoof"}))
    time.sleep(2.5)
    check(f"A2 {args.user_edge} can publish edge/#", "edge-ok" in seen)
    check(f"A3 {args.user_edge} CANNOT publish fog/verdict", "edge-spoof" not in seen,
          "a Fog verdict was forged" if "edge-spoof" in seen else "refused by the ACL")

    fog = client("acl-fog", args.user_fog, fog_pw)
    fog.connect(args.broker, args.port, keepalive=30)
    fog.loop_start()
    time.sleep(1.5)
    fog.publish(f"{TEAM}/fog/verdict", json.dumps({"ts": 2, "probe": "fog-ok"}))
    time.sleep(2.5)
    check(f"A4 {args.user_fog} can publish fog/verdict", "fog-ok" in seen)
    for c in (edge, fog, reader):
        c.loop_stop()
        c.disconnect()
    raise SystemExit(1 if fails else 0)


if __name__ == "__main__":
    main()
