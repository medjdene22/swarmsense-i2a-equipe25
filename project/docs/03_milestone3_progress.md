# Milestone 3 progress — AI pipeline & operational MQTT chain

**Status:** 2026-12-05 · real Senger data prepared + benchmarked end-to-end ·
split leakage verified BY HIVE (PASS) · S1/S2/S3(+cascade) re-run on real data
**Updated:** 2026-12-10 — full code review pass: firmware cascade fixed, Fog/Cloud
bugs fixed, artifacts regenerated with pinned toolchain, E2E suite 16/16 PASS
(see §12). Numbers in §3/§10 below are the regenerated ones.

## 1. What was built since Milestone 2

| Component | File | Status |
|---|---|---|
| Fog model (HistGradientBoosting, edge + peer-relative features) | `ia/train_fog_model.py`, `fog/fog/model_fog.joblib` | ✅ trained |
| Fog service: feature derivation, **live peer-relative scoring**, SQLite spool, REST forward, verdict publish | `fog/fog/service.py` | ✅ verified live |
| Apiary emulator (option E): N hives over MQTT, outage mode | `ia/emu_apiary.py` | ✅ verified live |
| S1/S2/S3(+cascade) benchmark harness | `ia/benchmark_scenarios.py` | ✅ ran (real data, 2026-12-05) |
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

## 3. Quantified scenario comparison — REAL DATA (2026-12-05) [M]

`ia/benchmark_scenarios.py --prep 04_Donnees/prepared_real --edge edge/wokwi
--skip-network` → `04_Donnees/ia/metrics_scenarios.json` (the previously
measured network/energy/cost sections were merged, not clobbered).
Quality = accuracy / macro-F1 on the **11 held-out TEST HIVES**
(5, 36, 49, 57, 66, 70, 78, 86, 107, 108, 128 → 120 277 windows, hive-split,
verified leakage-free in §3a). Model per placement:
S1 = HistGB trained on **all 44 non-test hives** (384 668 windows),
S2 = fog HistGB on the 33 train hives, S3 = edge RF 8×depth6,
S4 = cascade (edge decides if `cls==0` or tree-vote confidence ≥ 0.8, else Fog).

| Metric | S1 all-Cloud | S2 Fog | S3 Edge | S4 cascade | Label |
|---|---|---|---|---|---|
| Accuracy (test hives) | 0.965 | 0.971 | 0.910 | 0.969 | [M] |
| Macro-F1 (test hives) | 0.271 | 0.268 | 0.264 | 0.268 | [M] |
| Windows decided on the node | 0 % | 0 % | 100 % | 92.4 % (7.6 % escalated) | [M] |
| Uplink bytes/min/hive | 138 | 138 | 0 | 9 | [M] |
| Edge inference time | — | — | 1.4 ms PC → ~11 ms ESP32 est.; 63.7 µs on device | same as S3 | [I] |
| Model Flash (exported) | — | 1 336 KB joblib | 72.9 KB `model.h` | 72.9 KB | [M] |
| Energy node/day | 1211 mAh | 1211 mAh | 85 mAh (adaptive) | 85–1211 mAh | [E] |
| Node cost | 7 600 DA | 7 600 DA + 25 000 DA gw | 7 600 DA | 7 600 + gw | [E] |

*(Regenerated 2026-12-10, pinned sklearn 1.10. The 2026-12-05 run read S2
0.966/0.274 and S4 0.966/0.275 — same method, version noise.)*

**Which placement wins:** on quality the four placements are **statistically
tied** (macro-F1 0.264–0.271) — the Cloud's extra data (44 vs 33 hives) buys
nothing measurable, so placement is decided by latency/energy/bandwidth.
**S4 (cascade)** is the recommended deployment: Fog-level quality (0.969/0.268)
while deciding 92.4 % of windows on the ESP32 and pushing only 9 B/min/hive
uplink (15× less than S1/S2). S1's only real advantage stays the full-dataset
retraining loop (drift detector, model registry), not inference.

Aggregation-rule caveat (Annex F.6): `model.h` exports the forest as a **hard
majority vote** of the 8 trees while sklearn `.predict()` averages leaf
probabilities. Re-running S3/S4 with the export rule (`quality_export_rule` in
the JSON) gives S3 0.883/0.254 and **S4 0.974/0.271** — the cascade matches or
beats every single placement under the rule the firmware actually runs. PC and C models agree
**100 % on the same inputs** (`ia/check_f6_consistency.py` → PASS, §11).

Network latencies (live, ≥100 repetitions, carried over — data-independent):

