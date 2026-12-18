#!/usr/bin/env python3
"""
Alert operating point: false-alarm budget -> threshold, for the Edge rule and
the Fog model.

A swarm alarm trades detections against false alarms. For each budget
(alerts per calendar month of observation, outside any swarm period) this
script derives the threshold that meets the budget on non-test hives, then
measures what each model achieves with it:
  * out-of-fold, on the calibration hives of ia/alert_policy.py (every
    non-test hive with a swarm event + hives without any)
  * on the held-out test hives (confirmation)

Thresholds are derived without ever looking at a test hive. The deployed
budget is ia/alert_policy.py: FALSE_ALARMS_PER_HIVE_MONTH, used by
train_fog_model.py (Fog threshold) and make_edge_artifacts.py (Edge votes).

Output: 04_Donnees/ia/alert_budget.json + the printed table.
Usage: python3 alert_budget.py --prep ../04_Donnees/prepared_real
"""
import argparse
import json
import os

import joblib
import numpy as np
import pandas as pd

from alert_policy import (calibration_hives, edge_alert_votes, false_alarms_allowed,
                          fog_threshold)
from edge_rule import hard_votes
from make_edge_artifacts import edge_out_of_fold, nan0
from metrics_events import event_metrics, window_metrics
from prep_dataset import FEATURES
from train_fog_model import FOG_FEATURES, OOF_SCORES, add_peer_features, model_p_swarm, out_of_fold

BUDGETS = [3, 7, 15, 30, 60, 90, 180]        # false alarms per hive-month


def report(df, y, flagged):
    w, e = window_metrics(y, flagged), event_metrics(df, flagged)
    return {"window_recall": w["recall"], "window_precision": w["precision"],
            "flag_rate": w["flag_rate"],
            "events_detected": f"{e['detected_7d']}/{e['events']}",
            "events_detected_before": e["detected_before"],
            "random_event_recall": round(e["random_event_recall"], 3),
            "median_lead_hours": e["median_lead_hours"],
            "false_alarms_per_hive_month": e["false_alarms_per_hive_month"] or 0.0}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prep", default=os.path.join("..", "04_Donnees", "prepared_real"))
    args = ap.parse_args()
    data_dir = os.path.dirname(os.path.abspath(args.prep))       # 04_Donnees
    ia_dir = os.path.join(data_dir, "ia")
    project = os.path.dirname(data_dir)                          # project/
    bundle = joblib.load(os.path.join(project, "fog", "fog", "model_fog.joblib"))

    win = add_peer_features(pd.read_csv(os.path.join(args.prep, "windows.csv")))
    with open(os.path.join(args.prep, "splits.json")) as f:
        splits = json.load(f)
    calib_hives = calibration_hives(win)
    te = win[win["split"] == "test"].reset_index(drop=True)
    y_te = te["label"].to_numpy()

    # ---- Fog scores: out of fold on the calibration hives (cached by train_fog_model.py)
    params = tuple(bundle["params"][k] for k in ("max_depth", "learning_rate", "max_leaf_nodes",
                                                 "max_iter", "class_weight", "l2_regularization"))
    oof = out_of_fold(win, calib_hives, params, os.path.join(ia_dir, OOF_SCORES))
    cal_df = win.loc[oof["row"]].reset_index(drop=True)
    y_cal, p_cal = oof["label"].to_numpy(), oof["p"].to_numpy()
    p_te, _ = model_p_swarm(bundle["model"], bundle["imputer"], te[FOG_FEATURES].to_numpy())

    # ---- Edge votes: out of fold on the same hives (edge_out_of_fold keeps the time columns)
    edge = joblib.load(os.path.join(ia_dir, "edge_model.joblib"))
    e_oof = edge_out_of_fold(win, calib_hives, edge)
    ab_cal = e_oof["abnormal"].to_numpy()
    v_te = hard_votes(edge, nan0(te[FEATURES].to_numpy()))
    ab_te = v_te.shape[0] - (v_te == 0).sum(axis=0)

    rows = []
    y_edge = e_oof["label"].to_numpy()
    for budget in BUDGETS:
        allowed = false_alarms_allowed(cal_df, budget)       # same windows for both models
        thr = fog_threshold(p_cal[y_cal == 0], allowed)
        a = edge_alert_votes(ab_cal, y_edge, allowed)
        rows.append({
            "false_alarms_per_hive_month_budget": budget,
            "fog": {"threshold": round(thr, 4),
                    "calibration_hives": report(cal_df, y_cal, p_cal >= thr),
                    "test_hives": report(te, y_te, p_te >= thr)},
            # no count meets the budget -> the strictest rule (8 of 8) and its cost
            "edge": {"alert_votes": min(a, 8), "meets_budget": a <= 8,
                     "calibration_hives": report(e_oof, y_edge, ab_cal >= min(a, 8)),
                     "test_hives": report(te, y_te, ab_te >= min(a, 8))},
        })

    with open(os.path.join(ia_dir, "alert_budget.json"), "w") as f:
        json.dump({"note": "thresholds derived on non-test hives only (out of fold); false alarms "
                           "per calendar month of observation; Edge: 8 of 8 = no vote count meets "
                           "the budget",
                   "calibration_hives": calib_hives, "test_hives": splits["test"],
                   "rows": rows}, f, indent=2)
    for side in ("fog", "edge"):
        print(f"\n== {side}: false-alarm budget -> what the alert achieves")
        print("   windows: recall / precision of swarm windows; episodes: detected in the 8 days around the "
              "event (x before it); chance: what random alerts at the measured false-alarm rate would achieve")
        for r in rows:
            s = r[side]
            name = s.get("threshold", s.get("alert_votes"))
            o, t = s["calibration_hives"], s["test_hives"]
            print(f"  budget {r['false_alarms_per_hive_month_budget']:>3}/hive-month  rule {name!s:>7}"
                  f"{'*' if s.get('meets_budget') is False else ' '} "
                  f"non-test: {o['window_recall']:.2f}/{o['window_precision']:.3f} "
                  f"episodes {o['events_detected']:>5} ({o['events_detected_before']} before) "
                  f"lead {o['median_lead_hours']}h  "
                  f"test: {t['window_recall']:.2f}/{t['window_precision']:.3f} "
                  f"episodes {t['events_detected']:>5} ({t['events_detected_before']} before) "
                  f"FA {t['false_alarms_per_hive_month']:.1f}/hive-month, chance {t['random_event_recall']:.0%}")


if __name__ == "__main__":
    main()
