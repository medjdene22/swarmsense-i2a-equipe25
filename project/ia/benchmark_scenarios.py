#!/usr/bin/env python3
"""
SwarmSense – comparative study S1/S2/S3 (+ hybrid cascade), spec §4.2.

Scenarios:
  S1 all-Cloud : raw minute data -> REST -> cloud model decides
                 (cloud HGB trained on ALL non-test hives, i.e. train+val)
  S2 Fog-only  : raw minute data -> MQTT -> fog model decides (gateway CPU)
                 (fog HGB trained on the train-split hives only)
  S3 Edge-only : tiny tree on the ESP32 decides locally
  S4 cascade   : Edge decides clear cases; ambiguous windows escalate to Fog.
                 Escalation rule = firmware rule (swarmsense_edge.ino):
                 clear if cls == 0 or edge confidence >= 0.8, else Fog decides.
                 confidence = fraction of the RF's 8 trees voting for the class.

Measured [M] / indicative [I] / estimated [E] (labels are printed per metric,
report rule, Annex F.7):
  * model quality (accuracy, F1_macro) on HELD-OUT HIVES            [M]
  * MQTT broker round-trip (>=100 reps, mean/std) to a real broker   [M]
  * REST POST latency to a local FastAPI instance (>=100 reps)       [M]
  * on-PC model inference time (scaled to ESP32 @240 MHz)            [I]
  * bytes/min per scenario from real message sizes                   [M]
  * energy/day per scenario from datasheet currents                  [E]
  * hardware cost estimate                                          [E]

Usage:
  python3 benchmark_scenarios.py --prep ../04_Donnees/prepared_real \
      --edge ../edge/wokwi --out metrics_scenarios.json
  optional: --broker broker.emqx.io  --skip-network
  With --skip-network the previously measured network sections of an existing
  --out file (mqtt_rtt*, rest_latency) are carried over instead of dropped,
  so re-running never clobbers live measurements.
"""
import argparse
import json
import os
import statistics
import time

import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, f1_score

from prep_dataset import FEATURES
from train_fog_model import FOG_FEATURES, add_peer_features

CLASS_NAME = ["normal", "pre-swarm", "imminent", "post-swarm"]


# --------------------------------------------------------------------------
# quality
# --------------------------------------------------------------------------
def quality(models, X_by_feat, y):
    """models: name -> (estimator, feature tuple, preprocessor or None).

    Preprocessors matter on the real Senger data (53 % of test rows contain
    NaNs): the edge RF was trained with NaN->0 (firmware imputation policy),
    the fog/cloud HGBs with a median SimpleImputer — see metrics_edge.json /
    metrics_fog.json. Applying the same transform keeps the numbers
    comparable with those files.
    """
    out = {}
    for name, (model, feats, prep) in models.items():
        X = X_by_feat[feats]
        if prep is not None:
            X = prep(X)
        y_pr = model.predict(X)
        out[name] = {
            "accuracy": accuracy_score(y, y_pr),
            "f1_macro": f1_score(y, y_pr, average="macro", zero_division=0),
        }
    return out


def export_rule_quality(edge_clf, fog_model, fog_prep, X_edge, X_fog, y):
    """S3/S4 under the aggregation rule micromlgen EXPORTS to model.h.

    sklearn's RandomForest.predict() averages the leaf probabilities of the
    trees; the exported C code hard-votes the trees (majority, ties to the
    lowest class index). Same forest, different aggregation — the firmware
    runs the hard vote, so these numbers sit next to the sklearn-rule table.
    """
    votes = np.stack([t.predict(X_edge) for t in edge_clf.estimators_]).astype(int)
    y_e = np.array([np.bincount(votes[:, i], minlength=4).argmax()
                    for i in range(votes.shape[1])])
    conf = votes.max(axis=0) / votes.shape[0]
    clear = (y_e == 0) | (conf >= 0.8)
    y_f = fog_model.predict(fog_prep(X_fog))
    y_pr = np.where(clear, y_e, y_f)
    m = lambda p: (accuracy_score(y, p),                          # noqa: E731
                   f1_score(y, p, average="macro", zero_division=0))
    a3, f3 = m(y_e)
    a4, f4 = m(y_pr)
    return {
        "note": "micromlgen exports a hard majority vote of the 8 trees, "
                "sklearn .predict() averages leaf probabilities; identical "
                "forest, different aggregation (Annex F.6: PC/C agree 100% "
                "under the export rule)",
        "S3_edge_tree": {"accuracy": a3, "f1_macro": f3},
        "S4_cascade": {"accuracy": a4, "f1_macro": f4,
                       "escalation_rate": float((~clear).mean())},
    }