| Path | Mean | Std | n | Label |
|---|---|---|---|---|
| MQTT round trip via `broker.emqx.io` (edge→fog path) | 172.8 ms | 1.6 ms | 100/100 | [M] |
| MQTT round trip, TLS to private EMQX broker | 169.1 ms | 0.8 ms | 100/100 | [M] |
| REST POST to local FastAPI (fog→cloud path) | 69.2 ms | 13.5 ms | 100/100 | [M] |

### 3a. Split-leakage verification — **PASS** (2026-12-05) [M]

Requirement: spec §4.3 "splits BY HIVE, never by row". New harness
`ia/verify_splits.py --prep 04_Donnees/prepared_real` checks the *actual*
prepared data against `splits.json` + `prep_stats.json` — **19/19 checks
PASS** (exit 0), no fix to `prep_dataset.py` was needed:

| Check | Expected | Got | Result |
|---|---|---|---|
| train ∩ val / train ∩ test / val ∩ test (hive keys) | 0 / 0 / 0 | 0 / 0 / 0 | PASS |
| window hives outside any split (orphans) | 0 | 0 | PASS |
| split hives absent from data (unused) | 0 | 0 | PASS |
| `window.split` vs `split(hive_key)` mismatches | 0 | 0 | PASS |
| total windows vs `prep_stats.json` | 505 696 | 505 696 | PASS |
| windows train / val / test | 315 307 / 70 112 / 120 277 | same | PASS |
| hives train / val / test (55 total) | 33 / 11 / 11 | 33 / 11 / 11 | PASS |
| label counts vs `prep_stats.json` | 501 621 / 2 769 / 649 / 657 | same | PASS |
| LOHO folds: `train ∩ test = ∅` (each of 55) | 0 leaked | 0 | PASS |
| LOHO folds: `train ∪ {test} = all 55 hives`, test hives bijective | complete | complete | PASS |

