#!/usr/bin/env python3
"""
SwarmSense – Edge model compression study (spec 4.3).

For each candidate Edge model we measure on the HELD-OUT HIVES:
  * accuracy / macro-F1          [M]
  * exported C size (model.h)    [M]   -> Flash
  * depth / #trees / #nodes      [M]
  * PC inference time            [I]   (scaled x8 for ESP32 @240 MHz)

Compression axes:
  1. pruning  : smaller depth / fewer trees (RF depth sweep)
  2. threshold quantization: tree thresholds rounded to a 1/256 grid
     (float32 -> fixed-point), simulating an int8-threshold tree

Output: 04_Donnees/ia/compression_study.json + table printed for the report.
Usage: python3 compress_model.py --prep ../04_Donnees/prepared --edge ../edge/wokwi
"""
import argparse
import io
import json
import os
import time

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, f1_score
from sklearn.tree import DecisionTreeClassifier

from prep_dataset import FEATURES


def export_size(clf):
    from micromlgen import port
    return len(port(clf).encode())


def quantize_tree_thresholds(clf, grid=256):
    """Round all thresholds to k/grid (float feature range is ~[-10, 50])."""
    tree = clf.tree_
    state = tree.__getstate__()
    nodes = state["nodes"].copy()
    t = nodes["threshold"].copy()
    finite = np.isfinite(t)
    t[finite] = np.round(t[finite] * grid) / grid
    nodes["threshold"] = t
    state["nodes"] = nodes
    tree.__setstate__(state)
    return clf


def eval_model(name, clf, X, y):
    t0 = time.perf_counter()
    y_pr = clf.predict(X)
    dt = (time.perf_counter() - t0) / max(len(X), 1) * 1e6
    return {
        "model": name,
        "accuracy": accuracy_score(y, y_pr),
        "f1_macro": f1_score(y, y_pr, average="macro", zero_division=0),
        "pc_infer_us": dt,
        "esp32_infer_us_est": dt * 8,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prep", required=True)
    ap.add_argument("--edge", required=True)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    win = pd.read_csv(os.path.join(args.prep, "windows.csv"))
    tr = win[(win["split"] == "train") & win["usable"]]
    te = win[win["split"] == "test"]
    X_tr, y_tr = tr[FEATURES].to_numpy(), tr["label"].to_numpy()
    X_te, y_te = te[FEATURES].to_numpy(), te["label"].to_numpy()

    rows = []
    candidates = [
        ("DT depth4", DecisionTreeClassifier(max_depth=4, random_state=0, class_weight="balanced")),
        ("DT depth6 (baseline)", DecisionTreeClassifier(max_depth=6, random_state=0, class_weight="balanced")),
        ("RF 4x depth4", RandomForestClassifier(n_estimators=4, max_depth=4, random_state=0, class_weight="balanced")),
        ("RF 8x depth6 (current edge)", RandomForestClassifier(n_estimators=8, max_depth=6, random_state=0, class_weight="balanced")),
        ("RF 16x depth8", RandomForestClassifier(n_estimators=16, max_depth=8, random_state=0, class_weight="balanced")),
    ]
    for name, clf in candidates:
        clf.fit(X_tr, y_tr)
        r = eval_model(name, clf, X_te, y_te)
        r["model_h_bytes"] = export_size(clf)
        rows.append(r)

    # threshold-quantized variant of the current edge model
    rf = RandomForestClassifier(n_estimators=8, max_depth=6, random_state=0, class_weight="balanced").fit(X_tr, y_tr)
    for est in rf.estimators_:
        quantize_tree_thresholds(est)
    r = eval_model("RF 8x depth6, int8 thresholds", rf, X_te, y_te)
    r["model_h_bytes"] = export_size(rf)
    rows.append(r)

    out = args.out or os.path.join(os.path.dirname(args.prep), "ia",
                                   "compression_study.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w") as f:
        json.dump(rows, f, indent=2, default=float)

    # report-ready table
    print(f"{'model':32s} {'acc':>6s} {'F1m':>6s} {'model.h B':>9s} "
          f"{'ESP32 us':>8s}")
    for r in rows:
        print(f"{r['model']:32s} {r['accuracy']:6.3f} {r['f1_macro']:6.3f} "
              f"{r['model_h_bytes']:9d} {r['esp32_infer_us_est']:8.0f}")
    print(f"\nwrote {out}")


if __name__ == "__main__":
    main()
