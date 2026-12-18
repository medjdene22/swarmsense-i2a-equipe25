#!/usr/bin/env python3
"""
SwarmSense – Fog model: multi-hive fusion with peer-relative anomaly features
(spec 4.1: heavier inference on the gateway layer).

Input : windows.csv + splits.json from prep_dataset.py
Output: fog/fog/model_fog.joblib            bundle consumed by fog/fog/model.py
        cloud/models/reference_stats.json   training mean / std per feature (Cloud drift monitor)
        04_Donnees/ia/metrics_fog.json       test-hive results
        04_Donnees/ia/fog_model_selection.json

Peer-relative features (project innovation #2)
  A hive is compared to the other hives measured in the SAME wall-clock hour:
      peer_dev_w    = w_step_kg    - median(w_step_kg    of the other hives)
      peer_dev_grad = grad_cm_mean - median(grad_cm_mean of the other hives)
      peer_dev_slope= w_slope_kgh  - median(w_slope_kgh  of the other hives)
  Weather (t_out, h) acts on all hives alike, so the confounder largely
  cancels. fog/fog/model.py computes the same deviation at serving time.

Decision rule
  The model outputs P(swarm window) = 1 - P(normal). An alert is raised when
  it reaches `threshold`, calibrated for a false-alarm budget of
  FALSE_ALARMS_PER_HIVE_MONTH per hive-month. Taking the argmax under a 99 %
  normal prior almost never fires (the first version flagged 2 of 192 imminent
  windows), so argmax numbers are kept only for comparison.

Model selection
  A small grid, scored by leave-one-hive-out on the non-test hives that contain
  swarm windows. The metric is the average precision of P(swarm window). The
  three test hives are never used for selection or calibration.

Usage:  python3 train_fog_model.py --prep ../04_Donnees/prepared_real --out ../fog/fog
        --skip-selection reuses the configuration recorded in fog_model_selection.json
"""
import argparse
import json
import os
import shutil
import time

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (accuracy_score, average_precision_score,
                             classification_report, confusion_matrix, f1_score)

from alert_policy import (FALSE_ALARMS_PER_HIVE_MONTH, calibration_hives, false_alarms_allowed,
                          fog_threshold)
from metrics_events import alert_report, observed_hive_months
from prep_dataset import FEATURES

CLASS_NAME = ["normal", "pre-swarm", "imminent", "post-swarm"]
FOG_FEATURES = FEATURES + ["peer_dev_w", "peer_dev_grad", "peer_dev_slope"]
OOF_SCORES = "fog_oof_scores.npz"             # calibration scores, shared with alert_budget.py

# (max_depth, learning_rate, max_leaf_nodes, max_iter, class_weight, l2_regularization)
GRID = [
    (6, 0.10, 31, 200, "balanced", 0.0),      # the model shipped before this study
    (6, 0.10, 31, 200, None, 0.0),
    (6, 0.10, 31, 200, "balanced", 1.0),
    (6, 0.10, 15, 200, "balanced", 0.0),
    (4, 0.10, 15, 200, "balanced", 0.0),
    (4, 0.10, 31, 200, None, 0.0),
    (3, 0.10, 8, 300, "balanced", 0.0),
    (8, 0.10, 63, 200, "balanced", 0.0),
    (8, 0.05, 31, 400, "balanced", 0.0),
    (6, 0.05, 15, 400, "balanced", 0.0),
    (4, 0.05, 31, 400, "balanced", 1.0),
    (6, 0.03, 31, 600, "balanced", 0.0),
]


