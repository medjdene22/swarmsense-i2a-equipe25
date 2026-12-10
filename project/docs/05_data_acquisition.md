# Data acquisition log (04_Donnees)

## Source history

| # | Route | Status | Notes |
|---|---|---|---|
| 1 | Zenodo 10407693 (original, Senger et al.) | ❌ blocked | HTTP 403 "unusual traffic" for our egress IP since 2026-12-01; retry loop + cron ran 2 days, never unblocked |
| 2 | Proxies (allorigins, codetabs, cors.lol, translate.goog, jina) | ❌ | small files only / blocked / no binary passthrough |
| 3 | **Kaggle mirror (user upload)** | ✅ in progress | `kagglehub.dataset_download("marionettist/beeobserver-bob-dataset")`, 2026-12-04 |

## Kaggle mirror — `marionettist/beeobserver-bob-dataset`

- Downloaded anonymously via `kagglehub` (no API token needed for public sets)
- `KAGGLEHUB_CACHE=/tmp/kagglehub` (local disk; raw data is re-downloadable, only
  prepared outputs are persisted in the workspace)
- Expected content (per the Zenodo record): `bob_publication_data.zip` (processed
  minute/hourly/daily + event subsets + inspections) and possibly `bob_raw_data.zip`

## What the pipeline consumes

`ia/prep_dataset.py` scans any directory of CSVs with the Senger merged schema:
`key, timestamp, t_i_1..5, t_o, h, weight_kg(+processed cols), <event>.*.dif`.
Output: `prepared/windows.csv` (60-min windows, 8 features, 4-class labels,
nuisance mask) + `splits.json` (hive-independent) + `prep_stats.json`.

Priority folders inside the archive (extract only these if space matters):

1. `events/` processed **minute** subsets (`*_m`) — swarm / non-swarm 3-month windows
2. inspection metadata: `dump_june_2023_rounded_coordinates.csv`, `all_info.csv`,
   `wideJune23.csv`
3. (optional, for future Fog feature work) hourly (`*_h`) series

## To reproduce after a fresh download

```bash
export KAGGLEHUB_CACHE=/tmp/kagglehub
python3 -c "import kagglehub; print(kagglehub.dataset_download('marionettist/beeobserver-bob-dataset'))"
# then run ia/prep_dataset.py --data <extracted root> --out 04_Donnees/prepared
```

## Status log

- 2026-12-04 02:35 — download started (kagglehub 1.0.3, anonymous OK)
- 2026-12-04 02:45 — ❌ `OSError: No space left on device`: the Kaggle "download
  all" archive is **8.99 GB** and `/tmp` is a 10 GB filesystem shared with the
  PlatformIO build cache (6.1 GB). Removed the regenerable cache copy
  (original `~/.platformio` kept) and restarted the download.
- 2026-12-04 03:1x — download killed early at 9.55 GB by my own cleanup; resumed
  the missing ~100 MB with an HTTP Range request (server: GCS, `206 Partial
  Content`). Final archive **9,651,625,392 bytes**, verified against
  `Content-Length`.
- 2026-12-04 03:2x — archive inspected: **folder-structured ZIP, 2 097 members,
  73 GB uncompressed** (no nested zips). Selective extraction only.

## Real-data schema findings (differences vs the data paper)

Inspected `events/swarming/preprocessed/swarming_m/*.csv` (57 columns):

| Aspect | Finding | Pipeline impact |
|---|---|---|
| Timestamp column | `time` (not `timestamp`) | `normalize()` renames |
| `time_dist_event` sign | **negative = before the event** (row − event) | label logic flipped vs synthetic |
| Event window length | varies: one file = 34 h before + 7 d after the swarm; others ≈ 3 months | labels derived per-row, layout-independent |
| `*.dif` columns | **not seconds** (values like 63–72 for `treatment.next.dif`) | nuisance mask now uses `*.last`/`*.next` **timestamps** instead |
| `*.last`/`*.next` | real event timestamps, sentinel `1111-..` = never | used for the ±2 h nuisance mask |
| `time_dist_event` in `events/died/` | refers to **colony death**, not swarming | `event_kind()` routes it to `dist_death_s` → collapse-risk label |

## Data layout (selected subsets)

| Subset | Files | Size |
|---|---|---|
| `events/swarming/preprocessed/swarming_m` | 16 | 514 MB |
| `events/not_swarming/preprocessed/not_swarming_m` | 42 | 1.2 GB |
| `events/died/preprocessed/died_m` | 7 | 338 MB |
| `events/not_died/preprocessed/not_died_m` | 126 | 4.5 GB |
| `events/*/{preprocessed}/*_h` (hourly, fog model later) | 198 | 114 MB |
| `inspections/` (metadata) | 6 | 4.4 MB → extracted to `04_Donnees/real/` |
| `years/*` (full series) | — | 18 GB, not needed for window models |
| `bob_raw_data/` (5–10 s raw) | — | 33 GB, out of scope |

## Storage plan

Archive stays on `/tmp` (local disk). `prep_dataset.py --zip` streams members
file-by-file (peak RAM ≈ one file) and writes only the compact window table
(~100 MB) into the workspace. The archive is re-downloadable from Kaggle.