Hive keys are assigned in `prep_dataset.make_splits()` (seed 7): the sorted
unique hive list is shuffled once, then sliced 20 % test / 20 % val / 60 %
train; each window inherits its hive's split (`win["split"] =
win["hive_key"].map(split_of)`), so a row can never be split away from its
hive. The LOHO folds are generated from the same shuffled list
(`{"test_hive": k, "train_hives": keys != k}`) — one fold per hive.

Independent corroboration: the 55-fold leave-one-hive-out study
(`04_Donnees/ia/loho_study.json` [M]) puts the leaky row-split at 0.850 acc
vs **0.816 for LOHO — a −3.4 pt leakage gap**, i.e. row-splitting *would*
have flattered the models; the shipped split does not use it. (Window total:
**505 696** — an earlier draft of §10 said "505 396"; typo, corrected there.)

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
Table above is the synthetic-era run; the **real Senger compression study is
done** — `04_Donnees/ia/compression_study.json` [M]: DT depth4 **1 734 B** →
RF 16×depth8 **357 183 B** (RF 8×depth6, the shipped edge model, 66 974 B
under the study's `balanced` protocol; the shipped `model.h` is 72 945 B
under `balanced_subsample` + the votes patch — same family, different recipe).
On real data the shipped choice stayed **RF 8×depth6**: it is the cascade's
confidence source (a single tree has no vote share), and the model search
(§12) found no better family anyway.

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
**Update 2026-12-05 — done on real data:** `04_Donnees/ia/loho_study.json`
[M], 55 LOHO folds: row-split 0.850 → **LOHO 0.816 (−3.4 pts)**, LOAO 0.822
(36 folds) — see §3a for the full leakage verification.

## 8. Robustness tests [M] — 2026-12-02 (`03_Simulation/robustness_test.sh`)

| Test | Result |
|---|---|
| Cloud API killed mid-run | 75 rows buffered in fog SQLite spool |
| Cloud restarted (30 s flush cycle) | 75/75 flushed, **0 lost**, spool empty |
| 10 s broker outage, 5 emulated hives | **5/5 reconnected**, 149 sent, 0 errors |

First run of Part A had a flawed PID capture (uvicorn never died) — fixed with
`exec` inside the subshell; the numbers above are from the corrected run.

## 9. Next steps

1. ~~Real Senger data through `prep_dataset.py` + retrain edge/fog models~~ ✅
   done (§10): `prepared_real/` (505 696 windows), edge/fog models trained,
   S1/S2/S3(+cascade) benchmarked on real data (§3), leakage verified (§3a).
2. ~~Compression study~~ ✅ done (§6).
3. ~~Broker-failure robustness run~~ ✅ done (§8) incl. the
   `docker stop mosquitto` variant on the own-broker setup (2026-12-14,
   `03_Simulation/logs/wp4_own_broker_2026-12-14.log`).
4. ~~Grafana/Node-RED dashboard wiring~~ ✅ done 2026-12-10 (§12): Node-RED flow
   fixed + generated by compose (auth user, sqlite after normalize), Grafana +
   InfluxDB provisioned in compose, Fog writes Influx line protocol.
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
| windows (60 min, hop 30) | **505 696** |
| labels (normal/pre/imminent/post) | 501 621 / 2 769 / 649 / 657 |
| nuisance-masked | 855 |
| splits (by hive key) | train 315 307 / val 70 112 / test 120 277 |

### Edge model (real data, class-weighted, NaN→0 policy matching firmware)

| model | acc | F1_macro | model.h |
|---|---|---|---|
| DT depth6 baseline | 0.903 | 0.245 | 12.7 KB |
| RF 8×depth6 (balanced_subsample) | **0.910** | **0.264** | 72.9 KB (votes-patched) |

Notes: NaN features are zeroed before training to match the firmware's
imputation (the exported C tree cannot replicate sklearn's learned NaN routing).
Macro-F1 ≈ 0.26 with 0.8 % rare-class windows is the honest real-data baseline;
improving it (resampling, feature redesign, cascade thresholding) is the tuning
track. The balanced 300-window `test_data.h` keeps the on-device demo meaningful.

## 11. Edge artifact provenance + Annex F.6 consistency (2026-12-05) [M]

New harness `ia/check_f6_consistency.py --prep 04_Donnees/prepared_real
--edge edge/wokwi --log 03_Simulation/logs/wokwi_replay.log`
→ `04_Donnees/ia/f6_consistency.json` — **OVERALL: PASS**, no regeneration
needed.

| Check | Result |
|---|---|
| `test_data.h` rows found in the REAL test split | **300/300** (labels 300/300) |
| PC forest vs exported C model, same 300 inputs (export rule = hard vote) | **100.0 % agreement**, both acc **0.320** |
| On-device printout vs compiled C model | 0.320 vs 0.320, \|Δ\| = **0.000** (device N=300 = replay set) |
| sklearn `.predict()` on the same 300 (leaf-probability average) | 0.347, 25/300 decisions differ — **rule gap, not staleness** |

Provenance chain: `model.h` + `test_data.h` were written 2026-12-03 19:58 by
`ia/make_edge_artifacts.py` in the same run that produced `edge_model.joblib`
and `metrics_edge.json` (0.910/0.264), and every replay row exists in
`prepared_real/windows.csv`'s test split — so the artifacts are **real-data,
current, not synthetic**. The PC and C models are the same forest; they agree
bit-for-bit once both are evaluated with the aggregation rule micromlgen
exports (majority vote of the 8 trees). Consequently **no re-export and no
Wokwi re-run are required** — the flashed device already reports the C-side
number (0.320 on the class-balanced 300-window replay; the full test split
under the same rule is 0.883 acc / 0.254 F1 vs 0.910 / 0.264 under sklearn's
rule — the latter is what `metrics_edge.json` quotes).

Side finding (fixed 2026-12-10, §12): `v.conf` **was** hardcoded to `1.0f` in
`swarmsense_edge.ino`, so the shipped escalate rule (`cls != 0 && conf < 0.8f`)
never fired and S4 degraded to S3 on-device. Fixed by exposing the 8 trees'
votes from `model.h` (`votes_out` parameter, patched in by
`make_edge_artifacts.py`); firmware confidence is now the winning-vote share
and escalation fires exactly as benchmarked (7.6 %). The F.6 harness still
PASSes on the patched model (PC = C = 0.320, 100 % export-rule agreement).

## 12. Code review, fixes & E2E verification (2026-12-10)

Full review of edge/fog/cloud/ia against the spec (E1–E8, F.2/F.6/F.7/F.8) and
the docs above. Bugs found in shipped code and fixed:

**Edge firmware (`edge/wokwi/swarmsense_edge.ino`)**
- Real cascade confidence from tree votes (`model.h` `votes_out=0` patch in
  `ia/make_edge_artifacts.py`) — escalation now actually fires (was hardcoded 1.0).
- `hour_frac` from NTP when synced else neutral 0.5; telemetry `ts` = epoch-ms
  when synced else `millis()` (Fog handles both explicitly; previously live
  messages fed `millis()` to `gmtime()` → bogus hour feature).
- Telemetry/alerts now carry a per-node `key` (HIVE_ID) — real Edge messages
  previously had no hive identity, collapsing every hive into one Fog peer group.
- `computeFeatures`: `t_out`/`h` means now over *valid* readings only (divided
  by total n before); telemetry guarded against empty ring; unused semaphore removed.
- TLS gated by `#if MQTT_TLS` (value-checked with safe default 0; was `#ifdef`).

