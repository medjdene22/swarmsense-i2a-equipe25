#!/usr/bin/env python3
"""
SwarmSense – comparative study S1/S2/S3/S4 (spec 4.2), on the HELD-OUT HIVES.

Scenarios (same test windows for all four):
  S1 all-Cloud : the Cloud model decides (trained on train + validation hives)
  S2 Fog       : the Fog model decides (trained on the train hives only)
  S3 Edge      : the exported forest decides alone (vote rule of the firmware)
  S4 cascade   : both decide on every window: alert = Edge alert OR Fog alert
                 (this is what the deployed chain does; the Edge alert alone
                 is kept for the windows the Fog never receives)

Every scenario is scored with the rule it actually deploys:
  * alert rule : precision / recall of "swarm window", average precision,
                 event recall (flagged within 7 days / 24 h), lead time,
                 false alarms per hive-month (metrics_events.py)      [M]
  * argmax      : accuracy / macro-F1, for comparison with older tables [M]
Plus:
  * uplink bytes per minute from the real message sizes                [M]
  * MQTT round trip and REST latency, live (>= 100 repetitions)        [M]
  * Edge inference time: on the PC, and on the device when a Wokwi replay
    log is available (03_Simulation/logs/wokwi_replay_<date>.log)     [I]
  * energy per day (datasheet currents) and hardware cost              [E]

Usage:
  python3 benchmark_scenarios.py --prep ../04_Donnees/prepared_real
  optional: --skip-network  --broker HOST --port 9521 --tls --ca ca.crt
            --user edge25 --password ...  --rest-url http://127.0.0.1:8000/api/ping
"""
import argparse
import glob
import json
import os
import re
import statistics
import time

import joblib
import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.metrics import accuracy_score, f1_score

from alert_policy import FALSE_ALARMS_PER_HIVE_MONTH
from edge_rule import hard_votes, named_class, thresholds_in, vote_rule
from metrics_events import alert_report
from prep_dataset import FEATURES
from train_fog_model import FOG_FEATURES, add_peer_features, hgb

CLASS_NAME = ["normal", "pre-swarm", "imminent", "post-swarm"]


def argmax_metrics(y, y_pr):
    return {"accuracy": accuracy_score(y, y_pr), "f1_macro": f1_score(y, y_pr, average="macro", zero_division=0)}


def p_swarm(model, imp, X):
    proba = model.predict_proba(imp.transform(X))
    return 1.0 - proba[:, 0], proba


def train_cloud_model(win, splits, params):
    """S1: same algorithm as the Fog, trained on EVERY non-test hive (train +
    validation): the Cloud's advantage is all the data."""
    tr = win[win["hive_key"].isin(set(splits["train"]) | set(splits["val"])) & win["usable"]]
    imp = SimpleImputer(strategy="median")
    X = imp.fit_transform(tr[FOG_FEATURES].to_numpy())
    clf = hgb(params).fit(X, tr["label"].to_numpy())
    print(f"cloud model trained on {len(tr)} windows (train + validation hives)")
    return clf, imp


# ------------------------------------------------------------------ network
def mqtt_rtt(broker, port, reps, timeout, tls, ca_file, user, password):
    import paho.mqtt.client as mqtt

    topic = "m2i2a/equipe25/bench/rtt"
    state = {"t0": None, "dts": []}

    def on_message(c, u, msg):
        if state["t0"] is not None:
            state["dts"].append((time.perf_counter() - state["t0"]) * 1000)
            state["t0"] = None

    cli = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    if user:
        cli.username_pw_set(user, password)
    if tls:
        import ssl
        cli.tls_set(ca_certs=ca_file or None, tls_version=ssl.PROTOCOL_TLS_CLIENT)
    cli.on_message = on_message
    cli.connect(broker, port, keepalive=30)
    cli.subscribe(topic)
    cli.loop_start()
    time.sleep(1.0)
    for _ in range(reps):
        state["t0"] = time.perf_counter()
        cli.publish(topic, "ping")
        deadline = time.time() + timeout
        while state["t0"] is not None and time.time() < deadline:
            time.sleep(0.002)
        state["t0"] = None                  # lost or answered
    cli.loop_stop()
    cli.disconnect()
    dts = state["dts"]
    return {"label": "[M]", "broker": broker, "port": port, "tls": bool(tls),
            "n_ok": len(dts), "n_sent": reps,
            "mean_ms": statistics.fmean(dts) if dts else None,
            "std_ms": statistics.pstdev(dts) if len(dts) > 1 else None}