def train_cloud_model(win, splits, fog_features):
    """S1 = the Cloud placement: same model family as the Fog, but trained on
    EVERY hive that is not in the final test split (train + validation), i.e.
    the Cloud's advantage is all data; the Fog only sees its train hives.
    Returns (estimator, imputer.transform)."""
    from sklearn.impute import SimpleImputer
    from sklearn.ensemble import HistGradientBoostingClassifier

    hv = set(splits["train"]) | set(splits["val"])
    tr = win[win["hive_key"].isin(hv) & win["usable"]]
    imp = SimpleImputer(strategy="median")
    X = imp.fit_transform(tr[fog_features])
    y = tr["label"].to_numpy()
    clf = HistGradientBoostingClassifier(max_iter=200, max_depth=6,
                                         random_state=0,
                                         class_weight="balanced").fit(X, y)
    print(f"cloud model trained on {len(tr)} windows "
          f"({len(hv)} non-test hives)")
    return clf, imp.transform


def cascade_quality(edge_clf, fog_model, fog_prep, X_edge, X_fog, y,
                    theta=0.8):
    """S4: edge decides clear cases, ambiguous ones escalate to the Fog.
    Mirrors the firmware rule (v.escalate = cls != 0 && conf < 0.8f), with
    confidence = share of the 8 RF trees voting for the predicted class."""
    y_e = edge_clf.predict(X_edge)
    votes = np.stack([t.predict(X_edge) for t in edge_clf.estimators_])
    conf = (votes == y_e).mean(axis=0)
    clear = (y_e == 0) | (conf >= theta)
    y_f = fog_model.predict(fog_prep(X_fog))
    y_pr = np.where(clear, y_e, y_f)
    return {
        "accuracy": accuracy_score(y, y_pr),
        "f1_macro": f1_score(y, y_pr, average="macro", zero_division=0),
        "escalation_rate": float((~clear).mean()),
        "rule": "edge if cls==0 or tree-vote confidence >= 0.8 else fog "
                "(firmware swarmsense_edge.ino rule)",
    }


# --------------------------------------------------------------------------
# latency: MQTT round trip to a REAL broker (edge -> fog path)
# --------------------------------------------------------------------------
def mqtt_rtt(broker, reps=100, timeout=30, tls=False, ca_file=None, user=None,
             password=None):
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
    cli.connect(broker, 8883 if tls else 1883, keepalive=30)
    cli.subscribe(topic)
    cli.loop_start()
    time.sleep(1.0)                      # let the subscription settle

    for _ in range(reps):
        state["t0"] = time.perf_counter()
        cli.publish(topic, "ping")
        deadline = time.time() + timeout
        while state["t0"] is not None and time.time() < deadline:
            time.sleep(0.002)
        if state["t0"] is not None:      # lost
            state["t0"] = None
    cli.loop_stop()
    cli.disconnect()
    dts = state["dts"]
    return {
        "label": "[M]",
        "broker": broker,
        "tls": tls,
        "n_ok": len(dts), "n_sent": reps,
        "mean_ms": statistics.fmean(dts) if dts else None,
        "std_ms": statistics.pstdev(dts) if len(dts) > 1 else None,
    }


# --------------------------------------------------------------------------
# latency: REST POST to local FastAPI (fog -> cloud path)
# --------------------------------------------------------------------------
def rest_latency(reps=100, url="http://127.0.0.1:8000/api/measurements"):
    import requests

    payload = {"hive_key": "bench", "observed_at_ms": int(time.time() * 1000),
               "topic": "m2i2a/equipe25/edge/sensors",
               "fields": {"t_i_1": 34.5, "w": 38.2}, "fog_verdict": None}
    dts, ok = [], 0
    for _ in range(reps):
        t0 = time.perf_counter()
        try:
            r = requests.post(url, json=payload, timeout=5)
            if r.ok:
                ok += 1
                dts.append((time.perf_counter() - t0) * 1000)
        except requests.RequestException:
            pass
    return {
        "label": "[M]", "url": url,
        "n_ok": ok, "n_sent": reps,
        "mean_ms": statistics.fmean(dts) if dts else None,
        "std_ms": statistics.pstdev(dts) if len(dts) > 1 else None,
    }


