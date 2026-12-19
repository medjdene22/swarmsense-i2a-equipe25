#!/usr/bin/env python3
"""
Record every MQTT message under a prefix for a fixed time (JSON lines).

Used by the evidence scripts that need to see the whole chain from outside:
  * esp32_live_capture.sh   device -> broker -> Fog (counts, chain latency)
Only paho-mqtt is needed. Passwords come from the environment (MQTT_PASSWORD)
or --password-file, never from the command line.

Usage:
  python3 mqtt_capture.py --broker HOST --port 9521 --tls --ca ca.crt \
      --user fog25 --password-file secrets/fog.pass --seconds 120 --out cap.jsonl
Each line: {"t": <unix time when received>, "topic": ..., "payload": ...}
"""
import argparse
import json
import os
import ssl
import threading
import time

import paho.mqtt.client as mqtt


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--broker", required=True)
    ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--tls", action="store_true")
    ap.add_argument("--ca", help="CA certificate PEM (pinned)")
    ap.add_argument("--user", required=True)
    ap.add_argument("--password-file", help="file holding the password; or env MQTT_PASSWORD")
    ap.add_argument("--prefix", default="m2i2a/equipe25")
    ap.add_argument("--seconds", type=float, default=60)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    password = os.environ.get("MQTT_PASSWORD", "")
    if args.password_file:
        with open(args.password_file) as f:
            password = f.read().strip()
    done = threading.Event()
    n = {"messages": 0, "connected": False, "rc": None}
    lock = threading.Lock()
    out = open(args.out, "w")

    def on_connect(client, userdata, flags, reason_code, properties):
        with lock:
            n["connected"] = True
            rc = getattr(reason_code, "value", reason_code)  # paho 2.x: ReasonCode, not int-able
            try:
                n["rc"] = int(rc)
            except (TypeError, ValueError):
                n["rc"] = str(rc)
        client.subscribe(f"{args.prefix}/#")

    def on_message(client, userdata, msg):
        now = time.time()
        try:
            payload = json.loads(msg.payload)
        except ValueError:
            payload = msg.payload.decode("utf-8", "replace")
        with lock:
            n["messages"] += 1
            out.write(json.dumps({"t": round(now, 4), "topic": msg.topic, "payload": payload}) + "\n")
            out.flush()

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"capture-{os.getpid()}")
    client.username_pw_set(args.user, password)
    if args.tls:
        client.tls_set(ca_certs=args.ca or None, tls_version=ssl.PROTOCOL_TLS_CLIENT)
    client.on_connect, client.on_message = on_connect, on_message
    try:
        client.connect(args.broker, args.port, keepalive=30)
    except OSError as e:
        raise SystemExit(f"cannot reach broker {args.broker}:{args.port}: {e}")
    client.loop_start()
    t0 = time.time()
    while time.time() - t0 < args.seconds and not done.is_set():
        time.sleep(0.2)
        with lock:
            if n["rc"] not in (None, 0):        # refused by the broker: nothing more to wait for
                break
    time.sleep(1.0)
    client.loop_stop()
    client.disconnect()
    out.close()
    print(json.dumps({"connected": n["connected"], "rc": n["rc"], "messages": n["messages"],
                      "seconds": round(time.time() - t0, 1)}))


if __name__ == "__main__":
    main()
