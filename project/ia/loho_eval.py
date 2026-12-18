#!/usr/bin/env python3
"""
SwarmSense – hive-independent validation study (research contribution).

Motivation (from the systematic review the project references): swarm-detection
studies are often validated with random row splits, which leak hive-specific
signatures into the test set and overstate accuracy. We quantify the gap:

  LOHO  : leave-one-hive-out — train on all hives but one, test on the held-out
          hive (N folds). The strictest generalisation test.
  GROUP : leave-one-group-out — with apiary coordinates (lat, lon) each group
          is an apiary; the public Senger windows carry none, so hives are
          grouped by key (GROUP_SIZE consecutive keys per group). It is a
          proxy, not a true leave-one-apiary-out, and is reported as such.
  ROW   : naive random row split on all windows (the leaky baseline).

The drop between ROW and LOHO is the number the report needs. The classifier
is the shipped Edge forest (make_edge_artifacts.FOREST), scored with argmax.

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

from make_edge_artifacts import FOREST, nan0
from prep_dataset import FEATURES

GROUP_SIZE = 3                # hives per pseudo-group when the data has no apiary


def fit_eval(X_tr, y_tr, X_te, y_te):
    clf = RandomForestClassifier(**FOREST)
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
    X = nan0(win[FEATURES].to_numpy())                     # firmware NaN policy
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

    # 3) leave-one-group-out: apiaries when the data says which hive is where,
    #    otherwise a proxy (documented as such in the output)
    if {"lat", "lon"}.issubset(win.columns):
        group = (win["lat"].astype(str) + "_" + win["lon"].astype(str)).to_numpy()
        group_name, grouping = "leave_one_apiary_out", "apiary = (lat, lon)"
    else:
        group = np.asarray(keys) // GROUP_SIZE
        group_name, grouping = "leave_one_group_out", (
            f"proxy: {GROUP_SIZE} consecutive hive keys per group (no apiary metadata)")
    grouped = []
    for a in sorted(set(group)):
        m_te = group == a
        if m_te.sum() == 0 or len(set(y[m_te])) == 0:
            continue
        grouped.append(fit_eval(X[~m_te], y[~m_te], X[m_te], y[m_te]))

    res = {
        "row_split_random": agg(row),
        "leave_one_hive_out": agg(loho),
        group_name: {**agg(grouped), "grouping": grouping},
        "drop_row_to_loho_acc": agg(row)["accuracy_mean"] - agg(loho)["accuracy_mean"],
        "drop_row_to_group_acc": agg(row)["accuracy_mean"] - agg(grouped)["accuracy_mean"],
    }
    out = args.out or os.path.join(os.path.dirname(args.prep), "ia", "loho_study.json")
    with open(out, "w") as f:
        json.dump(res, f, indent=2, default=float)
    print(json.dumps(res, indent=2))
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