def rest_latency(reps, url, token=None):
    """/api/ping: the full Cloud path (auth + database round trip), no row stored."""
    import requests

    headers = {"X-API-Key": token} if token else {}
    dts, ok = [], 0
    for _ in range(reps):
        t0 = time.perf_counter()
        try:
            r = requests.post(url, headers=headers, timeout=5)
            if r.ok:
                ok += 1
                dts.append((time.perf_counter() - t0) * 1000)
        except requests.RequestException:
            pass
    return {"label": "[M]", "url": url, "n_ok": ok, "n_sent": reps,
            "mean_ms": statistics.fmean(dts) if dts else None,
            "std_ms": statistics.pstdev(dts) if len(dts) > 1 else None}


def network_budget():
    heartbeat = json.dumps({"ts": 1797000000000, "key": "hive-001", "team": "m2i2a/equipe25",
                            "sample_ms": 1000, "alert_votes": 5, "escalate_votes": 4, "hour_frac": 0.5,
                            "t_i": [34.5, 35.0, 35.2, 34.8, 33.9], "t_o": 18.0, "h": 62.1, "w": 38.421})
    verdict = json.dumps({"ts": 1797000000000, "key": "hive-001", "cls": 0, "abnormal": 2, "n_trees": 8,
                          "escalate": True,
                          "f": [0.1234, -0.5678, 1.1012, 0.0234, 34.8333, 18.0, 62.0, 0.5]})
    alert = json.dumps({"ts": 1797000000000, "key": "hive-001", "class": "imminent",
                        "explain": "5 of 8 trees vote abnormal; weight range 1.23 kg in the "
                                   "last hour, centre-margin gradient -0.45 C"})
    verdict_per_min = 2 * len(verdict.encode()) / 60        # one window every 30 simulated minutes
    return {
        "label": "[M]",
        "message_bytes": {"edge_sensors_heartbeat": len(heartbeat.encode()),
                          "edge_verdict": len(verdict.encode()), "edge_alert": len(alert.encode())},
        "per_minute_per_hive": {
            "S1_all_cloud": len(heartbeat.encode()),        # one raw sample per simulated minute
            "S2_fog": verdict_per_min,
            "S3_edge": 0.0,                                 # nothing leaves the node unless it alerts
            "S4_cascade": verdict_per_min,
        },
        "note": "S2 and S4 have the same uplink in this implementation: every window is sent to "
                "the Fog and scored there; the cascade changes who decides, not what is sent. "
                "Dashboard heartbeats (every 5 s) are not counted: they serve the dashboards, "
                "not the decision.",
    }


# --------------------------------------------------- energy [E] and cost [E]
def energy_estimates():
    # ESP32 datasheet arithmetic: active+WiFi TX 160 mA, CPU 45 mA, deep-sleep 10 uA
    I_tx, I_cpu, I_sleep = 160e-3, 45e-3, 10e-6      # A
    t_sample, t_pub = 1.0, 0.05                       # s per cycle

    def ah_day(samples_per_min):
        n = min(samples_per_min * 60 * 24, 24 * 3600 / (t_sample + t_pub))
        active = n * (t_sample * I_cpu + t_pub * I_tx)         # A*s
        idle = max(0.0, 24 * 3600 - n * (t_sample + t_pub)) * I_sleep
        return (active + idle) * 1000 / 3600                 # A*s -> mAh

    return {
        "label": "[E]",
        "assumptions": "ESP32 datasheet: TX 160 mA, CPU 45 mA, deep-sleep 10 uA; "
                       "1 s sample, 50 ms publish",
        "mAh_per_day": {
            "fixed_1s": ah_day(60),
            "adaptive_calm_15s": ah_day(4),          # SAMPLE_MS_CALM=15000 build (opt-in)
            "adaptive_burst_100ms": ah_day(600),
        },
    }


