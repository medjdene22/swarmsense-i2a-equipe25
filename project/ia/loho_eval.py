#!/usr/bin/env python3
"""
SwarmSense – hive-independent validation study (research contribution).

Motivation (from the systematic review the project references): swarm-detection
studies are often validated with random row splits, which leak hive-specific
signatures into the test set and overstate accuracy. We quantify the gap:

  LOHO  : leave-one-hive-out — train on all hives but one, test on the held-out
          hive (N folds). The strictest generalisation test.
  LOAO  : leave-one-apiary-out — hives are grouped by (lat, lon) apiary;
          train on all apiaries but one, test on the unseen apiary.
  ROW   : naive random row split on all windows (the leaky baseline).

The drop between ROW and LOHO/LOAO is the number the report needs.

Output: 04_Donnees/ia/loho_study.json
Usage:  python3 loho_eval.py --prep ../04_Donnees/prepared [--folds 14]
"""
import argparse
import json
import os

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import train_test_split

from prep_dataset import FEATURES


def fit_eval(X_tr, y_tr, X_te, y_te):
    clf = RandomForestClassifier(n_estimators=8, max_depth=6, random_state=0,
                                 class_weight="balanced")
    clf.fit(X_tr, y_tr)
    y_pr = clf.predict(X_te)
    return accuracy_score(y_te, y_pr), f1_score(y_te, y_pr, average="macro",
                                                zero_division=0)


def agg(vals):
    a = [v[0] for v in vals]
    f = [v[1] for v in vals]
    return {"accuracy_mean": float(np.mean(a)), "accuracy_std": float(np.std(a)),
            "f1_macro_mean": float(np.mean(f)), "f1_macro_std": float(np.std(f)),
            "folds": len(vals)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prep", required=True)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    win = pd.read_csv(os.path.join(args.prep, "windows.csv"))
    win = win[win["usable"]]                       # nuisance windows excluded
    X = np.nan_to_num(win[FEATURES].to_numpy(), nan=0.0)   # firmware NaN policy
    y = win["label"].to_numpy()
    keys = win["hive_key"].to_numpy()

    # 1) leaky baseline: random row split
    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.2, random_state=0)
    row = [fit_eval(X_tr, y_tr, X_te, y_te)]

    # 2) leave-one-hive-out
    loho = []
    for k in sorted(set(keys)):
        m_te = keys == k
        if len(set(y[m_te])) == 0:
            continue
        loho.append(fit_eval(X[~m_te], y[~m_te], X[m_te], y[m_te]))

    # 3) leave-one-apiary-out (apiary = coarse lat/lon group if present)
    loao = []
    if {"lat", "lon"}.issubset(win.columns):
        apiary = (win["lat"].astype(str) + "_" + win["lon"].astype(str)).to_numpy()
    else:
        # fallback: pseudo-apiaries of 3 consecutive hive keys
        apiary = keys // 3
    for a in sorted(set(apiary)):
        m_te = apiary == a
        if m_te.sum() == 0 or len(set(y[m_te])) == 0:
            continue
        loao.append(fit_eval(X[~m_te], y[~m_te], X[m_te], y[m_te]))

    res = {
        "row_split_random": agg(row),
        "leave_one_hive_out": agg(loho),
        "leave_one_apiary_out": agg(loao),
        "drop_row_to_loho_acc": agg(row)["accuracy_mean"] - agg(loho)["accuracy_mean"],
        "drop_row_to_loao_acc": agg(row)["accuracy_mean"] - agg(loao)["accuracy_mean"],
    }
    out = args.out or os.path.join(os.path.dirname(args.prep), "ia", "loho_study.json")
    with open(out, "w") as f:
        json.dump(res, f, indent=2, default=float)
    print(json.dumps(res, indent=2))
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