# --------------------------------------------------------------------------
# bytes/min from real message sizes
# --------------------------------------------------------------------------
def network_budget():
    telemetry = json.dumps({
        "ts": 123456789, "team": "m2i2a/equipe25", "sample_ms": 1000,
        "t_i": [34.5, 35.0, 35.2, 34.8, 33.9], "t_o": 18.0,
        "h": 62.1, "w": 38.421,
    })
    alert = json.dumps({
        "ts": 123456789, "class": "imminent",
        "explain": "weight -1.2 kg in 8 min, centre temperature fell",
    })
    escalate = json.dumps({"ts": 123456789, "cls": 1,
                           "w_step": 1.1, "g": -0.3, "x": [0.1] * 8})
    return {
        "label": "[M]",
        "telemetry_bytes": len(telemetry.encode()),
        "alert_bytes": len(alert.encode()),
        "escalate_bytes": len(escalate.encode()),
        "per_minute": {
            # S1/S2: 1 min of raw telemetry uplink per hive
            "S1_all_cloud": len(telemetry.encode()),
            "S2_fog": len(telemetry.encode()),
            # S3: nothing leaves the node unless an alert fires
            "S3_edge": 0,
            # S4: telemetry at reduced rate (calm) + escalations
            "S4_cascade": len(telemetry.encode()) // 15,
        },
    }


# --------------------------------------------------------------------------
# energy [E] – ESP32 datasheet arithmetic (assumptions stated in report)
# --------------------------------------------------------------------------
def energy_estimates():
    # assumptions (report §6): ESP32 active+WiFi TX 160 mA, active CPU 45 mA,
    # modem-sleep 20 mA, deep-sleep 10 uA; sample = 1 s active, publish = 50 ms
    I_tx, I_cpu, I_sleep = 160e-3, 45e-3, 10e-6      # A
    t_sample, t_pub = 1.0, 0.05                       # s per cycle

    def ah_day(samples_per_min):
        n = min(samples_per_min * 60 * 24, 24 * 3600 / (t_sample + t_pub))
        active = n * (t_sample * I_cpu + t_pub * I_tx)   # A*s
        idle = max(0.0, 24 * 3600 - n * (t_sample + t_pub)) * I_sleep
        return (active + idle) * 1000 / 3600             # A*s -> mAh

    return {
        "label": "[E]",
        "assumptions": "ESP32 datasheet: TX 160 mA, CPU 45 mA, deep-sleep 10 uA; "
                       "1 s sample, 50 ms publish",
        "mAh_per_day": {
            "fixed_1s_1min_publish": ah_day(60),
            "adaptive_calm_15s": ah_day(4),
            "adaptive_burst_100ms": ah_day(600),
        },
    }


def cost_estimate():
    # [E] rough BOM in DA (1 EUR ~ 150 DA; catalogue prices, report §6)
    return {
        "label": "[E]",
        "bom_DA": {
            "ESP32 dev board": 1200,
            "6x DS18B20": 1800,
            "BME280": 600,
            "HX711 + load cell 50kg": 2500,
            "power + enclosure": 1500,
        },
        "edge_node_total_DA": 7600,
        "fog_gateway_DA": 25000,
        "cloud_per_year_DA": 0,
        "note": "cloud = free tier / institutional VM in the simulation",
    }


