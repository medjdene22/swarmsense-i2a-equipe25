#!/usr/bin/env python3
"""
SwarmSense – train the Edge TinyML model and export the Wokwi artifacts.

Reads windows.csv + splits.json produced by prep_dataset.py, trains:
  * baseline : DecisionTree(max_depth=6)           (reference, spec 4.3)
  * edge     : RandomForest(8 trees, max_depth=6)  (exported to the ESP32)
evaluates on the HELD-OUT HIVES (test split), compresses the forest by
rounding every split threshold to a 1/256 lattice (the accuracy loss is
measured), calibrates the vote rule on the validation hives, then writes:
  * edge/wokwi/model.h     – C++ model via micromlgen + the two vote thresholds
  * edge/wokwi/test_data.h – replay test set (F.6, on-device accuracy [M])
  * 04_Donnees/ia/edge_model.joblib, metrics_edge.json

 Vote rule (what the firmware does with the 8 tree votes)
  abnormal = number of trees that did NOT vote "normal"
  * abnormal >= ALERT_VOTES    -> local alert (the Edge decides alone)
  * ESCALATE_VOTES <= abnormal -> the window is handed to the Fog model
 ALERT_VOTES is the smallest count whose false alarms, on out-of-fold votes of
 the calibration hives (ia/alert_policy.py: same hives and budget as the Fog
 threshold), stay under the budget. When no count does, the strictest rule
 (8 of 8) is kept and "alert_votes_meet_budget" is false in metrics_edge.json.
 ESCALATE_VOTES is the largest escalation set that keeps at most
 ESCALATION_BUDGET of these windows out of the "clear" cases.

Usage:
  python3 make_edge_artifacts.py --prep ../04_Donnees/prepared_real --edge ../edge/wokwi
"""
import argparse
import json
import os

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score
from sklearn.tree import DecisionTreeClassifier

from alert_policy import (FALSE_ALARMS_PER_HIVE_MONTH, calibration_hives, edge_alert_votes,
                          false_alarms_allowed)
from edge_rule import hard_votes, named_class, quantize_tree_thresholds, vote_rule
from metrics_events import alert_report
from prep_dataset import FEATURES

CLASS_NAME = ["normal", "pre-swarm", "imminent", "post-swarm"]
ESCALATION_BUDGET = 0.15    # share of windows the Edge may hand to the Fog
FOREST = dict(n_estimators=8, max_depth=6, random_state=0, class_weight="balanced_subsample")


def nan0(X):
    """NaN -> 0.0 exactly like the firmware does (computeFeatures imputation),
    so the exported C tree behaves identically to the sklearn evaluation."""
    return np.nan_to_num(X, nan=0.0)


def fit_forest(tr):
    return RandomForestClassifier(**FOREST).fit(nan0(tr[FEATURES].to_numpy()), tr["label"].to_numpy())


def edge_out_of_fold(win, hives, shipped):
    """Abnormal-vote count for every window of `hives`, each predicted by a
    forest that never saw that hive: a training hive gets a forest refitted
    without it, a validation hive gets `shipped` (which never saw it).
    Returns one row per window: hive_key, label, abnormal, and the columns
    event_metrics (metrics_events.py) needs."""
    train = win[(win["split"] == "train") & win["usable"]]
    rows = []
    for h in hives:
        te = win[win["hive_key"] == h]
        clf = fit_forest(train[train["hive_key"] != h]) if (train["hive_key"] == h).any() else shipped
        votes = hard_votes(clf, nan0(te[FEATURES].to_numpy()))
        rows.append(pd.DataFrame({"hive_key": int(h), "label": te["label"].to_numpy(),
                                  "abnormal": votes.shape[0] - (votes == 0).sum(axis=0),
                                  "t_center": te["t_center"].to_numpy(),
                                  "dist_swarm_s": te["dist_swarm_s"].to_numpy()}))
    return pd.concat(rows, ignore_index=True)


def evaluate(name, clf, X, y):
    y_pr = clf.predict(X)
    rep = classification_report(y, y_pr, output_dict=True, zero_division=0, labels=[0, 1, 2, 3])
    return {
        "model": name,
        "accuracy": accuracy_score(y, y_pr),
        "f1_macro": f1_score(y, y_pr, average="macro", zero_division=0),
        "per_class": {CLASS_NAME[i]: rep.get(str(i), {}) for i in range(4)},
        "confusion": confusion_matrix(y, y_pr, labels=[0, 1, 2, 3]).tolist(),
    }


