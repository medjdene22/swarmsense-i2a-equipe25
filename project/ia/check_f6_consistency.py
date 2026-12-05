#!/usr/bin/env python3
"""
SwarmSense – Annex F.6 consistency check: PC model vs exported C model.

Three things are verified against `edge/wokwi/model.h` + `edge/wokwi/test_data.h`
(both exported by ia/make_edge_artifacts.py):

  1. PROVENANCE  – every row of test_data.h exists in the REAL prepared test
                   split (prepared_real/windows.csv, split == "test"), i.e. the
                   replay set was exported from the Senger data, not synthetic.
  2. F.6 AGREEMENT – the exported C model (model.h, compiled here with g++ and
                   a stub Arduino.h) and the PC sklearn forest are run on the
                   SAME inputs (the 300 replay windows) and must return the
                   same class. micromlgen exports the forest as a HARD MAJORITY
                   VOTE of the 8 trees, so the PC reference is computed with
                   that same rule (and also with sklearn's default .predict(),
                   which averages leaf probabilities — reported separately as
                   it differs by design, not by staleness).
  3. DEVICE CROSS-CHECK – the C-side accuracy is compared with the on-device
                   printout in 03_Simulation/logs/wokwi_replay.log
                   ("Accuracy on the Edge: 0.320 (N=300)").

Labels: all accuracies are [M] measured on the same 300 replay windows.

Usage:
  python3 check_f6_consistency.py --prep ../04_Donnees/prepared_real \
      --edge ../edge/wokwi --log ../03_Simulation/logs/wokwi_replay.log
Exit code 0 iff provenance + agreement pass.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

import numpy as np
import pandas as pd

from prep_dataset import FEATURES

# tolerances (stated, not silent): inputs are stored at 5 decimals, the C side
# runs float32 -> double promotions while sklearn uses float64 throughout, so
# a handful of borderline splits may flip. PASS needs >= 99 % agreement and a
# device/PC accuracy gap <= 0.01.
AGREE_MIN = 0.99
ACC_GAP_MAX = 0.01


def parse_test_data_h(path):
    src = open(path).read()
    ns = int(re.search(r"#define NS (\d+)", src).group(1))
    nf = int(re.search(r"#define NF (\d+)", src).group(1))
    x_part = src.split("X_TEST[NS][NF] PROGMEM = {", 1)[1].split("};", 1)[0]
    xs = re.findall(r"\{([^{}]*)\}", x_part)
    X = np.array([[float(v.rstrip("f")) for v in row.split(",")] for row in xs],
                 dtype=np.float64)
    y_part = src.split("Y_TEST[NS] PROGMEM = {", 1)[1]
    y = np.array([int(v) for v in re.findall(r"\d+", y_part.split("};")[0])], dtype=int)
    assert X.shape == (ns, nf) and y.shape == (ns,), (X.shape, y.shape, ns, nf)
    return X, y


ARDUINO_STUB = """#pragma once
#include <cstdint>
#define PROGMEM
#define pgm_read_byte(addr) (*(const uint8_t *)(addr))
#define pgm_read_float(addr) (*(const float *)(addr))
"""


def run_c_model(edge_dir, X, y, workdir):
    """Compile model.h + test_data.h with a stub Arduino.h, replay, return
    (predictions, accuracy) — the exact code path the ESP32 firmware runs."""
    inc = os.path.join(workdir, "inc")
    os.makedirs(inc, exist_ok=True)
    with open(os.path.join(inc, "Arduino.h"), "w") as f:
        f.write(ARDUINO_STUB)
    cpp = os.path.join(workdir, "f6_harness.cpp")
    with open(cpp, "w") as f:
        f.write("""
