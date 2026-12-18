#!/usr/bin/env python3
"""
Export a small "demo apiary" for the Python emulator (Annex F.4 option E).

The emulator replays REAL Senger windows in lockstep: at each step every
emulated hive publishes the window it had at the same wall-clock hour, so the
Fog's peer-relative features see a real cohort under the same weather, as in
training.

Selection
  * anchor : a TEST hive (a colony the models never saw in training) around a
             swarm event. Default: the one with the most swarm windows. Pass
             --anchor and --event to choose an event the models flag early
             (see per_event in 04_Donnees/ia/metrics_fog.json).
  * peers  : the hives that share the most hours with the anchor in
             [event - days-before, event + days-after]
Only the 8 features and the label are exported: no personal data.

Usage: python3 export_demo_windows.py --prep ../04_Donnees/prepared_real           [--anchor 128 --event "2020-05-15 06:00"] [--days-before 9 --days-after 1]
Output: 04_Donnees/ia/demo_apiary.json
"""
import argparse
import json
import math
import os

import numpy as np
import pandas as pd

from prep_dataset import FEATURES


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prep", default=os.path.join("..", "04_Donnees", "prepared_real"))
    ap.add_argument("--out", default=None)
    ap.add_argument("--hives", type=int, default=6)
    ap.add_argument("--days-before", type=int, default=3)
    ap.add_argument("--days-after", type=int, default=1)
    ap.add_argument("--anchor", type=int, default=None, help="test hive to replay (default: most swarm windows)")
    ap.add_argument("--event", default=None, help='swarm event, e.g. "2020-05-15 06:00" (default: the anchor\'s event)')
    args = ap.parse_args()

    cols = ["hive_key", "t_center", "label", "dist_swarm_s", *FEATURES]
    win = pd.read_csv(os.path.join(args.prep, "windows.csv"), usecols=cols)
    with open(os.path.join(args.prep, "splits.json")) as f:
        test = set(json.load(f)["test"])
    win["hour"] = pd.to_datetime(win["t_center"]).dt.floor("h")

    swarm = win[(win["label"] != 0) & win["hive_key"].isin(test)]
    if swarm.empty:
        raise SystemExit("no test hive carries swarm windows")
    anchor = args.anchor or int(swarm.groupby("hive_key").size().idxmax())
    if anchor not in test:
        raise SystemExit(f"hive {anchor} is not a test hive; choose one of {sorted(test)}")
    a = win[(win["hive_key"] == anchor) & np.isfinite(win["dist_swarm_s"])]
    if args.event:
        event = pd.Timestamp(args.event).floor("h")
    else:
        event = (pd.to_datetime(a["t_center"]) - pd.to_timedelta(a["dist_swarm_s"], unit="s")).median().floor("h")
    lo, hi = event - pd.Timedelta(days=args.days_before), event + pd.Timedelta(days=args.days_after)

    anchor_rows = win[(win["hive_key"] == anchor) & (win["hour"] >= lo) & (win["hour"] <= hi)]
    hours = sorted(anchor_rows["hour"].unique())
    in_range = win[(win["hour"] >= lo) & (win["hour"] <= hi)]
    overlap = in_range.groupby("hive_key")["hour"].apply(lambda s: len(set(s) & set(hours)))
    peers = [int(h) for h in overlap.drop(anchor).sort_values(ascending=False).index[:args.hives - 1]]
    chosen = [anchor, *peers]
    print(f"anchor hive {anchor}, swarm event {event}, {len(hours)} hours")
    print(f"peers sharing the most hours: {peers}")

    first = in_range.drop_duplicates(["hive_key", "hour"]).set_index(["hive_key", "hour"])
    slots, labels = [], []
    for h in hours:
        f_row, y_row = [], []
        for hive in chosen:
            if (hive, h) in first.index:
                row = first.loc[(hive, h)]
                f_row.append([None if (v is None or not math.isfinite(v)) else round(float(v), 5)
                              for v in row[FEATURES].tolist()])
                y_row.append(int(row["label"]))
            else:
                f_row.append(None)           # no window for this hive at this hour
                y_row.append(None)
        slots.append(f_row)
        labels.append(y_row)

    out = args.out or os.path.join(os.path.dirname(os.path.abspath(args.prep)), "ia", "demo_apiary.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    demo = {
        "source": "Senger et al. (Zenodo 10407693) bee-observer dataset, windows of prepared_real",
        "anchor_hive": anchor, "anchor_is_test_hive": anchor in test,
        "swarm_event": str(event), "start": str(hours[0]), "end": str(hours[-1]),
        "features": FEATURES,
        "hives": [{"key": f"hive-{i + 1:03d}", "source_hive": hive} for i, hive in enumerate(chosen)],
        "slot_hours": 1,
        "windows": slots,      # [slot][hive] -> 8 features or null
        "labels": labels,      # [slot][hive] -> 0 normal, 1 pre-swarm, 2 imminent, 3 post-swarm, null
    }
    with open(out, "w") as f:
        json.dump(demo, f, separators=(",", ":"))
    n_swarm = sum(1 for row in labels for y in row if y)
    print(f"wrote {out}: {len(chosen)} hives x {len(hours)} hours, {n_swarm} swarm windows "
          f"({os.path.getsize(out)} bytes)")


if __name__ == "__main__":
    main()
