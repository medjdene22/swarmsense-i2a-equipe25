# Milestone 3 progress — AI pipeline & operational MQTT chain

**Status:** 2026-12-02 · core chain working end-to-end in simulation · real
Senger replay pending (Zenodo download loop running)

## 1. What was built since Milestone 2

| Component | File | Status |
|---|---|---|
| Fog model (HistGradientBoosting, edge + peer-relative features) | `ia/train_fog_model.py`, `fog/fog/model_fog.joblib` | ✅ trained |
| Fog service: feature derivation, **live peer-relative scoring**, SQLite spool, REST forward, verdict publish | `fog/fog/service.py` | ✅ verified live |
| Apiary emulator (option E): N hives over MQTT, outage mode | `ia/emu_apiary.py` | ✅ verified live |
| S1/S2/S3(+cascade) benchmark harness | `ia/benchmark_scenarios.py` | ✅ ran |
| Cloud ingest verified | `cloud/app.py` | ✅ verified live |

## 2. Live chain test (2026-12-02) — [M]

Setup: fog service → `broker.emqx.io`, cloud FastAPI on localhost, 8 emulated
hives @1 msg/s for 20 s.

| Result | Value |
|---|---|
| messages sent by emulator | 160 (0 errors) |
| fog verdicts published (`…/fog/verdict`) | 113 received by monitor |
| measurements forwarded to Cloud (REST) | 303 total, 10 hives |
| handler errors after fix | 0 |

Chain: **emulated hive → MQTT → fog (peer-relative scoring) → REST → cloud DB**.

## 3. Quantified scenario comparison (first numbers)

| Metric | S1 all-Cloud | S2 Fog | S3 Edge | S4 cascade | Label |
|---|---|---|---|---|---|
| Accuracy (test hives) | 0.921 | 0.921 | 0.922 | — | [M] |
| Macro-F1 (test hives) | 0.504 | 0.504 | 0.490 | — | [M] |
| Uplink bytes/min/hive | 138 | 138 | 0 | 9 | [M] |
| Edge inference time | — | — | ~538 µs PC → ~4.3 ms ESP32 est. | same as S3 | [I] |
| Model Flash (exported) | — | 925 KB joblib | 42 KB `model.h` | 42 KB | [M] |
| Energy node/day | 1211 mAh | 1211 mAh | 85 mAh (adaptive) | 85–1211 mAh | [E] |
| Node cost | 7 600 DA | 7 600 DA + 25 000 DA gw | 7 600 DA | 7 600 + gw | [E] |

Network latencies (live, ≥100 repetitions):

| Path | Mean | Std | n | Label |
|---|---|---|---|---|
| MQTT round trip via `broker.emqx.io` (edge→fog path) | 172.8 ms | 1.6 ms | 100/100 | [M] |
| REST POST to local FastAPI (fog→cloud path) | 69.2 ms | 13.5 ms | 100/100 | [M] |

> S1 vs S2 quality differs in the final study: the Cloud model trains on *all*
> hives (incl. validation), the Fog model on its apiary — re-run
> `benchmark_scenarios.py` after the real-data training to fill the final table.

## 4. Peer-relative anomaly detection (innovation #2)

`fog/fog/service.py` keeps a rolling window per hive and scores each hive
against the **apiary medians** of the same moments (weight step, brood-nest
gradient). Weather confounds cancel across neighbours. On the synthetic set,
adding the 3 peer features to the Fog model lifted macro-F1 from 0.490 (edge
tree) to 0.504 with the same accuracy.

## 5. Fixes & lessons today

- paho network thread dies if `on_message` raises → wrap handlers in
  try/except (fixed in `service.py`).
- Feature contract must be shared between trainer and serving code: the fog
  model expects 11 features (8 edge + 3 peer) — service now derives them and
  computes peer deviations live.
- PlatformIO: interrupted downloads corrupt package manifests; move the whole
  broken package *out* of `~/.platformio` before re-running (renaming in place
  still confuses the scanner). Sources must live in `src/`.

## 6. Compression study (spec §4.3) — 2026-12-02