def cost_estimate():
    # rough BOM in DA (catalogue prices)
    return {
        "label": "[E]",
        "bom_DA": {"ESP32 dev board": 1200, "6x DS18B20": 1800, "DHT22": 600,
                   "HX711 + load cell 50kg": 2500, "power + enclosure": 1500},
        "edge_node_total_DA": 7600, "fog_gateway_DA": 25000, "cloud_per_year_DA": 0,
        "note": "cloud = rented VM / free tier in the simulation",
    }


# -------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prep", default=os.path.join("..", "04_Donnees", "prepared_real"))
    ap.add_argument("--out", default=None, help="default 04_Donnees/ia/metrics_scenarios.json")
    ap.add_argument("--skip-network", action="store_true")
    ap.add_argument("--broker", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=None)
    ap.add_argument("--tls", action="store_true")
    ap.add_argument("--ca", default=None)
    ap.add_argument("--user", default=None)
    ap.add_argument("--password", default=None)
    ap.add_argument("--rest-url", default="http://127.0.0.1:8000/api/ping")
    ap.add_argument("--token", default=None)
    args = ap.parse_args()
    args.port = args.port or (8883 if args.tls else 1885)

    data_dir = os.path.dirname(os.path.abspath(args.prep))      # 04_Donnees
    project = os.path.dirname(data_dir)                         # project/
    ia_dir = os.path.join(data_dir, "ia")
    out = args.out or os.path.join(ia_dir, "metrics_scenarios.json")
    edge = joblib.load(os.path.join(ia_dir, "edge_model.joblib"))
    bundle = joblib.load(os.path.join(project, "fog", "fog", "model_fog.joblib"))
    thr = bundle["threshold"]
    alert_votes, escalate_votes = thresholds_in(os.path.join(project, "edge", "wokwi", "model.h"))

    win = add_peer_features(pd.read_csv(os.path.join(args.prep, "windows.csv")))
    with open(os.path.join(args.prep, "splits.json")) as f:
        splits = json.load(f)
    te = win[win["split"] == "test"].reset_index(drop=True)
    y = te["label"].to_numpy()
    X_edge = np.nan_to_num(te[FEATURES].to_numpy(), nan=0.0)      # firmware imputation
    X_fog = te[FOG_FEATURES].to_numpy()

    # Edge votes (what model.h returns) and the Fog / Cloud scores
    votes = hard_votes(edge, X_edge)
    abnormal = votes.shape[0] - (votes == 0).sum(axis=0)
    edge_alert, escalated = vote_rule(votes, alert_votes, escalate_votes)
    edge_named = named_class(votes)
    fog_p, fog_proba = p_swarm(bundle["model"], bundle["imputer"], X_fog)
    cloud, cloud_imp = train_cloud_model(win, splits, tuple(
        bundle["params"][k] for k in ("max_depth", "learning_rate", "max_leaf_nodes",
                                      "max_iter", "class_weight", "l2_regularization")))
    cloud_p, cloud_proba = p_swarm(cloud, cloud_imp, X_fog)
    fog_alert = fog_p >= thr
    fog_cls, cloud_cls = fog_proba.argmax(axis=1), cloud_proba.argmax(axis=1)

    n_trees = votes.shape[0]
    edge_cls = np.apply_along_axis(lambda c: np.bincount(c, minlength=4).argmax(), 0, votes)
    cascade_alert = edge_alert | fog_alert
    fog_named = fog_proba[:, 1:].argmax(axis=1) + 1
    scenarios = {                 # p: score for average precision; flag: the deployed decision
        "S1_cloud": {"p": cloud_p, "flag": cloud_p >= thr,
                     "named": cloud_proba[:, 1:].argmax(axis=1) + 1, "cls": cloud_cls,
                     "rule": f"Cloud model: P(swarm window) >= {thr} (the Fog's threshold)"},
        "S2_fog": {"p": fog_p, "flag": fog_alert, "named": fog_named, "cls": fog_cls,
                   "rule": f"Fog model: P(swarm window) >= {thr}"},
        "S3_edge": {"p": abnormal / n_trees, "flag": edge_alert, "named": edge_named, "cls": edge_cls,
                    "rule": f"Edge alone: >= {alert_votes} of {n_trees} trees vote abnormal"},
        "S4_cascade": {"p": np.maximum(fog_p, np.where(edge_alert, 1.0, 0.0)),
                       "flag": cascade_alert,
                       "named": np.where(edge_alert, edge_named, fog_named),
                       "cls": np.where(edge_alert, edge_cls, fog_cls),
                       "rule": "Edge alert OR Fog alert"},
    }
    quality = {}
    for name, s in scenarios.items():
        quality[name] = {"argmax": argmax_metrics(y, s["cls"]),
                         "alert_rule": alert_report(te, y, s["p"], s["flag"], s["named"], rule=s["rule"])}
    quality["S4_cascade"]["escalation_rate"] = float(escalated.mean())

    res = {
        "quality_label": "[M]",
        "quality_note": "held-out TEST HIVES of the real Senger dataset (windows.csv, hive split); "
                        "each scenario is scored with the rule it deploys",
        "test_hives": sorted(set(te["hive_key"].astype(int))),
        "rules": {"fog_threshold": thr, "edge_alert_votes": alert_votes,
                  "edge_escalate_votes": escalate_votes,
                  "false_alarm_budget_per_hive_month": FALSE_ALARMS_PER_HIVE_MONTH},
        "quality_test_hives": quality,
        "network": network_budget(),
        "energy": energy_estimates(),
        "cost": cost_estimate(),
        "edge_model_flash_bytes": os.path.getsize(os.path.join(project, "edge", "wokwi", "model.h")),
    }

    # Edge inference timing: PC (indicative) and the device value of the newest
    # Wokwi replay log, when there is one
    t0 = time.perf_counter()
    for row in X_edge[:200]:
        edge.predict(row.reshape(1, -1))
    pc_us = (time.perf_counter() - t0) / min(200, len(X_edge)) * 1e6
    res["edge_inference_us"] = {"label": "[I]", "pc_mean_us": pc_us, "device_wokwi_us": None}
    logs = sorted(glob.glob(os.path.join(project, "03_Simulation", "logs", "wokwi_replay_*.log")))
    for log_path in reversed(logs):
        m = re.search(r"inference time: ([\d.]+) us", open(log_path, errors="replace").read())
        if m:
            res["edge_inference_us"].update(device_wokwi_us=float(m.group(1)), source=os.path.basename(log_path))
            break

    if not args.skip_network:
        try:
            res["mqtt_rtt"] = mqtt_rtt(args.broker, args.port, 100, 30, args.tls, args.ca, args.user, args.password)
        except Exception as e:                       # noqa: BLE001
            res["mqtt_rtt"] = {"error": str(e)}
        try:
            res["rest_latency"] = rest_latency(100, args.rest_url, args.token)
        except Exception as e:                       # noqa: BLE001
            res["rest_latency"] = {"error": str(e)}

    with open(out, "w") as f:
        json.dump(res, f, indent=2, default=float)
    print(f"{'scenario':12s} {'acc':>6s} {'F1m':>6s} {'w-prec':>6s} {'w-rec':>6s} "
          f"{'AP':>5s} {'events':>8s} {'FA/mo':>6s}")
    for name, q in quality.items():
        w, ev = q["alert_rule"]["window"], q["alert_rule"]["events"]
        print(f"{name:12s} {q['argmax']['accuracy']:6.3f} {q['argmax']['f1_macro']:6.3f} "
              f"{w['precision']:6.3f} {w['recall']:6.3f} {q['alert_rule']['average_precision_swarm']:5.3f} "
              f"{ev['detected_7d']}/{ev['events']:<6d} {ev['false_alarms_per_hive_month'] or 0:6.2f}")
    if not args.skip_network:
        print("mqtt_rtt:", res.get("mqtt_rtt"), "\nrest_latency:", res.get("rest_latency"))
    print(f"\nwrote {out}")


if __name__ == "__main__":
    main()
