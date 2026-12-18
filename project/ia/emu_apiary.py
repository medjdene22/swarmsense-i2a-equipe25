#!/usr/bin/env python3
"""
SwarmSense – Python-emulated apiary (Annex F.4 option E).

N hive nodes replay REAL Senger windows (04_Donnees/ia/demo_apiary.json, see
export_demo_windows.py) over MQTT, in lockstep: one slot = one wall-clock hour.
Each node does what the firmware does with a window:
  * runs the Edge forest on the 8 features with the same vote rule (edge_rule)
  * publishes .../edge/verdict  {ts, key, cls, abnormal, n_trees, escalate, f}
  * publishes .../edge/alerts (retained) when the Edge alerts
  * publishes .../edge/sensors  (values rebuilt from the features, display only)
so the Fog model scores training-distribution features. The emulator
complements (never replaces) the Wokwi node, which computes the features
on-device from sensors; it is the tool for load, TLS and outage tests.

It also listens to .../fog/verdict and compares the Fog's alerts with the true
labels, which gives a live end-to-end measurement. The nodes reconnect by
themselves after a broker restart; every publish refused while disconnected is
counted in "errors", so an outage has an honest, measured cost.

Usage:
  python3 emu_apiary.py                                   # 6 hives, 1 slot/s, 60 s
  python3 emu_apiary.py --hives 20 --slot-seconds 0.2     # load test
  python3 emu_apiary.py --tls --ca ca.crt --port 9521 --user edge25 --password ...
"""
import argparse
import json
import math
import os
import ssl
import threading
import time

import joblib
import numpy as np
import paho.mqtt.client as mqtt

from edge_rule import hard_votes, named_class, thresholds_in, vote_rule

IA_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(os.path.dirname(IA_DIR), "04_Donnees", "ia")
MODEL_H = os.path.join(os.path.dirname(IA_DIR), "edge", "wokwi", "model.h")
CLASS_NAME = ["normal", "pre-swarm", "imminent", "post-swarm"]


def load_demo(path):
    """(demo dict, features[slot, hive, 8], labels[slot, hive]); a missing window is all-NaN."""
    with open(path) as f:
        demo = json.load(f)
    n_hives, n_feat = len(demo["hives"]), len(demo["features"])
    raw = np.full((len(demo["windows"]), n_hives, n_feat), np.nan)
    labels = np.full(raw.shape[:2], -1)
    for s, (f_row, y_row) in enumerate(zip(demo["windows"], demo["labels"])):
        for h, (f, y) in enumerate(zip(f_row, y_row)):
            if f is not None:
                raw[s, h] = f
            if y is not None:
                labels[s, h] = y
    return demo, raw, labels


def read_thresholds(model_h):
    """The two vote thresholds shipped at the end of model.h."""
    return thresholds_in(model_h)


def edge_decisions(edge_clf, raw, alert_votes, escalate_votes):
    """What the firmware decides for each [slot, hive] window:
    (class, abnormal votes, alert, escalate)."""
    flat = raw.reshape(-1, raw.shape[-1])
    votes = hard_votes(edge_clf, np.nan_to_num(flat, nan=0.0))    # NaN -> 0 like the firmware
    abnormal = votes.shape[0] - (votes == 0).sum(axis=0)
    alerted, escalated = vote_rule(votes, alert_votes, escalate_votes)
    argmax = np.apply_along_axis(lambda c: np.bincount(c, minlength=4).argmax(), 0, votes)
    cls = np.where(alerted, named_class(votes), argmax)
    return (cls.reshape(raw.shape[:2]), abnormal.reshape(raw.shape[:2]),
            alerted.reshape(raw.shape[:2]), escalated.reshape(raw.shape[:2]))


def sensors_from_features(f, weight):
    """Display-only heartbeat rebuilt from a window's features."""
    finite = np.isfinite(f)
    r2 = lambda v: round(float(v), 2)                       # noqa: E731
    c, g = f[4], f[2]
    return {"t_i": [r2(c - g) if finite[2] and finite[4] else None,
                    r2(c - 0.5) if finite[4] else None,
                    r2(c) if finite[4] else None,
                    r2(c - 0.5) if finite[4] else None,
                    r2(c - g) if finite[2] and finite[4] else None],
            "t_o": r2(f[5]) if finite[5] else None,
            "h": round(float(f[6]), 1) if finite[6] else None,
            "w": round(weight, 3)}