| model | acc | F1_macro | model.h | ESP32 est. [I] |
|---|---|---|---|---|
| DT depth4 | 0.922 | 0.487 | **2 660 B** | ~1 µs |
| DT depth6 (baseline) | 0.922 | **0.507** | **6 539 B** | ~1 µs |
| RF 4×depth4 | 0.922 | 0.487 | 9 206 B | ~2 µs |
| RF 8×depth6 (current edge) | 0.922 | 0.490 | 42 124 B | ~2 µs |
| RF 16×depth8 | 0.922 | 0.487 | 186 785 B | ~5 µs |
| RF 8×depth6, int8 thresholds | 0.922 | 0.490 | 40 818 B | ~2 µs |

Findings: **pruning is the real lever** — a single depth-6 tree matches the
8-tree forest's quality at 6.5× smaller Flash; int8 threshold rounding only
shaves 3 % of the C array on trees (it matters for neural nets). Recommendation:
ship `DT depth6` on the Edge, keep the RF as the cascade's ambiguity detector.
To be re-run on Senger data (real numbers for the report table).

## 7. Hive-independent validation (research contribution) — 2026-12-02

`ia/loho_eval.py` compares three validation protocols (RF 8×depth6):

| protocol | acc mean ± std | F1_macro mean ± std | folds |
|---|---|---|---|
| random row split (leaky baseline) | 0.935 ± 0 | 0.488 ± 0 | 1 |
| leave-one-hive-out | 0.933 ± 0.105 | 0.847 ± 0.241 | 14 |
| leave-one-apiary-out | 0.938 ± 0.031 | 0.596 ± 0.202 | 5 |

On the synthetic set the gap is ~0 — expected: synthetic signatures are
hive-independent by construction. The harness is the deliverable; the
leakage gap number must come from Senger (blocked on download).

## 8. Robustness tests [M] — 2026-12-02 (`03_Simulation/robustness_test.sh`)

| Test | Result |
|---|---|
| Cloud API killed mid-run | 75 rows buffered in fog SQLite spool |
| Cloud restarted (30 s flush cycle) | 75/75 flushed, **0 lost**, spool empty |
| 10 s broker outage, 5 emulated hives | **5/5 reconnected**, 149 sent, 0 errors |

First run of Part A had a flawed PID capture (uvicorn never died) — fixed with
`exec` inside the subshell; the numbers above are from the corrected run.

## 9. Next steps

1. **Real Senger data** through `prep_dataset.py` + retrain edge/fog models
   (blocked on Zenodo; retry loop + cron check active).
2. ~~Compression study~~ ✅ done (§6).
3. ~~Broker-failure robustness run~~ ✅ done (§8); the `docker stop mosquitto`
   variant still runs on the team PC with the own-broker setup.
4. Grafana/Node-RED dashboard wiring.
5. Full report §6 with repetitions, LOHO validation on real data, "Limits of
   the simulation" box.

## 10. REAL DATA — Kaggle mirror acquired (2026-12-04)

Source: `kagglehub.dataset_download("marionettist/beeobserver-bob-dataset")`
(9.65 GB folder-structured ZIP, 73 GB uncompressed, 2 097 files). Acquisition
log + schema findings: `docs/05_data_acquisition.md`.

`ia/prep_dataset.py` refactored to stream file-by-file straight from the ZIP
(`--zip`; peak RAM = one file) and to handle the real schema:
`time` timestamp column, `time_dist_event` sign (**negative = before event**),
timestamp-based nuisance mask from `*.last/*.next` (the `*.dif` columns are NOT
seconds in the real export), and `event_kind()` routing (died-files' distance
refers to death → separate collapse-risk label `label_colony`).

### Preparation (events subsets, 191 files ≈ 6.5 GB streamed)

| Stat | Value |
|---|---|
| windows (60 min, hop 30) | **505 396** |
| labels (normal/pre/imminent/post) | 501 621 / 2 769 / 649 / 657 |
| nuisance-masked | 855 |
| splits (by hive key) | train 315 307 / val 70 112 / test 120 277 |

### Edge model (real data, class-weighted, NaN→0 policy matching firmware)

| model | acc | F1_macro | model.h |
|---|---|---|---|
| DT depth6 baseline | 0.903 | 0.245 | 12.7 KB |
| RF 8×depth6 (balanced) | **0.910** | **0.264** | 72.8 KB |

Notes: NaN features are zeroed before training to match the firmware's
imputation (the exported C tree cannot replicate sklearn's learned NaN routing).
Macro-F1 ≈ 0.26 with 0.8 % rare-class windows is the honest real-data baseline;
improving it (resampling, feature redesign, cascade thresholding) is the tuning
track. The balanced 300-window `test_data.h` keeps the on-device demo meaningful.
