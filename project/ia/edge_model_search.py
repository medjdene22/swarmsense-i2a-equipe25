#!/usr/bin/env python3
"""
SwarmSense – Edge model search (reproducible evidence for the shipped config).

Trains the candidate family considered for the Edge node on the train hives
only, evaluates on val AND test held-out hives, and reports micromlgen C++
size for each. Conclusion of the recorded run (prepared_real):
no variant beat the shipped RF(8, depth6, balanced_subsample) on val
macro-F1 by more than noise (all within 0.240-0.249); train+val training
gave a small test gain but destroys the clean val estimate and grows the
model to ~99 KB, so the shipped protocol (train hives only) was kept.

Usage:
  python3 edge_model_search.py --prep ../04_Donnees/prepared_real \
      --out ../04_Donnees/ia/edge_model_search.json
"""
import argparse
import json
import os

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, balanced_accuracy_score, f1_score

from prep_dataset import FEATURES

CANDIDATES = {
    "rf8_d6_balanced_subsample_SHIPPED": dict(n_estimators=8, max_depth=6, class_weight="balanced_subsample"),
    "rf8_d6_balanced": dict(n_estimators=8, max_depth=6, class_weight="balanced"),
    "rf8_d6_leaf5": dict(n_estimators=8, max_depth=6, class_weight="balanced_subsample", min_samples_leaf=5),
    "rf8_d6_leaf10": dict(n_estimators=8, max_depth=6, class_weight="balanced_subsample", min_samples_leaf=10),
    "rf8_d4_balanced_subsample": dict(n_estimators=8, max_depth=4, class_weight="balanced_subsample"),
    "rf8_d6_ccp0.001": dict(n_estimators=8, max_depth=6, class_weight="balanced_subsample", ccp_alpha=0.001),
    "rf16_d6_leaf5": dict(n_estimators=16, max_depth=6, class_weight="balanced_subsample", min_samples_leaf=5),
    "rf8_d8_leaf5": dict(n_estimators=8, max_depth=8, class_weight="balanced_subsample", min_samples_leaf=5),
}


def metrics(y, p):
    return {"accuracy": float(accuracy_score(y, p)),
            "balanced_accuracy": float(balanced_accuracy_score(y, p)),
            "f1_macro": float(f1_score(y, p, average="macro", zero_division=0))}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prep", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    win = pd.read_csv(os.path.join(args.prep, "windows.csv"))
    tr = win[(win.split == "train") & win.usable]
    va = win[(win.split == "val") & win.usable]
    te = win[win.split == "test"]
    nan0 = lambda X: np.nan_to_num(X, nan=0.0)  # noqa: E731 (firmware imputation)
    X = {s: nan0(d[FEATURES].to_numpy()) for s, d in (("train", tr), ("val", va), ("test", te))}
    y = {s: d.label.to_numpy() for s, d in (("train", tr), ("val", va), ("test", te))}

    from micromlgen import port
    results = {}
    for name, kw in CANDIDATES.items():
        clf = RandomForestClassifier(random_state=0, **kw).fit(X["train"], y["train"])
        results[name] = {"params": kw, "val": metrics(y["val"], clf.predict(X["val"])),
                         "test": metrics(y["test"], clf.predict(X["test"])),
                         "micromlgen_bytes": len(port(clf))}
        print(f"{name:42s} val F1m={results[name]['val']['f1_macro']:.3f} "
              f"test F1m={results[name]['test']['f1_macro']:.3f} bytes={results[name]['micromlgen_bytes']}")

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w") as f:
        json.dump({"protocol": "train hive-disjoint train split, usable only; val+test held-out hives",
                   "candidates": results}, f, indent=2)
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
