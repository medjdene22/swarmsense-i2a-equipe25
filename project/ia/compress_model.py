#!/usr/bin/env python3
"""
SwarmSense – Edge model compression study (spec 4.3).

Every candidate is trained exactly like the shipped Edge model (train hives
only, NaN -> 0 like the firmware, class_weight="balanced_subsample") and
measured on the HELD-OUT HIVES:
  * accuracy / macro-F1 under the exported hard-vote rule        [M]
  * alert rule: window recall / precision of "swarm window" when the
    model's own prediction is not "normal" (same rule for every model) [M]
  * the deployed vote rule of the shipped forest (edge/wokwi/model.h) [M]
  * exported C size (model.h)                                    [M]   -> Flash
  * PC inference time per single window                          [I]
    (the device value is measured in the Wokwi replay log,
    03_Simulation/logs/wokwi_replay_<date>.log; a PC time scaled by a
    constant is not a usable ESP32 estimate and is no longer reported)

Compression axes:
  1. pruning by design: smaller depth / fewer trees
  2. threshold quantization: split thresholds rounded to a 1/256 lattice
     (float32 -> fixed-point), i.e. an int8-threshold tree

The row marked "deployed" is the forest in edge/wokwi/model.h.
Output: 04_Donnees/ia/compression_study.json + table printed for the report.
Usage: python3 compress_model.py --prep ../04_Donnees/prepared_real
"""
import argparse
import json
import os
import time

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, f1_score
from sklearn.tree import DecisionTreeClassifier

from edge_rule import hard_votes, quantize_tree_thresholds, thresholds_in
from make_edge_artifacts import FOREST, nan0
from metrics_events import window_metrics
from prep_dataset import FEATURES

CANDIDATES = [
    ("DT depth4", DecisionTreeClassifier(max_depth=4, random_state=0, class_weight="balanced"), False),
    ("DT depth6 (baseline)", DecisionTreeClassifier(max_depth=6, random_state=0, class_weight="balanced"), False),
    ("RF 4x depth4", RandomForestClassifier(**{**FOREST, "n_estimators": 4, "max_depth": 4}), False),
    ("RF 8x depth6", RandomForestClassifier(**FOREST), False),
    ("RF 8x depth6, 1/256 thresholds (deployed)", RandomForestClassifier(**FOREST), True),
    ("RF 16x depth8", RandomForestClassifier(**{**FOREST, "n_estimators": 16, "max_depth": 8}), False),
]


def export_size(clf):
    from micromlgen import port
    return len(port(clf).encode())


def evaluate(name, clf, X, y, deployed_votes):
    """Alert = the model's own prediction is not "normal" (for a forest: the
    hard majority vote, as exported). `deployed_votes` adds the shipped vote
    rule for the deployed row."""
    if hasattr(clf, "estimators_"):              # forest: exported hard-vote rule
        votes = hard_votes(clf, X)
        y_pr = np.apply_along_axis(lambda c: np.bincount(c, minlength=4).argmax(), 0, votes)
    else:
        y_pr = clf.predict(X)
    t0 = time.perf_counter()
    for row in X[:300]:
        clf.predict(row.reshape(1, -1))
    us = (time.perf_counter() - t0) / min(300, len(X)) * 1e6
    r = {"model": name, "accuracy": accuracy_score(y, y_pr),
         "f1_macro": f1_score(y, y_pr, average="macro", zero_division=0),
         "alert_rule": window_metrics(y, y_pr != 0), "pc_infer_us": us}
    if "(deployed)" in name:
        r["deployed_vote_rule"] = {"rule": f">= {deployed_votes} of 8 trees vote abnormal",
                                   **window_metrics(y, len(votes) - (votes == 0).sum(axis=0) >= deployed_votes)}
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prep", required=True)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    win = pd.read_csv(os.path.join(args.prep, "windows.csv"))
    tr = win[(win["split"] == "train") & win["usable"]]
    te = win[win["split"] == "test"]
    X_tr, y_tr = nan0(tr[FEATURES].to_numpy()), tr["label"].to_numpy()
    X_te, y_te = nan0(te[FEATURES].to_numpy()), te["label"].to_numpy()
    deployed_votes, _ = thresholds_in(
        os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                     "edge", "wokwi", "model.h"))
    print("alert rule for every model: its own prediction is not 'normal'; "
          "the deployed row also gets the firmware vote rule")

    rows = []
    for name, clf, quantized in CANDIDATES:
        clf.fit(X_tr, y_tr)
        if quantized:
            for est in clf.estimators_:
                quantize_tree_thresholds(est)
        r = evaluate(name, clf, X_te, y_te, deployed_votes)
        r["model_h_bytes"] = export_size(clf)
        rows.append(r)

    out = args.out or os.path.join(os.path.dirname(args.prep), "ia", "compression_study.json")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, "w") as f:
        json.dump(rows, f, indent=2, default=float)

    # report-ready table
    print(f"{'model':42s} {'acc':>6s} {'F1m':>6s} {'recall':>6s} {'prec':>5s} {'model.h B':>9s}")
    for r in rows:
        print(f"{r['model']:42s} {r['accuracy']:6.3f} {r['f1_macro']:6.3f} "
              f"{r['alert_rule']['recall']:6.3f} {r['alert_rule']['precision']:5.3f} {r['model_h_bytes']:9d}")
    for r in rows:
        if "deployed_vote_rule" in r:
            d = r["deployed_vote_rule"]
            print(f"\ndeployed vote rule ({d['rule']}): window recall {d['recall']:.3f}, precision {d['precision']:.3f} [M]")
    print(f"\nwrote {out}")


if __name__ == "__main__":
    main()