#include <Arduino.h>   // firmware includes this first (Arduino.h provides uint8_t)
#include <cstdio>
#include "model.h"
#include "test_data.h"
int main() {
    int ok = 0;
    for (int i = 0; i < NS; i++) {
        float x[NF];
        for (int j = 0; j < NF; j++) x[j] = X_TEST[i][j];
        int p = Eloquent::ML::Port::RandomForest().predict(x);
        if (p == (int)Y_TEST[i]) ok++;
        printf("%d %d %d\\n", i, p, (int)Y_TEST[i]);
    }
    fprintf(stderr, "C accuracy: %.3f (N=%d)\\n", (float)ok / NS, NS);
    return 0;
}
""")
    exe = os.path.join(workdir, "f6_harness")
    cmd = ["g++", "-O2", "-I", inc, "-I", edge_dir, cpp, "-o", exe]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"g++ failed:\n{r.stderr[:2000]}")
    out = subprocess.run([exe], capture_output=True, text=True)
    rows = [ln.split() for ln in out.stdout.strip().splitlines()]
    pred = np.array([int(r[1]) for r in rows], dtype=int)
    acc = float(re.search(r"accuracy: ([0-9.]+)", out.stderr).group(1))
    return pred, acc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prep", required=True)
    ap.add_argument("--edge", required=True)
    ap.add_argument("--log", default=None)
    ap.add_argument("--joblib", default=None,
                    help="PC model (default: <prep>/../ia/edge_model.joblib)")
    args = ap.parse_args()

    td_path = os.path.join(args.edge, "test_data.h")
    mh_path = os.path.join(args.edge, "model.h")
    X, y = parse_test_data_h(td_path)
    print(f"test_data.h: NS={len(X)} NF={X.shape[1]}  "
          f"label counts {dict(zip(*np.unique(y, return_counts=True)))}")

    results = {}

    # ---- 1. provenance: replay rows must come from the REAL test split ----
    win = pd.read_csv(os.path.join(args.prep, "windows.csv"),
                      usecols=["split", "hive_key", "label"] + FEATURES)
    te = win[win["split"] == "test"]
    # row keys in ORDER, encoded exactly as export_test_data_h writes them
    # (NaN->0, float32, "%.5f")
    arr = np.nan_to_num(te[FEATURES].to_numpy().astype(np.float32), nan=0.0)
    row_keys = [tuple(f"{v:.5f}" for v in r) for r in arr]
    test_key_set = set(row_keys)
    lab_lookup = {}
    for k, lab in zip(row_keys, te["label"].to_numpy()):
        lab_lookup.setdefault(k, set()).add(int(lab))
    replay_keys = [tuple(f"{v:.5f}" for v in r) for r in X.astype(np.float32)]
    n_in_test = sum(k in test_key_set for k in replay_keys)
    n_lab_ok = sum(int(y[i]) in lab_lookup.get(replay_keys[i], set())
                   for i in range(len(y)))
    results["provenance"] = {
        "rows_in_real_test_split": f"{n_in_test}/{len(X)}",
        "labels_match": f"{n_lab_ok}/{len(X)}",
        "pass": n_in_test == len(X) and n_lab_ok == len(X),
    }

    # ---- 2. PC vs C on the SAME inputs ------------------------------------
    joblib_path = args.joblib or os.path.join(
        args.prep, "..", "ia", "edge_model.joblib")
    import joblib
    pc = joblib.load(joblib_path)
    X32 = X.astype(np.float32).astype(np.float64)   # inputs as the device reads them
    # PC reference A: the SAME aggregation rule micromlgen exports (hard vote)
    votes = np.stack([t.predict(X32) for t in pc.estimators_]).astype(int)
    y_pc_vote = np.array([np.bincount(votes[:, i], minlength=4).argmax()
                          for i in range(votes.shape[1])])
    acc_pc_vote = float((y_pc_vote == y).mean())
    # PC reference B: sklearn's default .predict() (argmax of mean leaf probs)
    y_pc = pc.predict(X32).astype(int)
    acc_pc = float((y_pc == y).mean())

    with tempfile.TemporaryDirectory(prefix="f6_") as wd:
        y_c, acc_c = run_c_model(os.path.abspath(args.edge), X, y, wd)
    agree_vote = float((y_pc_vote == y_c).mean())
    agree_proba = float((y_pc == y_c).mean())
    results["f6_pc_vs_c"] = {
        "pc_hard_vote_accuracy": acc_pc_vote,
        "pc_sklearn_proba_accuracy": acc_pc,
        "c_accuracy": acc_c,
        "agreement_export_rule": agree_vote,
        "agreement_vs_sklearn_predict": agree_proba,
        "n_disagree_export_rule": int((y_pc_vote != y_c).sum()),
        "n_disagree_vs_sklearn_predict": int((y_pc != y_c).sum()),
        "note": "micromlgen exports a hard majority vote of the 8 trees, "
                "sklearn .predict() averages leaf probabilities; F.6 compares "
                "the exported C model with the PC forest under the SAME "
                "(export) rule — the other figure documents the rule gap",
        "pass": agree_vote >= AGREE_MIN,
        "tolerance": f"agreement >= {AGREE_MIN}",
    }

    # ---- 3. device printout cross-check -----------------------------------
    device_acc = None
    if args.log and os.path.exists(args.log):
        m = re.search(r"Accuracy on the Edge: ([0-9.]+) \(N=(\d+)\)",
                      open(args.log).read())
        if m:
            device_acc = float(m.group(1))
            device_n = int(m.group(2))
            results["device"] = {
                "log": args.log,
                "accuracy": device_acc,
                "n": device_n,
                "gap_vs_c": abs(device_acc - acc_c),
                "gap_vs_pc": abs(device_acc - acc_pc),
                "pass": device_n == len(X) and abs(device_acc - acc_c) <= ACC_GAP_MAX,
            }

    # ---- report -----------------------------------------------------------
    print("\nANNEX F.6 CONSISTENCY CHECK")
    print(f"  replay windows N={len(X)} · labels {['normal','pre-swarm','imminent','post-swarm']}")
    p = results["provenance"]
    print(f"\n[1] provenance (test_data.h -> prepared_real test split)")
    print(f"    rows found in REAL test split : {p['rows_in_real_test_split']}")
    print(f"    labels match                  : {p['labels_match']}")
    print(f"    -> {'PASS' if p['pass'] else 'FAIL'}   (artifacts generated from the real Senger data)")
    f6 = results["f6_pc_vs_c"]
    print(f"\n[2] PC sklearn forest vs exported C model (same 300 inputs)")
    print(f"    C  accuracy [M]                    : {f6['c_accuracy']:.3f}")
    print(f"    PC accuracy, same export rule [M]  : {f6['pc_hard_vote_accuracy']:.3f}")
    print(f"    agreement (export rule) [M]        : {100*f6['agreement_export_rule']:.1f}% "
          f"({f6['n_disagree_export_rule']} window(s) differ)")
    print(f"    PC accuracy, sklearn .predict() [M]: {f6['pc_sklearn_proba_accuracy']:.3f}")
    print(f"    agreement vs sklearn .predict()    : {100*f6['agreement_vs_sklearn_predict']:.1f}% "
          f"({f6['n_disagree_vs_sklearn_predict']} window(s) differ)  "
          f"<- rule gap (hard vote vs leaf-probability average), NOT staleness")
    print(f"    -> {'PASS' if f6['pass'] else 'FAIL'}   (tolerance: >= {AGREE_MIN:.0%} under the export rule)")
    if "device" in results:
        d = results["device"]
        print(f"\n[3] on-device printout ({os.path.basename(d['log'])})")
        print(f"    device accuracy [M]               : {d['accuracy']:.3f} (N={d['n']})")
        print(f"    |device - C| = {d['gap_vs_c']:.3f} · |device - PC(rule)| = "
              f"{abs(d['accuracy'] - f6['pc_hard_vote_accuracy']):.3f} · "
              f"|device - PC(sklearn predict)| = {d['gap_vs_pc']:.3f}")
        print(f"    -> {'PASS' if d['pass'] else 'FAIL'}   (tolerance: <= {ACC_GAP_MAX} vs C)")
    else:
        print("\n[3] on-device printout: no log given/found (device check skipped)")

    ok = results["provenance"]["pass"] and results["f6_pc_vs_c"]["pass"] \
        and results.get("device", {}).get("pass", True)
    print(f"\nOVERALL: {'PASS' if ok else 'FAIL'}")
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "..", "04_Donnees", "ia", "f6_consistency.json"), "w") as f:
        json.dump(results, f, indent=2, default=float)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
