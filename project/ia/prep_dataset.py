#!/usr/bin/env python3
"""
SwarmSense – dataset preparation (real Senger data AND synthetic).

Streams hive CSVs FILE BY FILE (6 GB+ datasets without loading them into RAM),
either from a directory tree or directly from a ZIP archive.

Real Senger schema (Data in Brief 52:110015) notes:
  * timestamp column is called `time` (synthetic variant: `timestamp`)
  * `time_dist_event` = row_time - event_time  (NEGATIVE = before the event)
  * merged nuisance columns: feeding/honey/treatment .last/.next/*.dif (seconds)

Labels (project design):
  0 normal      – no swarm event within 7 days
  1 pre-swarm   – window centre 24 h .. 7 d before a swarm
  2 imminent    – window centre within 24 h before a swarm
  3 post-swarm  – window centre within 24 h after a swarm
Nuisance mask: windows within +-2 h of feeding / honey / treatment events are
flagged and excluded from training but kept for evaluation (false alarms).

Splits (no leakage, spec 4.3): BY HIVE KEY, never by row. Held-out whole hives
for the final test + leave-one-hive-out folds.

Usage:
  python3 prep_dataset.py --data <dir> --out <prepared dir>
  python3 prep_dataset.py --zip /path/1.archive \
      --include "events/swarming/preprocessed/swarming_m/" \
                "events/not_swarming/preprocessed/not_swarming_m/" \
      --out ../04_Donnees/prepared
"""
import argparse
import glob
import json
import os
import zipfile

import numpy as np
import pandas as pd

FEATURES = ["w_step_kg", "w_slope_kgh", "grad_cm_mean", "grad_cm_var",
            "t_center_mean", "t_out_mean", "h_mean", "hour_frac"]
WINDOW_MIN = 60
HOP_MIN = 30
IMMINENT_H = 24
PRE_H = 24 * 7
POST_H = 24
NUISANCE_H = 2

SENSOR_COLS = ["t_i_1", "t_i_2", "t_i_3", "t_i_4", "t_i_5", "t_o", "h", "weight_kg"]
NUISANCE_TS_COLS = [f"{e}.{w}" for e in ("feeding", "honey", "treatment")
                    for w in ("last", "next")]


def discover(data_dir=None, zip_path=None, include=None):
    """Yield (name, open_fn) for each CSV source."""
    if zip_path:
        zf = zipfile.ZipFile(zip_path)
        for n in sorted(zf.namelist()):
            if not n.lower().endswith(".csv") or n.endswith("/"):
                continue
            if include and not any(pat in n for pat in include):
                continue
            if "/raw/" in n or "._" in os.path.basename(n):
                continue
            yield n, (lambda name=n: zf.open(name))
    else:
        for f in sorted(glob.glob(os.path.join(data_dir, "**", "*.csv"),
                                  recursive=True)):
            yield f, (lambda path=f: open(path, "r", encoding="utf-8",
                                          errors="replace"))


def window_features(g: pd.DataFrame) -> pd.DataFrame:
    """Slide WINDOW_MIN windows with HOP_MIN hop over one hive series."""
    rows = []
    vals = g[SENSOR_COLS].to_numpy(float)
    ts = g["timestamp"].to_numpy()
    dist = (g["dist_swarm_s"].to_numpy(float)
            if "dist_swarm_s" in g.columns else np.full(len(g), np.nan))
    dist_d = (g["dist_death_s"].to_numpy(float)
              if "dist_death_s" in g.columns else np.full(len(g), np.nan))
    # nuisance proximity: seconds to the nearest feeding/honey/treatment event.
    # The real dataset stores event TIMESTAMPS in *.last/*.next (sentinel
    # "1111-.." = never) and unit-ambiguous *.dif columns, so distances are
    # computed from the timestamps directly (unit-free).
    nuisance = np.full(len(g), np.inf)
    if all(c in g.columns for c in NUISANCE_TS_COLS):
        ts_row = pd.to_datetime(g["timestamp"]).to_numpy("datetime64[s]").astype(float)
        for c in NUISANCE_TS_COLS:
            ev = pd.to_datetime(g[c], errors="coerce").to_numpy("datetime64[s]").astype(float)
            gap = np.abs(ts_row - ev)
            nuisance = np.fmin(nuisance, gap)
    nuisance = np.where(np.isnan(nuisance), np.inf, nuisance)
    n = len(g)
    for start in range(0, n - WINDOW_MIN + 1, HOP_MIN):
        mid = start + WINDOW_MIN // 2
        w = vals[start:start + WINDOW_MIN]
        w_raw = w[:, 7]
        t1, t3, t5 = w[:, 0], w[:, 2], w[:, 4]
        grad = t3 - 0.5 * (t1 + t5)
        x = np.arange(WINDOW_MIN) / 60.0
        with np.errstate(invalid="ignore"):
            slope = np.polyfit(x, w_raw, 1)[0] if np.isfinite(w_raw).all() else 0.0
        d_win = dist[mid]                       # seconds, + = after the event
        rows.append({
            "hive_key": int(g["key"].iloc[0]),
            "t_start": ts[start],
            "t_center": ts[mid],
            "w_step_kg": float(np.nanmax(w_raw) - np.nanmin(w_raw)),
            "w_slope_kgh": float(slope),
            "grad_cm_mean": float(np.nanmean(grad)),
            "grad_cm_var": float(np.nanvar(grad)),
            "t_center_mean": float(np.nanmean(t3)),
            "t_out_mean": float(np.nanmean(w[:, 5])),
            "h_mean": float(np.nanmean(w[:, 6])),
            "hour_frac": float(pd.Timestamp(ts[mid]).hour / 24.0),
            "nuisance": bool(nuisance[start:start + WINDOW_MIN].min()
                             < NUISANCE_H * 3600),
            "dist_swarm_s": float(d_win) if np.isfinite(d_win) else np.nan,
            "dist_death_s": (float(dist_d[mid]) if np.isfinite(dist_d[mid]) else np.nan),
        })
    return pd.DataFrame(rows)