# ----------------------------------------------------------------- features
def leave_one_out_median(values, groups):
    """For each row: the median of `values` over the OTHER rows of its group
    (0.0 when the group has fewer than two finite values). NaNs are not peers."""
    values = np.asarray(values, float)
    out = np.zeros(len(values))
    rows = pd.Series(np.arange(len(values)))
    for idx in rows.groupby(np.asarray(groups)).indices.values():
        idx = np.asarray(idx)
        finite = np.isfinite(values[idx])
        s = np.sort(values[idx][finite])
        m = len(s)
        if m < 2:
            continue
        med = np.empty(m)
        if m % 2:                                   # odd: remove -> even count
            k = (m - 1) // 2
            med[:k] = (s[k] + s[k + 1]) / 2
            med[k] = (s[k - 1] + s[k + 1]) / 2
            med[k + 1:] = (s[k - 1] + s[k]) / 2
        else:                                       # even: remove -> odd count
            k = m // 2
            med[:k], med[k:] = s[k], s[k - 1]
        full = (s[(m - 1) // 2] + s[m // 2]) / 2
        res = np.where(finite, np.nan, full)
        res[finite] = med
        out[idx] = res
    return out


def add_peer_features(win: pd.DataFrame) -> pd.DataFrame:
    """Deviation of each window from the median of the OTHER hives of the same
    wall-clock hour (the same definition as the live Scorer in fog/fog/model.py)."""
    win = win.copy()
    hour = pd.to_datetime(win["t_center"]).dt.floor("h").to_numpy()
    for dev, col in (("peer_dev_w", "w_step_kg"), ("peer_dev_grad", "grad_cm_mean"),
                     ("peer_dev_slope", "w_slope_kgh")):
        v = win[col].to_numpy(float)
        win[dev] = np.where(np.isfinite(v), v - leave_one_out_median(v, hour), np.nan)
    return win


# ------------------------------------------------------------------- models
def hgb(params):
    depth, lr, leaves, iters, weight, l2 = params
    return HistGradientBoostingClassifier(max_depth=depth, learning_rate=lr, max_leaf_nodes=leaves,
                                          max_iter=iters, class_weight=weight,
                                          l2_regularization=l2, random_state=0)


def fit_fog(X, y, params):
    imp = SimpleImputer(strategy="median")
    clf = hgb(params).fit(imp.fit_transform(X), y)
    return clf, imp


def model_p_swarm(model, imp, X):
    """(P(swarm window), full class probabilities)."""
    proba = model.predict_proba(imp.transform(X))
    return 1.0 - proba[:, 0], proba


def params_dict(params):
    depth, lr, leaves, iters, weight, l2 = params
    return {"max_depth": depth, "learning_rate": lr, "max_leaf_nodes": leaves,
            "max_iter": iters, "class_weight": weight, "l2_regularization": l2}


# -------------------------------------------------------- selection + calibration
def out_of_fold(win, hives, params, cache=None):
    """P(swarm) for every window of `hives`, each predicted by a model that never saw that hive.
    Training pool = usable windows of the non-test hives except the evaluated one.
    With `cache` (npz path) the scores are kept and reused for the same hives
    and parameters (the calibration is needed by several scripts)."""
    meta = json.dumps({"hives": [int(h) for h in hives], "params": params_dict(params)}, sort_keys=True)
    if cache and os.path.exists(cache):
        z = np.load(cache, allow_pickle=True)
        if str(z["meta"]) == meta:
            return pd.DataFrame({k: z[k] for k in ("hive_key", "row", "label", "p")})
    pool = win["split"].isin(["train", "val"]) & win["usable"]
    preds = []
    for h in hives:
        fold_t0 = time.time()
        tr = win[pool & (win["hive_key"] != h)]
        te = win[win["hive_key"] == h]
        clf, imp = fit_fog(tr[FOG_FEATURES].to_numpy(), tr["label"].to_numpy(), params)
        p, _ = model_p_swarm(clf, imp, te[FOG_FEATURES].to_numpy())
        preds.append(pd.DataFrame({"hive_key": h, "row": te.index.to_numpy(),
                                   "label": te["label"].to_numpy(), "p": p}))
        print(f"  fold hive {h}: {len(te)} windows ({time.time() - fold_t0:.0f}s)", flush=True)
    oof = pd.concat(preds, ignore_index=True)
    if cache:
        np.savez(cache, meta=meta, hive_key=oof["hive_key"].to_numpy(), row=oof["row"].to_numpy(),
                 label=oof["label"].to_numpy(), p=oof["p"].to_numpy())
    return oof


def select_config(win, hives):
    rows = []
    for params in GRID:
        t0 = time.time()
        oof = out_of_fold(win, hives, params)
        per_hive = {int(h): float(average_precision_score(g["label"] != 0, g["p"]))
                    for h, g in oof.groupby("hive_key")}
        mean_ap = float(np.mean(list(per_hive.values())))
        rows.append({"params": params_dict(params), "mean_ap_swarm": mean_ap, "per_hive_ap": per_hive})
        print(f"  {params_dict(params)} -> mean AP {mean_ap:.3f} ({time.time() - t0:.0f}s)", flush=True)
    best = max(rows, key=lambda r: r["mean_ap_swarm"])
    print(f"selected: {best['params']} (mean AP {best['mean_ap_swarm']:.3f})")
    return rows, best


def calibrate_threshold(win, hives, params, cache=None):
    """False-alarm budget -> P(swarm) threshold, from out-of-fold predictions."""
    oof = out_of_fold(win, hives, params, cache)
    df = win.loc[oof["row"]].reset_index(drop=True)
    normal, swarm = oof[oof["label"] == 0]["p"].to_numpy(), oof[oof["label"] != 0]["p"].to_numpy()
    allowed = false_alarms_allowed(df)
    thr = fog_threshold(normal, allowed)
    info = {"false_alarms_per_hive_month_budget": FALSE_ALARMS_PER_HIVE_MONTH,
            "calibration_hive_months": round(observed_hive_months(df), 1),
            "false_alarms_allowed": round(allowed, 1), "calibration_hives": [int(h) for h in hives],
            "normal_windows": int(len(normal)), "swarm_windows": int(len(swarm)),
            "oof_average_precision_swarm": float(average_precision_score(oof["label"] != 0, oof["p"])),
            "oof_recall_at_threshold": float((swarm >= thr).mean()) if len(swarm) else None}
    return thr, info


# --------------------------------------------------------------- evaluation
def evaluate(name, df, y, proba, thr):
    """argmax metrics (comparable with earlier reports) + the deployed alert rule."""
    y_pr = proba.argmax(axis=1)
    rep = classification_report(y, y_pr, output_dict=True, zero_division=0, labels=[0, 1, 2, 3])
    y_named = proba[:, 1:].argmax(axis=1) + 1
    p = 1.0 - proba[:, 0]
    rule = alert_report(df, y, p, p >= thr, y_named, rule=f"P(swarm window) >= {thr}")
    return {"model": name,
            "accuracy": accuracy_score(y, y_pr),
            "f1_macro": f1_score(y, y_pr, average="macro", zero_division=0),
            "per_class": {CLASS_NAME[i]: rep.get(str(i), {}) for i in range(4)},
            "confusion": confusion_matrix(y, y_pr, labels=[0, 1, 2, 3]).tolist(),
            "alert_rule": rule}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prep", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--skip-selection", action="store_true")
    args = ap.parse_args()
    t_start = time.time()

    win = add_peer_features(pd.read_csv(os.path.join(args.prep, "windows.csv")))
    with open(os.path.join(args.prep, "splits.json")) as f:
        splits = json.load(f)
    ia_dir = os.path.join(os.path.dirname(os.path.abspath(args.prep)), "ia")
    os.makedirs(ia_dir, exist_ok=True)

    swarm_hives = sorted(win.loc[win["label"] != 0, "hive_key"].unique())
    test_hives = set(splits["test"])
    select_hives = [h for h in swarm_hives if h not in test_hives]
    print(f"train/val/test windows: {win['split'].value_counts().to_dict()}")
    print(f"selection hives (non-test, with swarm windows): {select_hives}")

    # ---- 1. model selection on non-test hives only
    sel_path = os.path.join(ia_dir, "fog_model_selection.json")
    if args.skip_selection and os.path.exists(sel_path):
        with open(sel_path) as f:
            best = json.load(f)["selected"]
        params = tuple(best["params"][k] for k in
                       ("max_depth", "learning_rate", "max_leaf_nodes", "max_iter",
                        "class_weight", "l2_regularization"))
        print(f"reusing selected configuration {best['params']}")
    else:
        print("model selection (leave-one-hive-out on non-test swarm hives):")
        rows, best = select_config(win, select_hives)
        params = tuple(best["params"][k] for k in
                       ("max_depth", "learning_rate", "max_leaf_nodes", "max_iter",
                        "class_weight", "l2_regularization"))

    # ---- 2. threshold for the false-alarm budget (non-test hives only)
    calib_hives = calibration_hives(win)
    thr, calib = calibrate_threshold(win, calib_hives, params,
                                     os.path.join(ia_dir, OOF_SCORES))
    print(f"alert threshold P(swarm) >= {thr:.4f} "
          f"(budget {FALSE_ALARMS_PER_HIVE_MONTH} false alarms per hive-month)")

    # ---- 3. final models: Fog (train hives only) + baseline
    tr = win[(win["split"] == "train") & win["usable"]]
    te = win[win["split"] == "test"]                    # nuisance-masked windows kept: false alarms count
    X_tr, y_tr = tr[FOG_FEATURES].to_numpy(), tr["label"].to_numpy()
    X_te, y_te = te[FOG_FEATURES].to_numpy(), te["label"].to_numpy()
    te = te.reset_index(drop=True)
    print(f"fog train {len(X_tr)} | test {len(X_te)} windows | test hives {sorted(test_hives)}")

    fog, fog_imp = fit_fog(X_tr, y_tr, params)
    base_imp = SimpleImputer(strategy="median")
    base = LogisticRegression(max_iter=1000, class_weight="balanced").fit(
        base_imp.fit_transform(tr[FEATURES].to_numpy()), y_tr)

    results = {
        "baseline_logreg_edge_features": evaluate(
            "baseline_logreg", te, y_te, base.predict_proba(base_imp.transform(te[FEATURES].to_numpy())), thr),
        "fog_hgb_edge_plus_peer": evaluate(
            "fog_hgb", te, y_te, fog.predict_proba(fog_imp.transform(X_te)), thr),
    }

    # ---- 4. artifacts: the Fog image ships the model, and the Cloud registry
    # directory gets the same file (published as v1 on the first start)
    os.makedirs(args.out, exist_ok=True)
    model_path = os.path.join(args.out, "model_fog.joblib")
    project = os.path.dirname(os.path.dirname(os.path.abspath(args.out)))
    registry_dir = os.path.join(project, "cloud", "models")
    os.makedirs(registry_dir, exist_ok=True)
    reference = {feat: {"mean": float(np.nanmean(tr[feat])), "std": float(np.nanstd(tr[feat]))}
                 for feat in FEATURES}
    joblib.dump({"format": 1, "model": fog, "features": FOG_FEATURES, "imputer": fog_imp,
                 "classes": CLASS_NAME, "threshold": thr, "p_kind": "p_swarm",
                 "params": params_dict(params), "trained_on": {"hives": splits["train"],
                                                               "windows": int(len(tr))},
                 "reference": reference}, model_path)
    shutil.copyfile(model_path, os.path.join(registry_dir, "model_fog.joblib"))
    ref_path = os.path.join(registry_dir, "reference_stats.json")
    with open(ref_path, "w") as f:
        json.dump({"source": "train split of prepared_real (usable windows)",
                   "features": reference, "alert_threshold": thr,
                   "false_alarms_per_hive_month_budget": FALSE_ALARMS_PER_HIVE_MONTH}, f, indent=2)

    metrics = {"splits": splits, "selected_params": params_dict(params),
               "calibration": calib, **results}
    with open(os.path.join(ia_dir, "metrics_fog.json"), "w") as f:
        json.dump(metrics, f, indent=2, default=float)
    if not (args.skip_selection and os.path.exists(sel_path)):
        with open(sel_path, "w") as f:
            json.dump({"selected": best, "grid": rows}, f, indent=2, default=float)

    for k in ("baseline_logreg_edge_features", "fog_hgb_edge_plus_peer"):
        r = results[k]
        print(f"{r['model']}: argmax acc {r['accuracy']:.3f} F1_macro {r['f1_macro']:.3f} | "
              f"alert rule: window recall {r['alert_rule']['window']['recall']:.3f} "
              f"precision {r['alert_rule']['window']['precision']:.3f}, "
              f"events {r['alert_rule']['events']['detected_7d']}/{r['alert_rule']['events']['events']}, "
              f"{r['alert_rule']['events']['false_alarms_per_hive_month'] or 0:.2f} false alarms/hive-month")
    print(f"wrote {model_path} ({os.path.getsize(model_path)} bytes)")
    print(f"wrote {ref_path}")
    print(f"done in {time.time() - t_start:.0f}s")


if __name__ == "__main__":
    main()