**Fog (`fog/fog/service.py`, compose, Mosquitto, Node-RED, Grafana)**
- Bundle **imputer is now applied** at runtime (was loaded and discarded — the
  HGB was trained on median-imputed features but served raw ones).
- `peer_dev_slope` is now a true peer deviation (was the hive's own slope).
- Spool stores the **enriched** payload (with `fog_verdict`) — retries after an
  outage now forward exactly what the live path sent.
- Mosquitto compose now actually starts: `entrypoint.sh` generates the missing
  `passwd` file from env (edge25/fog25/nodered25), ACL gained `nodered25`;
  no secret is committed (`passwd` git-ignored).
- Node-RED: flow is mounted/generated by compose (custom image with dashboard +
  sqlite palette), broker uses authenticated `nodered25`, sqlite writes the
  *normalized* row (was wired raw off `mqtt-in` with an undefined `$payload`),
  alert text reaches a dashboard template + debug node (Telegram bridge honestly
  documented as unwired — needs a bot token secret).
- Grafana/InfluxDB are now provisioned services; the Fog writes line protocol
  (`measurements`/`verdicts`/`alerts`) when `INFLUX_URL` is set — previously the
  dashboard JSON queried measurements nothing ever wrote.
- Optional OTA-sim publisher: `OTA_SAMPLE_MS` env publishes the retained
  `edge/commande/model` config on connect (claimed in the docstring, absent before).

**Cloud (`cloud/app.py`)**
- Hive identity: `key` → `hive` → `team` fallback (was `key` or `"?"`).
- Optional `CLOUD_API_TOKEN` (`X-API-Key` header) on write endpoints — the Fog
  sends it when configured; unset = open local-simulation mode, documented.
- `POST /api/drift` validates the model file exists inside `MODEL_DIR`
  (basename only, no path traversal) and no longer claims to trigger training:
  it registers the version; retraining remains the ia/ pipeline's job.
- Payload size cap (64 KB → 413); `ts` type-guarded. `GET /api/model/latest`
  only serves files physically inside `MODEL_DIR`.

**AI / reproducibility**
- Pinned `ia/requirements.txt` (pandas 3.1.2 / sklearn 1.10.0): the previously
  committed joblibs (sklearn 1.9.1) **crash on load** under 1.10 — all artifacts
  regenerated (`metrics_edge/fog`, `model_fog.joblib`, `edge_model.joblib`,
  `model.h` 72 945 B, `test_data.h`, compression/LOHO/benchmark studies).
  Regenerated headline numbers are unchanged within version noise (§3, §10).
- `ia/edge_model_search.py` → `04_Donnees/ia/edge_model_search.json` [M]:
  8 candidate RF recipes evaluated on val + test held-out hives. **No variant
  beats the shipped RF(8, d6, balanced_subsample)** on val macro-F1 (all
  0.240–0.245; shipped 0.243, test 0.264); stronger class weights and
  probability re-weighting (optimum = identity on val) also did not help.
  Minority-class detection on unseen hives is intrinsically hard with these
  features (balanced accuracy ≈ 0.36) — reported honestly, not tuned away.
- Removed the stale synthetic-era duplicate `ia/metrics_scenarios.json`; the
  canonical copy is `04_Donnees/ia/metrics_scenarios.json`.

**E2E suite — `03_Simulation/e2e_test.py`, 16/16 PASS [M] (2026-12-10)**
Phase A: imputer applied, peer_dev_slope = 45.0 vs own slope 30 (old bug would
return 30), millis→0.5 hour rule, enriched spool. Phase B: live
emu→Fog→Cloud with Cloud-down spool and flush recovery (60/60 rows with
`fog_verdict`), token 401/200. Phase C: own Mosquitto — anonymous rejected,
edge25 writes `edge/#` but **not** `fog/verdict`, fog25 writes `fog/verdict`.
Plus: `verify_splits.py` 19/19 PASS and `check_f6_consistency.py` PASS re-run
on the regenerated artifacts. Firmware: PlatformIO ESP32 build SUCCESS
(RAM 8.5 %, Flash 45.0 % = 589 369 B [M]) and Wokwi CLI replay of the new ELF
prints 0.320 (N=300) [M] at 64.1 µs [I] — the build caught one bug in the new
time code (`&time(nullptr)`), fixed before this run
(`03_Simulation/logs/wokwi_replay_2026-12-10.log`).

**Docker stack verification (2026-12-10).** `docker compose up -d --build` in
`fog/` — building/running exposed four more shipped bugs, all fixed:
(1) Mosquitto could not read its `passwd`/`acl` after dropping privileges
(entrypoint now chowns them to the `mosquitto` user, 0600/0644);
(2) Grafana could not mount a single dashboard file inside its read-only
provisioning mount, and could not read the 0600 dashboard JSON — dashboards
now live in one `grafana/dashboards/` directory with 0644 files;
(3) Node-RED used `/root/.node-red` instead of `/data` (empty flows, palette
invisible) — custom image now runs as `node-red` with `--userDir /data`;
(4) Node-RED ignored inline broker credentials ("not authorised") — the
image ships a settings template with `credentialSecret: false` and generates
`flows_cred.json` from `NODERED_MQTT_PASSWORD` at start.
Verified live: Node-RED connects authenticated to Mosquitto, the flow stores
normalized rows in its SQLite `measurements` table (sqlite node in
`prepared` mode with `msg.params`, table created by the entrypoint; gauge
node gained the required `format` property), Grafana reports healthy with
the InfluxDB datasource and the `swarmsense-apiary` dashboard provisioned
(its `measurements` queries needed quoting for InfluxQL), and the Fog
container scores telemetry, publishes `fog/verdict`, writes Influx
line-protocol points and spools to SQLite while the Cloud is down.

**WP4 closure (2026-12-14).** Broker matrix and QoS final policy frozen in
`docs/01_milestone2_architecture.md` §2–§3 (three brokers by spec option:
public A for Wokwi-reachable tests, EMQX Cloud TLS B for the Edge live path,
own Mosquitto C/E for Fog-side auth+ACL proof). New evidence log
`03_Simulation/logs/wp4_own_broker_2026-12-14.log` [M]: own-broker delivery
as `edge25` → broker → `fog25` subscriber (75/75, 0 errors), `docker stop`
of the broker for 8 s mid-test, restart, post-restart recovery 75/75
(0 errors) — this closes the `docker stop mosquitto` robustness variant.
No WP4 code changed in this closure (service/cloud/firmware are byte-identical
to the Dec-10 E2E-verified state); WP4's only remaining *declared* limitation
is publisher QoS 0, justified per topic in §2 of the architecture doc.

**J3/M3 audit (2026-12-14).** Full re-verification ahead of the 20 Dec J3 gate:
`verify_splits` 19/19 PASS, Annex F.6 PASS, `e2e_test.py` 16/16 PASS,
`telegram_e2e_test.py` 9/9 PASS (logs `03_Simulation/logs/*2026-12-14.log`).
Two gaps found and fixed: (1) the Fog model-pull loop was unwired — now the
Fog polls `GET /api/model/latest` every `MODEL_POLL_INTERVAL_S` (default 300 s),
validates the joblib bundle, dedupes by SHA-256 and hot-reloads (proven live:
`model reloaded from cloud` in both host and container Fog); (2) on Linux,
`host.docker.internal` did not resolve inside the Fog container (Cloud
forwarding/pull silently failing) — fixed with
`extra_hosts: host-gateway`, after which the full stack retest passed
(status retained, verdicts → PostgreSQL, Influx points, Node-RED rows,
Grafana). M3 submission PDF + checklist: `docs/milestone3_submission.pdf`,
`docs/07_m3_submission_checklist.md`.

**PostgreSQL Cloud redesign (2026-12-14).** The Cloud was rebuilt cleanly on
PostgreSQL (SQLAlchemy models in `cloud/models.py`: `apiaries`, `hives`,
`measurements` JSONB + extracted topic/score, `telegram_links`, `alert_logs`,
`model_versions`) — SQLite code, `cloud.db` and the `telegram.env` mechanism
deleted, no legacy endpoints kept. New Fog→Cloud ingest contract v2
(`{hive_key, observed_at_ms, topic, fields, fog_verdict}`; Fog, benchmark and
both shell scripts updated). Verified: `telegram_e2e_test.py` 9/9 (ephemeral
PG container), main E2E suite 16/16 (Phase B now asserts via PG-backed API —
61 spooled measurements flushed after outage), and the full
`cloud/docker-compose.yml` stack (health/ingest/query smoke). Schema/run
docs: `cloud/README.md`.