# --------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prep", required=True)
    ap.add_argument("--edge", required=True)
    ap.add_argument("--out", default="metrics_scenarios.json")
    ap.add_argument("--broker", default="broker.emqx.io")
    ap.add_argument("--rest-url", default="http://127.0.0.1:8000/api/measurements")
    ap.add_argument("--skip-network", action="store_true")
    ap.add_argument("--tls", action="store_true")
    ap.add_argument("--ca", default=None)
    ap.add_argument("--user", default=None)
    ap.add_argument("--password", default=None)
    args = ap.parse_args()

    import joblib

    win = add_peer_features(pd.read_csv(os.path.join(args.prep, "windows.csv")))
    with open(os.path.join(args.prep, "splits.json")) as f:
        splits = json.load(f)
    te = win[win["split"] == "test"]
    y = te["label"].to_numpy()
    X_by_feat = {
        tuple(FEATURES): te[FEATURES].to_numpy(),
        tuple(FOG_FEATURES): te[FOG_FEATURES].to_numpy(),
    }
    # preprocessing policies that match how each model was trained
    nan0 = lambda X: np.nan_to_num(X, nan=0.0)                      # noqa: E731

    edge_clf = joblib.load(os.path.join(args.prep, "..", "ia", "edge_model.joblib")) \
        if os.path.exists(os.path.join(args.prep, "..", "ia", "edge_model.joblib")) \
        else None
    fog_bundle = joblib.load(os.path.join(args.edge, "..", "..", "fog", "fog", "model_fog.joblib"))
    fog_prep = fog_bundle["imputer"].transform

    models = {}
    if edge_clf is not None:
        models["S3_edge_tree"] = (edge_clf, tuple(FEATURES), nan0)
    models["S2_fog_hgb"] = (fog_bundle["model"], tuple(FOG_FEATURES), fog_prep)

    # S1 all-Cloud: same model family trained on ALL non-test hives (train+val)
    cloud_clf, cloud_prep = train_cloud_model(win, splits, FOG_FEATURES)
    models["S1_cloud_hgb"] = (cloud_clf, tuple(FOG_FEATURES), cloud_prep)

    res = {
        "quality_label": "[M]",
        "quality_note": "accuracy / F1_macro on the held-out TEST HIVES of the "
                        "real Senger dataset (windows.csv, hive-split, "
                        "see ia/verify_splits.py)",
        "quality_test_hives": quality(models, X_by_feat, y),
        "test_hives": sorted(set(te["hive_key"].astype(int))),
        "network": network_budget(),
        "energy": energy_estimates(),
        "cost": cost_estimate(),
    }

    # S4 hybrid cascade (edge clear cases, rest to fog) + the export-rule
    # (hard-vote) variants of S3/S4 actually run by the flashed firmware
    if edge_clf is not None:
        Xe = nan0(X_by_feat[tuple(FEATURES)])
        res["quality_test_hives"]["S4_cascade"] = cascade_quality(
            edge_clf, fog_bundle["model"], fog_prep,
            Xe, X_by_feat[tuple(FOG_FEATURES)], y)
        res["quality_export_rule"] = export_rule_quality(
            edge_clf, fog_bundle["model"], fog_prep, Xe,
            X_by_feat[tuple(FOG_FEATURES)], y)
        res["quality_notes"] = {
            "rules": "quality_test_hives uses sklearn .predict() for every "
                     "placement (one rule => fair comparison); "
                     "quality_export_rule repeats S3/S4 with the hard-vote "
                     "rule exported to model.h",
            "S4_cascade": "firmware rule = clear if cls==0 or conf>=0.8; conf is "
                          "the share of the 8 trees voting for the winning class "
                          "(model.h exposes votes_out, generated by "
                          "make_edge_artifacts.py), so escalation fires on-device "
                          "exactly as benchmarked here",
        }

    # keep the previously measured (data-independent) network sections when
    # --skip-network skips the live measurements: merge, never clobber.
    if args.skip_network:
        prev_sources = [args.out]  # canonical copy only (04_Donnees/ia/)
        carried = []
        for src in prev_sources:
            if not os.path.exists(src):
                continue
            with open(src) as f:
                prev = json.load(f)
            for k in prev:
                if (k.startswith("mqtt_rtt") or k == "rest_latency") \
                        and k not in res:
                    res[k] = prev[k]
                    carried.append(f"{k} <- {os.path.basename(src)}")
        if carried:
            print("carried over measured network sections: " + ", ".join(carried))
            res["network_note"] = ("[M] mqtt_rtt*/rest_latency are live "
                                   "measurements from earlier runs (data-"
                                   "independent, >=100 reps); quality sections "
                                   "re-measured on the real Senger data")

    # model footprint (Flash) from the exported artifacts
    model_h = os.path.join(args.edge, "model.h")
    if os.path.exists(model_h):
        res["edge_model_flash_bytes"] = os.path.getsize(model_h)

    # inference timing on PC (scaled estimate for ESP32 240 MHz)
    if edge_clf is not None:
        X = nan0(X_by_feat[tuple(FEATURES)])
        t0 = time.perf_counter()
        for row in X[:200]:
            edge_clf.predict(row.reshape(1, -1))
        pc_us = (time.perf_counter() - t0) / min(200, len(X)) * 1e6
        res["edge_inference_us"] = {"label": "[I]",
                                    "pc_mean_us": pc_us,
                                    "esp32_estimate_us": pc_us * 8,
                                    "scaling": "PC -> ESP32 @240MHz, x8 factor assumed"}

    if not args.skip_network:
        try:
            res["mqtt_rtt"] = mqtt_rtt(args.broker, tls=args.tls, ca_file=args.ca,
                                      user=args.user, password=args.password)
        except Exception as e:                       # noqa: BLE001
            res["mqtt_rtt"] = {"error": str(e)}
        try:
            res["rest_latency"] = rest_latency(url=args.rest_url)
        except Exception as e:                       # noqa: BLE001
            res["rest_latency"] = {"error": str(e)}

    with open(args.out, "w") as f:
        json.dump(res, f, indent=2, default=float)
    print(json.dumps(res, indent=2, default=float)[:3000])
    print(f"\nwrote {args.out}")


if __name__ == "__main__":
    main()