def label_windows(df: pd.DataFrame) -> pd.DataFrame:
    """time_dist_event convention: negative = BEFORE the swarm."""
    d = df["dist_swarm_s"]
    lab = np.zeros(len(df), dtype=int)                      # 0 = normal
    lab[(d < 0) & (d >= -PRE_H * 3600)] = 1                 # pre-swarm
    lab[(d < 0) & (d >= -IMMINENT_H * 3600)] = 2            # imminent
    lab[(d >= 0) & (d <= POST_H * 3600)] = 3                # post-swarm
    dd = df["dist_death_s"] if "dist_death_s" in df.columns else pd.Series(np.nan, index=df.index)
    colony = np.zeros(len(df), dtype=int)                    # 0 = normal
    colony[(dd < 0) & (dd >= -PRE_H * 3600)] = 1             # collapse risk
    df = df.copy()
    df["label"] = lab
    df["label_colony"] = colony
    return df


def event_kind(name: str) -> str:
    """Which event `time_dist_event` refers to in this file."""
    if "/events/swarming/" in name:
        return "swarm"
    if "/events/died/" in name:
        return "death"
    return "none"


def normalize(df: pd.DataFrame, kind: str = "swarm") -> pd.DataFrame:
    """Accept real (`time`) and synthetic (`timestamp`) schemas."""
    if "timestamp" not in df.columns:
        df = df.rename(columns={"time": "timestamp"})
    df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")
    if "key" not in df.columns:
        raise ValueError("missing key column")
    dist = (pd.to_numeric(df["time_dist_event"], errors="coerce")
            if "time_dist_event" in df.columns else np.nan)
    # the distance column refers to the file's own event type!
    df["dist_swarm_s"] = dist if kind == "swarm" else np.nan
    df["dist_death_s"] = dist if kind == "death" else np.nan
    need = {"key", "timestamp", *SENSOR_COLS}
    missing = need - set(df.columns)
    if missing:
        raise ValueError(f"missing columns: {missing}")
    return df


def make_splits(hive_keys, seed=7):
    """Hive-independent splits: 60% train, 20% val, 20% final test hives."""
    rng = np.random.default_rng(seed)
    keys = sorted(set(int(k) for k in hive_keys))
    rng.shuffle(keys)
    n = len(keys)
    n_test = max(1, round(0.2 * n))
    n_val = max(1, round(0.2 * n))
    return {
        "test": keys[:n_test],
        "val": keys[n_test:n_test + n_val],
        "train": keys[n_test + n_val:],
        "loho_folds": [{"test_hive": k, "train_hives": [x for x in keys if x != k]}
                       for k in keys],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", help="directory of minute CSVs")
    ap.add_argument("--zip", dest="zip_path", help="read CSVs from a ZIP archive")
    ap.add_argument("--include", nargs="*", default=None,
                    help="only members containing these substrings (with --zip)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()
    if not (args.data or args.zip_path):
        raise SystemExit("need --data or --zip")

    os.makedirs(args.out, exist_ok=True)
    parts = []
    n_files = 0
    for name, open_fn in discover(args.data, args.zip_path, args.include):
        try:
            with open_fn() as fh:
                df = normalize(pd.read_csv(fh), event_kind(name))
        except Exception as e:                       # noqa: BLE001
            print(f"skip {name}: {e}")
            continue
        if len(df) < WINDOW_MIN:
            print(f"skip {name}: only {len(df)} rows")
            continue
        df = df.sort_values("timestamp").reset_index(drop=True)
        w = window_features(df)
        parts.append(w)
        n_files += 1
        print(f"[{n_files}] {name.split('/')[-1]}: {len(df)} rows -> {len(w)} windows",
              flush=True)
        if n_files % 20 == 0:                        # keep a partial result
            pd.concat(parts, ignore_index=True).to_csv(
                os.path.join(args.out, "windows_partial.csv"), index=False)

    win = label_windows(pd.concat(parts, ignore_index=True))
    splits = make_splits(win["hive_key"].unique(), seed=args.seed)
    split_of = {}
    for name in ("train", "val", "test"):
        for k in splits[name]:
            split_of[k] = name
    win["split"] = win["hive_key"].map(split_of)
    win["usable"] = ~win["nuisance"]

    out_csv = os.path.join(args.out, "windows.csv")
    win.to_csv(out_csv, index=False)
    with open(os.path.join(args.out, "splits.json"), "w") as f:
        json.dump(splits, f, indent=2)
    stats = {
        "windows": len(win),
        "files_processed": n_files,
        "hives": sorted(set(win["hive_key"].astype(int))),
        "label_counts": win["label"].value_counts().sort_index().to_dict(),
        "masked_windows": int(win["nuisance"].sum()),
        "per_split": win["split"].value_counts().to_dict(),
    }
    with open(os.path.join(args.out, "prep_stats.json"), "w") as f:
        json.dump(stats, f, indent=2, default=int)
    print(json.dumps(stats, indent=2, default=int))
    print(f"wrote {out_csv}")


if __name__ == "__main__":
    main()
