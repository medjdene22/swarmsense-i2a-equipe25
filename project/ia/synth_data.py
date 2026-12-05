#!/usr/bin/env python3
"""
Synthetic BeeObserver-style data generator (SwarmSense).

Why: while the real Senger et al. dataset (Zenodo 10407693) is downloading /
for smoke-testing the whole pipeline end-to-end, we generate minute-resolution
hive series that carry the *same schema* as the merged processed Senger files
(see data paper, Data in Brief 52:110015, Tables 1-3):

  key, timestamp, t_i_1..t_i_5, t_o, h, t, p,
  weight_kg, weight_kg_noOutlier, weight_delta, weight_delta_noOutlier,
  no_jump, outlier_lim, with_0,
  queencell/feeding/honey/treatment/died/swarming .last .next .last.dif .next.dif,
  lon, lat

The generator injects the phenomena we want the models to detect:
  * swarm departure          : mid-day step drop of 1-2 kg + forager flux collapse
  * pre-swarm build-up       : brood-nest gradient variance up, weight plateau
  * nuisance (beekeeper)     : feeding +0.5 kg jump, harvest -2 kg jump,
                               treatment dip in inner temperatures
  * daily forager flux       : up-weight by day, down-weight by night
  * slow trend               : honey gain in the flow period

Usage:  python3 synth_data.py --out ../04_Donnees/synthetic --hives 14 --days 30
"""
import argparse
import json
import os

import numpy as np
import pandas as pd

RNG = np.random.default_rng(42)


