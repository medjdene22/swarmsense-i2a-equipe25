#!/usr/bin/env python3
"""
SwarmSense – leakage verification (spec 4.3): splits are BY HIVE, never by row.

Loads a prepared dataset (windows.csv + splits.json + prep_stats.json) and
asserts, empirically:

  (a) train/val/test hive-key sets are pairwise disjoint
  (b) every window's hive_key falls in exactly one split (and the window's own
      `split` column agrees with splits.json)
  (c) window / hive / label counts match prep_stats.json
  (d) every LOHO fold is disjoint inside itself: test_hive ∉ train_hives and
      train_hives ∪ {test_hive} == all hives

Prints a PASS/FAIL table. Exit code 0 iff all checks pass.

Usage:
  python3 verify_splits.py --prep ../04_Donnees/prepared_real
"""
import argparse
import json
import os
import sys

import pandas as pd

SPLITS = ("train", "val", "test")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prep", required=True)
    args = ap.parse_args()

    with open(os.path.join(args.prep, "splits.json")) as f:
        splits = json.load(f)
    with open(os.path.join(args.prep, "prep_stats.json")) as f:
        stats = json.load(f)

    win = pd.read_csv(os.path.join(args.prep, "windows.csv"),
                      usecols=["hive_key", "split", "label"])
    rows = []                       # (check, detail, expected, got, ok)

    # ---- hive sets from splits.json -------------------------------------
    hives = {s: set(int(k) for k in splits[s]) for s in SPLITS}
    n_hives = {s: len(hives[s]) for s in SPLITS}

    # (a) pairwise disjointness of the split hive sets
    for a, b in (("train", "val"), ("train", "test"), ("val", "test")):
        inter = hives[a] & hives[b]
        rows.append((f"(a) hives {a} ∩ {b} = ∅", "splits.json", "0", str(len(inter)),
                     len(inter) == 0))

    # (b1) every window hive_key lands in exactly one split
    all_split_hives = hives["train"] | hives["val"] | hives["test"]
    csv_hives = set(win["hive_key"].astype(int))
    orphans = csv_hives - all_split_hives
    unused = all_split_hives - csv_hives
    rows.append(("(b) window hives ⊆ exactly one split", "windows.csv vs splits.json",
                 "0 orphan hives", f"{len(orphans)}", len(orphans) == 0))
    rows.append(("(b) splits.json hives present in data", "splits.json vs windows.csv",
                 "0 unused hives", f"{len(unused)}", len(unused) == 0))

    # (b2) each window's `split` column == the split of its hive key
    mapping = {}
    for s in SPLITS:
        for k in hives[s]:
            mapping[k] = s
    expect = win["hive_key"].astype(int).map(mapping)
    bad = int((expect != win["split"]).sum()) + int(expect.isna().sum())
    rows.append(("(b) window.split == split(hive_key)", "windows.csv",
                 "0 mismatches", str(bad), bad == 0))

    # (c) counts vs prep_stats.json
    total = len(win)
    rows.append(("(c) total windows", "windows.csv vs prep_stats.json",
                 str(stats["windows"]), str(total), total == stats["windows"]))

    per_split = win["split"].value_counts().to_dict()
    for s in SPLITS:
        exp_n = int(stats["per_split"].get(s, -1))
        got_n = int(per_split.get(s, -1))
        rows.append((f"(c) windows in {s}", "windows.csv vs prep_stats.json",
                     str(exp_n), str(got_n), exp_n == got_n))

    # every window belongs to some split (no NaN split column)
    unassigned = int(win["split"].isna().sum())
    rows.append(("(c) windows with a split assigned", "windows.csv",
                 "0 unassigned", str(unassigned), unassigned == 0))

    # hive universe + labels
    rows.append(("(c) hive universe", "windows.csv vs prep_stats.json",
                 str(len(stats["hives"])), str(len(csv_hives)),
                 sorted(csv_hives) == sorted(int(h) for h in stats["hives"])))
    lab = win["label"].value_counts().sort_index().to_dict()
    lab_ok = all(int(lab.get(int(k), 0)) == int(v)
                 for k, v in stats["label_counts"].items())
    rows.append(("(c) label counts", "windows.csv vs prep_stats.json",
                 json.dumps(stats["label_counts"]), json.dumps({str(k): int(v)
                 for k, v in sorted(lab.items())}), lab_ok))

    # (d) LOHO folds: internal disjointness + completeness
    universe = all_split_hives
    folds = splits.get("loho_folds", [])
    rows.append(("(d) one fold per hive", "splits.json",
                 str(len(universe)), str(len(folds)), len(folds) == len(universe)))
    bad_disjoint = bad_cover = 0
    fold_test = []
    for fo in folds:
        th = int(fo["test_hive"])
        tr = set(int(x) for x in fo["train_hives"])
        fold_test.append(th)
        if th in tr or (tr & {th}):
            bad_disjoint += 1
        if tr | {th} != universe or th not in universe:
            bad_cover += 1
    rows.append(("(d) fold train ∩ test = ∅ (all folds)", "splits.json",
                 "0 folds leaked", str(bad_disjoint), bad_disjoint == 0))
    rows.append(("(d) fold train ∪ {test} = all hives", "splits.json",
                 "0 incomplete folds", str(bad_cover), bad_cover == 0))
    rows.append(("(d) fold test hives cover universe exactly once", "splits.json",
                 "bijective", "ok" if sorted(fold_test) == sorted(universe) else "BAD",
                 sorted(fold_test) == sorted(universe)))

    # cross-check: test windows in CSV are exactly the windows of test hives
    te_csv = set(win.loc[win["split"] == "test", "hive_key"].astype(int))
    rows.append(("(b) test hives == splits.json test", "windows.csv vs splits.json",
                 "equal", "equal" if te_csv == hives["test"] else "DIFFER",
                 te_csv == hives["test"]))

    # ---- report ----------------------------------------------------------
    w1 = max(len(r[0]) for r in rows) + 2
    print(f"\nLEAKAGE VERIFICATION — {args.prep}")
    print(f"windows.csv: {total} windows · {len(csv_hives)} hives")
    print(f"hives per split: train {n_hives['train']} · val {n_hives['val']} · "
          f"test {n_hives['test']}")
    print(f"windows per split: train {per_split.get('train', 0)} · "
          f"val {per_split.get('val', 0)} · test {per_split.get('test', 0)}")
    print(f"LOHO folds: {len(folds)}\n")
    print(f"{'check':{w1}} {'expected':>16} {'got':>16}  result")
    print("-" * (w1 + 40))
    n_fail = 0
    for name, _src, exp, got, ok in rows:
        n_fail += (not ok)
        print(f"{name:{w1}} {exp:>16} {got:>16}  {'PASS' if ok else '*** FAIL ***'}")
    print("-" * (w1 + 40))
    verdict = "PASS — splits are BY HIVE, no row-level leakage detected" if n_fail == 0 \
        else f"FAIL — {n_fail} check(s) failed"
    print(f"OVERALL: {verdict}\n")
    sys.exit(0 if n_fail == 0 else 1)


if __name__ == "__main__":
    main()