def export_code(clf, path=None):
    """Export via micromlgen, then expose per-tree votes.

    micromlgen's RandomForest::predict() returns only the hard majority class,
    which made a cascade confidence impossible on-device. We patch the generated
    code minimally: predict(x, votes_out=nullptr) additionally copies the vote
    counts out. predict(x) callers (replay, F.6 checker) are unchanged.
    """
    from micromlgen import port
    code = port(clf)
    sig_old, sig_new = "int predict(float *x) {", "int predict(float *x, uint8_t *votes_out = nullptr) {"
    ret_old, ret_new = ("return classIdx;",
                        "if (votes_out) { for (uint8_t i = 0; i < 4; i++) votes_out[i] = votes[i]; }\n"
                        "                        return classIdx;")
    assert code.count(sig_old) == 1 and code.count(ret_old) == 1 and "votes[4]" in code, \
        "micromlgen output shape changed; update the votes patch in export_code"
    code = code.replace(sig_old, sig_new).replace(ret_old, ret_new)
    if path:
        with open(path, "w") as f:
            f.write(code)
        print(f"wrote {path} ({os.path.getsize(path)} bytes)")
    return code


def export_test_data_h(X, y, path, max_n=300):
    rng = np.random.default_rng(0)
    # balanced replay set so on-device accuracy is not all "normal"
    idx, per_class = [], max(1, max_n // 4)
    for c in sorted(set(y)):
        cand = np.where(y == c)[0]
        idx.extend(rng.choice(cand, min(per_class, len(cand)), replace=False))
    idx = np.array(sorted(idx))
    X, y = X[idx], y[idx]
    with open(path, "w") as f:
        f.write("// generated by ia/make_edge_artifacts.py - do not edit\n")
        f.write("#pragma once\n#include <Arduino.h>\n\n")
        f.write(f"#define NS {len(X)}\n#define NF {X.shape[1]}\n\n")
        f.write("const float X_TEST[NS][NF] PROGMEM = {\n")
        for row in X:
            f.write("  {" + ", ".join(f"{v:.5f}f" for v in row) + "},\n")
        f.write("};\n\nconst uint8_t Y_TEST[NS] PROGMEM = {\n  ")
        f.write(", ".join(str(int(v)) for v in y))
        f.write("\n};\n")
    print(f"wrote {path} (NS={len(X)})")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prep", required=True)
    ap.add_argument("--edge", required=True)
    args = ap.parse_args()

    win = pd.read_csv(os.path.join(args.prep, "windows.csv"))
    with open(os.path.join(args.prep, "splits.json")) as f:
        splits = json.load(f)

    # hive-independent splits; nuisance windows excluded from TRAINING only
    tr = win[(win["split"] == "train") & win["usable"]]
    va = win[win["split"] == "val"]
    te = win[win["split"] == "test"]                 # incl. masked -> false alarms
    X_tr, y_tr = nan0(tr[FEATURES].to_numpy()), tr["label"].to_numpy()
    X_va, y_va = nan0(va[FEATURES].to_numpy()), va["label"].to_numpy()
    X_te, y_te = nan0(te[FEATURES].to_numpy()), te["label"].to_numpy()
    print(f"train {len(X_tr)} | val {len(X_va)} | test {len(X_te)} windows")
    print(f"test hives (never seen in training): {splits['test']}")

    baseline = DecisionTreeClassifier(max_depth=6, random_state=0,
                                      class_weight="balanced").fit(X_tr, y_tr)
    edge = fit_forest(tr)

    # ---- compression: thresholds on a 1/256 lattice, loss measured under the
    # hard-vote rule the exported C code uses
    vote_acc = lambda v: accuracy_score(y_te, np.apply_along_axis(      # noqa: E731
        lambda c: np.bincount(c, minlength=4).argmax(), 0, v))
    acc_before, bytes_before = vote_acc(hard_votes(edge, X_te)), len(export_code(edge).encode())
    for est in edge.estimators_:
        quantize_tree_thresholds(est, grid=256)
    votes_te = hard_votes(edge, X_te)
    acc_after, bytes_after = vote_acc(votes_te), len(export_code(edge).encode())
    print(f"thresholds on a 1/256 grid: accuracy {acc_before:.4f} -> {acc_after:.4f}, "
          f"model.h {bytes_before} -> {bytes_after} bytes")

    # ---- vote rule: alert votes for the deployed false-alarm budget, then the
    # escalation band, both on out-of-fold votes of the calibration hives
    calib_hives = calibration_hives(win)
    print(f"calibration hives (non-test): {calib_hives}")
    oof = edge_out_of_fold(win, calib_hives, edge)
    y_oof, ab_oof = oof["label"].to_numpy(), oof["abnormal"].to_numpy()
    alert_votes = edge_alert_votes(ab_oof, y_oof, false_alarms_allowed(oof))
    meets_budget = alert_votes <= 8
    if not meets_budget:             # no count meets the budget: keep the strictest rule
        print(f"no vote count meets the budget of {FALSE_ALARMS_PER_HIVE_MONTH} false alarms "
              "per hive-month: the Edge alerts only when all trees agree (8/8)")
        alert_votes = 8
    n_trees = edge.n_estimators
    table = []
    for esc in range(1, alert_votes):
        escalated = (ab_oof >= esc) & (ab_oof < alert_votes)
        table.append({"escalate_votes": esc, "escalation_rate": float(escalated.mean()),
                      "swarm_windows_raised": float((ab_oof[y_oof != 0] >= esc).mean())})
    within = [r for r in table if r["escalation_rate"] <= ESCALATION_BUDGET]
    escalate_votes = (within[0]["escalate_votes"] if within else alert_votes) if table else alert_votes
    calib_events = alert_report(oof, y_oof, ab_oof / n_trees, ab_oof >= alert_votes,
                                rule="out of fold")["events"]
    print(f"vote rule: alert >= {alert_votes}/{n_trees} abnormal votes, escalate >= {escalate_votes}/{n_trees}"
          f" (budget {FALSE_ALARMS_PER_HIVE_MONTH} false alarms per hive-month, "
          f"{calib_events['false_alarms_per_hive_month'] or 0:.1f} measured on the calibration hives, "
          f"events {calib_events['detected_7d']}/{calib_events['events']} detected)")

    # ---- test-hive results
    alerted, escalated = vote_rule(votes_te, alert_votes, escalate_votes)
    abnormal = votes_te.shape[0] - (votes_te == 0).sum(axis=0)
    named = named_class(votes_te)
    ia_dir = os.path.join(os.path.dirname(os.path.abspath(args.prep)), "ia")
    os.makedirs(ia_dir, exist_ok=True)
    results = {
        "features": FEATURES,
        "splits": {"train_hives": splits["train"], "val_hives": splits["val"],
                   "test_hives": splits["test"]},
        "baseline_decision_tree": evaluate("baseline_dt", baseline, X_te, y_te),
        "edge_random_forest": evaluate("edge_rf", edge, X_te, y_te),
        "val_edge_random_forest": evaluate("edge_rf_val", edge, X_va, y_va),
        "export_rule": {"note": "hard majority vote of the 8 trees, as exported to model.h",
                        "accuracy": acc_after},
        "compression": {"rule": "split thresholds rounded to a 1/256 lattice",
                        "accuracy_before": acc_before, "accuracy_after": acc_after,
                        "accuracy_loss": acc_before - acc_after,
                        "model_h_bytes_before": bytes_before, "model_h_bytes_after": bytes_after},
        "vote_rule": {"alert_votes": alert_votes, "escalate_votes": escalate_votes,
                      "false_alarms_per_hive_month_budget": FALSE_ALARMS_PER_HIVE_MONTH,
                      "alert_votes_meet_budget": meets_budget,
                      "calibration_hives": calib_hives,
                      "calibration_events": calib_events,
                      "escalation_budget": ESCALATION_BUDGET, "escalation_table": table,
                      "test_escalation_rate": float(escalated.mean())},
        "edge_alert_rule_test": alert_report(te.reset_index(drop=True), y_te,
                                             abnormal / votes_te.shape[0],
                                             abnormal >= alert_votes, named,
                                             rule=f"{alert_votes} of {votes_te.shape[0]} trees vote abnormal"),
    }
    mp = os.path.join(ia_dir, "metrics_edge.json")
    with open(mp, "w") as f:
        json.dump(results, f, indent=2, default=float)
    print(json.dumps({k: {kk: results[k][kk] for kk in ("accuracy", "f1_macro")}
                      for k in ("baseline_decision_tree", "edge_random_forest")}, indent=2))
    ev = results["edge_alert_rule_test"]
    print(f"edge alert rule on test: window recall {ev['window']['recall']:.3f} "
          f"precision {ev['window']['precision']:.3f}, events "
          f"{ev['events']['detected_7d']}/{ev['events']['events']}")

    # ---- artifacts
    code = export_code(edge)
    code += (f"\n// Decision thresholds calibrated by ia/make_edge_artifacts.py.\n"
             f"// ALERT_VOTES: trees (of {n_trees}) that must vote abnormal for a local alert.\n"
             f"// ESCALATE_VOTES: abnormal votes from which the window goes to the Fog model.\n"
             f"#define EDGE_ALERT_VOTES {alert_votes}\n"
             f"#define EDGE_ESCALATE_VOTES {escalate_votes}\n")
    model_h = os.path.join(args.edge, "model.h")
    with open(model_h, "w") as f:
        f.write(code)
    print(f"wrote {model_h} ({os.path.getsize(model_h)} bytes)")
    joblib.dump(edge, os.path.join(ia_dir, "edge_model.joblib"))
    export_test_data_h(X_te.astype(np.float32), y_te.astype(int),
                       os.path.join(args.edge, "test_data.h"))
    print(f"wrote {mp}")


if __name__ == "__main__":
    main()
