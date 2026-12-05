#!/usr/bin/env python3
"""
SwarmSense – Fog model: multi-hive fusion with peer-relative anomaly features
(spec 4.1: heavier inference, multi-sensor fusion on the gateway layer).

Input : windows.csv + splits.json from prep_dataset.py
Output: fog/fog/model_fog.joblib  (loaded by fog/fog/service.py)
        04_Donnees/ia/metrics_fog.json

Peer-relative features (project innovation #2):
  A hive is compared to its apiary neighbours measured in the SAME hour.
  Weather (t_out, h) affects all hives alike, so the confounder largely
  cancels: peer_dev_w   = w_step_kg  - median(w_step_kg  of peers)
             peer_dev_grad = grad_cm_mean - median(grad_cm_mean of peers)
  No labels are needed for the peer baseline, and a hive drifting away from
  its siblings is suspicious on its own.

Models (spec 4.3: baseline + advanced):
  * baseline : LogisticRegression on the 8 edge features
  * fog      : HistGradientBoosting on edge + peer features (11 features)

Splits stay hive-independent (no leakage): the test hives are never seen.
Usage:  python3 train_fog_model.py --prep ../04_Donnees/prepared --out ../fog/fog
"""
import argparse
import json
import os

import joblib
import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import (accuracy_score, classification_report,
                             confusion_matrix, f1_score)

from prep_dataset import FEATURES

CLASS_NAME = ["normal", "pre-swarm", "imminent", "post-swarm"]
FOG_FEATURES = FEATURES + ["peer_dev_w", "peer_dev_grad", "peer_dev_slope"]


def add_peer_features(win: pd.DataFrame) -> pd.DataFrame:
    """Deviation of each hive from the apiary median of the same hour bucket."""
    win = win.copy()
    win["hour_bucket"] = pd.to_datetime(win["t_center"]).dt.floor("h")
    grp = win.groupby("hour_bucket")
    med_w = grp["w_step_kg"].transform("median")
    med_g = grp["grad_cm_mean"].transform("median")
    med_s = grp["w_slope_kgh"].transform("median")
    n_hives = grp["hive_key"].transform("nunique")

    # leave-one-out median when only few hives are online: subtract own value
    win["peer_dev_w"] = np.where(n_hives > 1, win["w_step_kg"] - med_w, 0.0)
    win["peer_dev_grad"] = np.where(n_hives > 1, win["grad_cm_mean"] - med_g, 0.0)
    win["peer_dev_slope"] = np.where(n_hives > 1, win["w_slope_kgh"] - med_s, 0.0)
    return win.drop(columns=["hour_bucket"])


def evaluate(name, clf, X, y, feats):
    y_pr = clf.predict(X)
    rep = classification_report(y, y_pr, output_dict=True, zero_division=0)
    return {
        "model": name,
        "features": feats,
        "accuracy": accuracy_score(y, y_pr),
        "f1_macro": f1_score(y, y_pr, average="macro", zero_division=0),
        "per_class": {CLASS_NAME[i]: rep.get(str(i), {}) for i in range(4)},
        "confusion": confusion_matrix(y, y_pr, labels=[0, 1, 2, 3]).tolist(),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prep", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    win = add_peer_features(pd.read_csv(os.path.join(args.prep, "windows.csv")))
    with open(os.path.join(args.prep, "splits.json")) as f:
        splits = json.load(f)

    tr = win[(win["split"] == "train") & win["usable"]]
    va = win[win["split"] == "val"]
    te = win[win["split"] == "test"]

    X_tr, y_tr = tr[FOG_FEATURES].to_numpy(), tr["label"].to_numpy()
    X_te, y_te = te[FOG_FEATURES].to_numpy(), te["label"].to_numpy()
    X_tr_e, X_te_e = tr[FEATURES].to_numpy(), te[FEATURES].to_numpy()
    print(f"fog train {len(X_tr)} | test {len(X_te)} windows | "
          f"test hives {splits['test']}")

    imp = SimpleImputer(strategy="median")
    X_tr_ei = imp.fit_transform(X_tr_e)
    X_te_ei = imp.transform(X_te_e)
    base = LogisticRegression(max_iter=1000, class_weight="balanced").fit(X_tr_ei, y_tr)
    fog_imp = SimpleImputer(strategy="median")
    X_tr_i = fog_imp.fit_transform(X_tr)
    X_te_i = fog_imp.transform(X_te)
    fog = HistGradientBoostingClassifier(max_iter=200, max_depth=6,
                                         random_state=0,
                                         class_weight="balanced").fit(X_tr_i, y_tr)

    results = {
        "baseline_logreg_edge_features": evaluate("baseline_logreg", base, X_te_ei, y_te, FEATURES),
        "fog_hgb_edge_plus_peer": evaluate("fog_hgb", fog, X_te_i, y_te, FOG_FEATURES),
    }

    os.makedirs(args.out, exist_ok=True)
    model_path = os.path.join(args.out, "model_fog.joblib")
    joblib.dump({"model": fog, "features": FOG_FEATURES, "imputer": fog_imp,
                 "classes": CLASS_NAME}, model_path)

    metrics_path = os.path.join(os.path.dirname(args.prep), "ia", "metrics_fog.json")
    os.makedirs(os.path.dirname(metrics_path), exist_ok=True)
    with open(metrics_path, "w") as f:
        json.dump({"splits": splits, **results}, f, indent=2, default=float)

    print(json.dumps({k: {kk: results[k][kk] for kk in ("accuracy", "f1_macro")}
                      for k in results}, indent=2))
    print(f"wrote {model_path} ({os.path.getsize(model_path)} bytes)")
    print(f"wrote {metrics_path}")


if __name__ == "__main__":
    main()