def synth_hive(key: int, days: int, events: dict) -> pd.DataFrame:
    n = days * 1440
    # all hives share the same calendar: peer-relative comparison across
    # apiary neighbours needs simultaneous measurements
    ts0 = pd.Timestamp("2021-04-01")
    t = pd.date_range(ts0, periods=n, freq="min")
    hour = np.asarray(t.hour + t.minute / 60.0, dtype=float)
    doy = np.arange(n) / 1440.0

    # --- outside climate -----------------------------------------------------
    t_out = 12 + 9 * np.sin(2 * np.pi * (hour - 9) / 24) + 0.15 * doy \
        + RNG.normal(0, 0.4, n)

    # --- colony temperatures (brood nest) ----------------------------------
    t_center = 35.0 + 0.25 * np.sin(2 * np.pi * (hour - 14) / 24) \
        + RNG.normal(0, 0.12, n)
    grad = 1.2 + 0.4 * np.sin(2 * np.pi * (hour - 16) / 24) + RNG.normal(0, 0.15, n)
    t_i = np.stack([
        t_center - grad - 0.4 + RNG.normal(0, 0.1, n),
        t_center - grad / 2 + RNG.normal(0, 0.1, n),
        t_center,
        t_center - grad / 2 + RNG.normal(0, 0.1, n),
        t_center - grad - 0.4 + RNG.normal(0, 0.1, n),
    ], axis=1)

    # --- weight ---------------------------------------------------------------
    base = 38 + 0.08 * doy                                   # slow honey trend
    forager = 0.9 * np.sin(2 * np.pi * (hour - 13) / 24) \
        * (hour > 6) * (hour < 21)                            # daily flux
    w = base + forager + RNG.normal(0, 0.05, n)

    # --- events ---------------------------------------------------------------
    event_cols = {c: np.full(n, np.nan) for c in
                  ["queencell", "feeding", "honey", "treatment", "died", "swarming"]}
    event_ts = {}

    for name, at_min in events.get("nuisance", {}).items():
        kind = {"feeding": "feeding", "harvest": "honey", "treatment": "treatment"}[name]
        event_ts.setdefault(kind, []).append(t[at_min])
        if name == "feeding":
            w[at_min:] += 0.5
        elif name == "harvest":
            w[at_min:] -= 2.0
        else:  # treatment: temperature dip for ~2 h
            t_i[at_min:at_min + 120] -= 1.5

    if "swarm" in events:
        s = events["swarm"]
        event_ts.setdefault("swarming", []).append(t[s])
        if "queen_cell" in events:
            event_ts.setdefault("queencell", []).append(t[events["queen_cell"]])
        # pre-swarm (24 h before): gradient variance up, weight plateau
        pre = slice(max(0, s - 1440), s)
        t_i[pre] += RNG.normal(0, 0.35, t_i[pre].shape)
        w[pre] -= 0.10 * np.linspace(0, 1, s - max(0, s - 1440))
        # swarm departure: mid-day step drop + collapsed forager flux
        w[s:] -= events.get("drop", 1.5)
        forager_after = 0.35 * np.sin(2 * np.pi * (hour[s:] - 13) / 24) \
            * (hour[s:] > 6) * (hour[s:] < 21)
        w[s:] += forager_after - forager[s:]
        t_i[s:] -= 0.6

    # --- assemble -------------------------------------------------------------
    df = pd.DataFrame({
        "key": key, "timestamp": t,
        "t_i_1": t_i[:, 0], "t_i_2": t_i[:, 1], "t_i_3": t_i[:, 2],
        "t_i_4": t_i[:, 3], "t_i_5": t_i[:, 4],
        "t_o": t_out, "h": 62 + 12 * np.sin(2 * np.pi * (hour - 17) / 24)
        + RNG.normal(0, 1.5, n), "t": t_center - grad / 2, "p": 1013 + RNG.normal(0, 2, n),
        "weight_kg": w,
    })

    # weight-processing columns as in the data paper (Table 3)
    dw = df["weight_kg"].diff()
    df["weight_delta"] = dw
    df["no_jump"] = dw.notna()
    df["outlier_lim"] = dw.abs() > 0.3
    dno = dw.where(~df["outlier_lim"], 0.0)
    df["weight_delta_noOutlier"] = dno
    df["weight_kg_noOutlier"] = dno.fillna(0).cumsum()
    df["with_0"] = dno.fillna(0.0)

    # event distance columns (.last/.next + .dif in seconds)
    for kind in event_cols:
        stamps = sorted(event_ts.get(kind, []))
        if not stamps:
            df[f"{kind}.last"] = pd.NaT
            df[f"{kind}.next"] = pd.NaT
        else:
            s_arr = pd.DatetimeIndex(stamps)
            ev = pd.DataFrame({"timestamp": s_arr, "ev": s_arr})
            df[f"{kind}.last"] = pd.merge_asof(
                df[["timestamp"]], ev, on="timestamp", direction="backward")["ev"].values
            df[f"{kind}.next"] = pd.merge_asof(
                df[["timestamp"]], ev, on="timestamp", direction="forward")["ev"].values
        df[f"{kind}.last.dif"] = (df["timestamp"] - df[f"{kind}.last"]).dt.total_seconds()
        df[f"{kind}.next.dif"] = (df[f"{kind}.next"] - df["timestamp"]).dt.total_seconds()

    if "swarm" in events:
        sw = t[events["swarm"]]
        df["event"] = sw
        df["time_dist_event"] = (sw - df["timestamp"]).dt.total_seconds()

    df["lon"], df["lat"] = 7.0, 50.9
    return df


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="../04_Donnees/synthetic")
    ap.add_argument("--hives", type=int, default=14)
    ap.add_argument("--days", type=int, default=30)
    args = ap.parse_args()

    os.makedirs(args.out, exist_ok=True)
    manifest = []
    for key in range(1, args.hives + 1):
        events = {}
        if key % 3 == 0:                       # every 3rd hive swarms
            s = int(RNG.integers(args.days * 1440 * 0.55, args.days * 1440 * 0.9))
            events["swarm"] = s
            events["queen_cell"] = s - 2880    # queen cell seen 2 days before
            events["drop"] = float(RNG.uniform(1.0, 2.0))
        if key % 2 == 0:
            events["nuisance"] = {
                "feeding": int(RNG.integers(1000, args.days * 1440 - 1000)),
                "harvest": int(RNG.integers(20000, args.days * 1440 - 1000)),
            }
        df = synth_hive(key, args.days, events)
        path = os.path.join(args.out, f"hive_{key:03d}_minute.csv")
        df.to_csv(path, index=False)
        manifest.append({"key": key, "rows": len(df), "events": {k: str(v) for k, v in events.items()}})
        print(f"wrote {path}  rows={len(df)}  swarm={events.get('swarm', '-')}")

    with open(os.path.join(args.out, "manifest.json"), "w") as f:
        json.dump(manifest, f, indent=2)


if __name__ == "__main__":
    main()