def connect(client, args):
    """Apply credentials / TLS, connect and start the network loop."""
    if args.user:
        client.username_pw_set(args.user, args.password)
    if args.tls:
        client.tls_set(ca_certs=args.ca or None, tls_version=ssl.PROTOCOL_TLS_CLIENT)
    client.connect(args.broker, args.port, keepalive=60)
    client.loop_start()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", default=os.path.join(DATA_DIR, "demo_apiary.json"))
    ap.add_argument("--edge-model", default=os.path.join(DATA_DIR, "edge_model.joblib"))
    ap.add_argument("--broker", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=None, help="default 8883 with --tls, else 1883")
    ap.add_argument("--tls", action="store_true")
    ap.add_argument("--ca", default=None, help="CA certificate PEM for TLS")
    ap.add_argument("--user", default=None)
    ap.add_argument("--password", default=None)
    ap.add_argument("--prefix", default="m2i2a/equipe25")
    ap.add_argument("--hives", type=int, default=6)
    ap.add_argument("--key-prefix", default="hive-", help="hive keys hive-001, hive-002, ...")
    ap.add_argument("--slot-seconds", type=float, default=1.0, help="real seconds per simulated hour")
    ap.add_argument("--duration", type=int, default=60)
    args = ap.parse_args()
    args.port = args.port or (8883 if args.tls else 1883)

    demo, raw, labels = load_demo(args.demo)
    alert_votes, escalate_votes = read_thresholds(MODEL_H)
    cls, abnormal, alerted, escalated = edge_decisions(
        joblib.load(args.edge_model), raw, alert_votes, escalate_votes)
    print(f"[emu] edge rule: alert >= {alert_votes}/8 abnormal votes, "
          f"escalate >= {escalate_votes}/8; {len(raw)} demo slots")
    run_id = os.getpid()
    keys = [f"{args.key_prefix}{i + 1:03d}" for i in range(args.hives)]

    stats = {"sent": 0, "alerts": 0, "escalated": 0, "verdicts": 0, "fog_alerts": 0,
             "fog_tp": 0, "fog_fp": 0, "connects": 0, "errors": 0}
    lock = threading.Lock()
    truth = {}                                   # (key, ts) -> true label of the window

    def on_node_connect(client, userdata, flags, reason_code, properties):
        with lock:
            stats["connects"] += 1

    def on_verdict(client, userdata, msg):
        try:
            v = json.loads(msg.payload)
        except ValueError:
            return
        with lock:
            stats["verdicts"] += 1
            y = truth.get((v.get("key"), v.get("ts")))
            if v.get("fog_alert"):
                stats["fog_alerts"] += 1
                if y is not None:
                    stats["fog_tp" if y > 0 else "fog_fp"] += 1

    monitor = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"emu-monitor-{run_id}")
    monitor.on_message = on_verdict
    monitor.on_connect = lambda c, u, f, rc, p: c.subscribe(f"{args.prefix}/fog/verdict")
    try:
        connect(monitor, args)
    except OSError as e:
        raise SystemExit(f"cannot reach broker {args.broker}:{args.port}: {e}")

    clients, weights = [], [38.0] * len(keys)
    for key in keys:                             # one MQTT client per emulated node
        c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"emu-{key}-{run_id}")
        c.on_connect = on_node_connect
        try:
            connect(c, args)
        except OSError as e:
            raise SystemExit(f"cannot reach broker {args.broker}:{args.port}: {e}")
        clients.append(c)

    def for_each_node(action):
        for i, c in enumerate(clients):
            try:
                action(i, c)
            except (OSError, ValueError) as e:
                with lock:
                    stats["errors"] += 1
                print(f"[emu] node {keys[i]}: {e}")

    t_end = time.time() + args.duration
    slot, seen = 0, 0
    while time.time() < t_end:
        s = slot % len(raw)
        slot += 1
        t_slot = time.time()
        ts = int(t_slot * 1000)

        def publish(i, c, s=s, ts=ts):
            key, src = keys[i], i % raw.shape[1]   # more nodes than demo hives: cycle the windows
            f = raw[s, src]
            if not np.isfinite(f).any():
                return
            truth[(key, ts)] = int(labels[s, src])
            if math.isfinite(f[1]):
                weights[i] += f[1]                 # rebuild a display weight from the slope
            body = json.dumps({"ts": ts, "key": key, "cls": int(cls[s, src]),
                               "abnormal": int(abnormal[s, src]), "n_trees": 8,
                               "escalate": bool(escalated[s, src]),
                               "f": [None if not math.isfinite(v) else round(float(v), 4) for v in f]},
                              separators=(",", ":"))
            with lock:
                stats["sent" if c.publish(f"{args.prefix}/edge/verdict", body).rc == mqtt.MQTT_ERR_SUCCESS
                       else "errors"] += 1
                stats["escalated"] += int(escalated[s, src])
            if alerted[s, src]:
                c.publish(f"{args.prefix}/edge/alerts", json.dumps({
                    "ts": ts, "key": key, "class": CLASS_NAME[int(cls[s, src])],
                    "explain": f"{int(abnormal[s, src])} of 8 trees vote abnormal"},
                    separators=(",", ":")), retain=True)
                with lock:
                    stats["alerts"] += 1
            c.publish(f"{args.prefix}/edge/sensors", json.dumps({
                "ts": ts, "key": key, "team": args.prefix, "sample_ms": 1000,
                **sensors_from_features(f, weights[i])}, separators=(",", ":")))
        for_each_node(publish)
        time.sleep(max(args.slot_seconds - (time.time() - t_slot), 0.01))

    for c in clients:
        c.loop_stop(); c.disconnect()
    # let the last verdicts come back: stop when none arrived for 2 s (at most 12 s)
    t_end, last = time.time() + 12, time.time()
    while time.time() < t_end and time.time() - last < 2:
        time.sleep(0.2)
        with lock:
            n = stats["verdicts"]
        if n > seen:
            seen, last = n, time.time()
    monitor.loop_stop(); monitor.disconnect()
    stats["reconnects"] = max(0, stats.pop("connects") - len(clients))   # beyond the first connect
    print("[emu] done:", json.dumps(stats))


if __name__ == "__main__":
    main()
