# Milestone 3 — AI pipeline and operational MQTT chain (progress report)

> **Post-M3 changes (2026-12-21, not part of this report's evidence):**
> web-UI login (username/password sessions alongside the API token),
> multi-page Cloud UI, header redesign, Grafana structured-query fix,
> Node-RED group-width fix, Fog/Cloud code refactors, and a simplified
> build-on-server `deploy.sh` (all services via the one compose file) were deployed
> after this report was written. Access rules in §2 below describe the
> 2026-12-19 submission state; current behaviour is documented in
> `cloud/README.md`.

**Status (2026-12-19):** the chain Edge → MQTT/TLS → Fog → REST → PostgreSQL →
dashboard/Telegram runs end to end and is deployed on the project server. The
Fog and Edge models were retrained and their decision thresholds set by one
false-alarm budget. Their quality is weak and is reported as measured in §4.
Every number below was produced on 2026-12-18 by a script in `ia/` or
`03_Simulation/`, and the local suite was re-run on 2026-12-19 with the same
results (§5); the logs are in `03_Simulation/logs/` (file names in §5).
The deployed server was unreachable on the morning of 2026-12-19 and was
back by midday; all server tests were then re-run successfully (§5).
Labels: **[M]** measured, **[I]** indicative (simulator), **[E]** estimated.

## 1. What is delivered

| Piece | Where | Evidence |
|---|---|---|
| Edge firmware: features on the node, 8-tree forest, vote rule, verdict message, offline queue, parameter update | `edge/wokwi/` (PlatformIO `replay` and `live` environments) | Wokwi replay log, F.6 check (§6) |
| Broker with accounts, topic ACL and TLS | `fog/mosquitto/`, `project/docker-compose.yml` | ACL test, TLS test (§5) |
| Fog inference service: scoring with peer deviations, SQLite spool, model pull from the Cloud registry | `fog/fog/` | e2e suite, robustness test (§5) |
| Dashboards: Node-RED, Grafana + InfluxDB | `fog/nodered/`, `fog/grafana/` | running in the stack |
| Cloud: ingest, PostgreSQL, web dashboard, model registry, drift monitor, Telegram bot | `cloud/` | Telegram/admin e2e test (§5) |
| One compose file and a deploy script | `project/docker-compose.yml`, `deploy/` | deployment (§2) |
| Python emulator replaying real windows | `ia/emu_apiary.py`, `04_Donnees/ia/demo_apiary.json` | used by every live test |

## 2. Deployed chain

One Docker host runs the whole stack (`deploy/deploy.sh`). The server has no
IP of its own; a port forwarder maps four public ports:

| Public | Service | Access |
|---|---|---|
| `http://ssh.alpha.openscaler.net:9484` | Cloud dashboard + API | public read, token for writes |
| `http://ssh.alpha.openscaler.net:9131` | Grafana | view-only, no login |
| `http://ssh.alpha.openscaler.net:9437/ui` | Node-RED dashboard | public (editor disabled) |
| `ssl://ssh.alpha.openscaler.net:9521` | MQTT over TLS, private CA | accounts `edge25`, `fog25` |

Plain MQTT, PostgreSQL and InfluxDB listen on `127.0.0.1` only. Secrets are
generated on the server into `/opt/swarmsense/.env` (mode 600) and never
printed; the Telegram bot token is the only value copied from the development
machine.

## 3. Message contract and decisions

All topics are under `m2i2a/equipe25/`.

| Topic | Direction | Payload | Role |
|---|---|---|---|
| `edge/verdict` | Edge → Fog | `{ts, key, cls, abnormal, n_trees, escalate, f:[8 features]}` | one per inference; the Fog scores exactly these features |
| `edge/sensors` | Edge → Fog | raw sample | heartbeat for the dashboards, never scored |
| `edge/alerts` | Edge → Fog | retained alert | local alert of the Edge alone |
| `fog/verdict` | Fog → all | `{ts, key, edge_cls, escalated, fog_cls, fog_score, fog_class, fog_alert, model}` | the Fog's decision for that window |
| `fog/status` | Fog → all | retained heartbeat | broker, Cloud reachable, spool size, model hash and version, alert threshold |
| `edge/commande/model` | Fog → Edge | retained parameters | sampling period and vote thresholds |

Decisions (set by `ia/alert_policy.py`, budget of 30 false alarms per hive and
per month of observation):

* **Edge:** a local alert needs all 8 trees voting abnormal; from 4 abnormal
  votes the window is marked for the Fog. The Edge never derives anything else.
* **Fog:** alert when P(swarm window) ≥ 0.8263.
* **System:** an alert when either decides so.

The Fog uses the features as sent, plus each weight/temperature feature's
deviation from the median of the other hives seen in the last 30 minutes.
Before this pass the Fog derived its own features from raw telemetry and was
served a vector it had never been trained on; that code is gone.

## 4. Model quality — as measured

**Data and splits.** 505 696 windows of 60 min (hop 30 min) from 55 hives of
the Senger dataset; 8 features; labels 0 normal / 1 pre-swarm (up to 7 days
before) / 2 imminent (24 h) / 3 post-swarm (24 h). Splits are by hive: 33 /
11 / 11 hives (315 307 / 70 112 / 120 277 windows), 18/18 checks pass
(`ia/verify_splits.py`). The test hives carry 4 swarm episodes.

**Method.** The Fog model was chosen among 12 configurations by
leave-one-hive-out average precision on the 10 non-test hives that contain
swarm windows; the choice is depth 3, 8 leaves, 300 iterations. The alert
threshold of each model is then set so that its out-of-fold false alarms on
20 non-test hives (346 hive-months) stay under the budget. Test hives are used
once, at the end.

**Trade-off (table `04_Donnees/ia/alert_budget.json`, built by `ia/alert_budget.py`).**
Windows: recall / precision of swarm windows on the test hives. Episodes: swarm
episodes with at least one alert in the 8 days around them (number flagged
before the swarm in brackets). FA: false alarms per hive-month on the test
hives. Chance: share of episodes that alerts placed at random at the same rate
would also "detect".

| Budget (FA per hive-month) | Fog threshold | Window recall / precision | Episodes | FA | Chance |
|---|---|---|---|---|---|
| 3 | 0.9835 | 0.00 / 0.027 | 1/4 (1) | 1.4 | 32 % |
| 15 | 0.9379 | 0.04 / 0.047 | 2/4 (2) | 6.9 | 84 % |
| **30 (deployed)** | **0.8263** | **0.13 / 0.063** | **3/4 (2)** | **16.1** | 99 % |
| 60 | 0.4239 | 0.22 / 0.052 | 4/4 (3) | 33.7 | 100 % |
| 180 | 0.0012 | 0.66 / 0.040 | 4/4 (3) | 134.2 | 100 % |

The Edge forest alone has no vote count that meets a budget below 90: its
strictest rule (8 of 8) gives 0.20 / 0.054, 3/4 episodes (2 before), 30.2 FA.

**Scenarios on the test hives (`ia/benchmark_scenarios.py`, deployed rules).**

| Scenario | Rule | Accuracy / macro-F1 | Window recall / precision | Episodes | FA per hive-month |
|---|---|---|---|---|---|
| S1 all-Cloud | Cloud model ≥ 0.8263 | 0.956 / 0.282 | 0.125 / 0.061 | 3/4 | 16.5 |
| S2 Fog | P(swarm) ≥ 0.8263 | 0.956 / 0.275 | 0.127 / 0.063 | 3/4 | 16.1 |
| S3 Edge alone | 8 of 8 trees | 0.884 / 0.254 | 0.205 / 0.054 | 3/4 | 30.2 |
| S4 cascade (deployed) | Edge alert OR Fog alert | 0.938 / 0.265 | 0.210 / 0.046 | 4/4 | 37.1 |

**What this means.** Accuracy near 0.95 is the 99 % "normal" class and says
nothing. The honest figures are these: at the deployed point, about 5 % of
alerts fall on swarm windows, against 0.8 % for all windows — the models rank
swarm windows roughly 6 to 8 times above chance, and 95 % of the alerts are
false. Alerts placed at random at the same rate would also flag almost every
episode, so "episodes detected" is not evidence of skill by itself. Of the 4
test episodes, 2 get an alert before the swarm (19.5 h and 7 days ahead), one
only 8 h after it and one not at all. The cascade is kept because it is the
only configuration that flags all 4, at the cost of twice the false alarms of
the Fog alone. Two attempts to improve this were measured and rejected:
feeding the Edge vote count to the Fog model as an extra feature (no gain on
the test hives), and the earlier Edge model search (no better forest).

## 5. Evidence (local suite and server re-runs 2026-12-19; first server runs 2026-12-18, logs in `03_Simulation/logs/`)

| Test | Result [M] | Log |
|---|---|---|
| `e2e_test.py` — unit checks, live chain with real windows, Cloud outage, model hot-reload, broker ACL | 29/29 PASS | `e2e_2026-12-19.log` |
| Cloud stopped while traffic flows: 239 windows sent, rows spooled / delivered after restart | 541 / 541 | same (B3) |
| New model published in the registry → Fog pulls and reloads it | `model reloaded from cloud (version=v2 …)` | same (B4) |
| `robustness_test.sh` against the compose stack | 6/6 PASS | `robustness_2026-12-18.log` |
| Broker stopped 12 s mid-run | 6 nodes reconnected alone; 249 windows published, 182 publishes refused; Fog scored 179/179 afterwards | same |
| Cloud stopped while traffic flows (compose stack) | 403 rows spooled, 403 delivered after restart | same |
| `telegram_e2e_test.py` — apiaries, linking, alert dispatch, registry, drift (stub Bot API) | 17/17 PASS | `telegram_e2e_2026-12-18.log` |
| `broker_acl_test.py` — anonymous refused; `edge25` cannot publish `fog/#`; `fog25` can | 4/4 PASS | `broker_acl_2026-12-18.log` |
| `verify_splits.py` | 18/18 PASS | `verify_splits_2026-12-19.log` |
| `check_f6_consistency.py` | PASS on all three legs | `f6_consistency_2026-12-19.log` |

Against the deployed server, from a laptop over the Internet:

| Test | Result [M] | Log |
|---|---|---|
| `server_tls_test.sh` — TLS with the pinned private CA (TLS 1.3), anonymous refused, ACL, plain 1885 closed | 6/6 PASS (re-run 2026-12-19) | `server_tls_2026-12-19.log` |
| `e2e_test.py --cloud-url … --tls` — emulator over TLS, Cloud stores the verdicts, model published → Fog reloads it, trained model published back | 22/22 PASS: 359 windows sent, 359 Fog verdicts returned, 359 stored; Fog ends on the trained model (`v5`) | `e2e_server_2026-12-18.log` |
| `robustness_test.sh --remote` — Cloud and broker stopped on the server mid-traffic | 6/6 PASS: Cloud down → 403 rows spooled, all 403 delivered; broker down 12 s → 251 windows published, 180 refused (lost), 6 nodes reconnected; Fog scored 179/179 after | `robustness_server_2026-12-19.log` |
| `esp32_live_capture.sh` — Wokwi node over TLS to the server, serial monitor and broker traffic recorded together | device leg proven: Wi-Fi + MQTT/TLS connected, retained OTA parameters applied, `edge/sensors` published and seen by the capture client. No 60-sample verdict occurred within Wokwi's 5-minute free session cap at simulated sensor pacing, so this log has no Fog verdict for a Wokwi-originated window (Fog scoring of Edge verdicts is proven by the emulator runs above) | `esp32_live_2026-12-19.log` |
| Server availability 2026-12-19 | unreachable in the morning (connect timeout on 9521/9484/SSH), back by ~10:45 UTC; the re-runs above were then made | — |

## 6. Studies required by the spec

* **Annex F.6 (PC model = exported C model = device).** On the 300 replay
  windows the sklearn forest under the export rule and the compiled `model.h`
  agree on 100 % of the windows (accuracy 0.323 both), and the Wokwi replay
  prints 0.323. sklearn's own `.predict()` differs on 24 windows by design
  (leaf-probability average instead of hard vote).
* **On-device cost.** 34.2 µs per inference in the simulator [I] (2026-12-19 replay). Firmware
  build [M]: `replay` RAM 8.5 % (27 856 B), Flash 44.8 % (587 749 B);
  `live` (WiFi + TLS) RAM 17.0 % (55 748 B), Flash 83.1 % (1 089 315 B, 2026-12-19 build).
* **Compression (`ia/compress_model.py`, test hives).** Alert = the model's own
  prediction is not "normal": DT depth 4 (2 447 B) recall 0.645 / precision
  0.053; DT depth 6 (8 540 B) 0.620 / 0.059; RF 4×depth 4 (11 634 B) 0.276 /
  0.026; RF 8×depth 6 (72 815 B) 0.294 / 0.028; the shipped forest with
  thresholds on a 1/256 grid (70 306 B) 0.290 / 0.027; RF 16×depth 8
  (435 359 B) 0.274 / 0.037. The forest is kept for its vote rule, not for
  accuracy; a single tree is 8× smaller and no worse.
* **Hive-independent validation (`ia/loho_eval.py`, shipped forest).** Random
  row split 0.823 accuracy / 0.258 macro-F1; leave-one-hive-out (55 folds)
  0.816 ± 0.201 / 0.345; leave-one-group-out (36 folds, a proxy: the data has
  no apiary coordinates, hives are grouped by key) 0.824 ± 0.160 / 0.339. With
  this recipe no leakage gap is visible; the splits stay by hive anyway.
* **Uplink (`network_budget` in `metrics_scenarios.json`).** Heartbeat 218 B;
  verdict 163 B. Per hive and minute of simulated time: all-Cloud 218 B,
  Fog and cascade 5.4 B (one verdict every 30 min), Edge alone 0.

## 7. What changed in this pass

* **Feature contract.** The Edge sends its 8 features in `edge/verdict`; the
  Fog uses them verbatim. The Fog no longer derives features.
* **Decision thresholds.** Both models are calibrated on the same hives, for
  the same false-alarm budget; episode-level metrics and a chance reference
  replaced accuracy as the reported criterion.
* **Cloud.** Model registry with an upload endpoint (the bundled model is
  published as v1 at first start), Fog heartbeat, drift monitor, a web
  dashboard (`cloud/static/index.html`), robust Telegram poller and alert
  worker, constant-time token check.
* **Fog.** `service.py` split into `config.py`, `model.py`, `spool.py`,
  `service.py`; bounded spool; atomic model swap; an invalid registry artifact
  is rejected once and the current model kept.
* **Broker and dashboards.** One compose file; passwords and TLS config
  generated at start and owned by the `mosquitto` user (the first stack start
  crashed on a root-owned password file); Node-RED editor disabled without a
  password; Grafana and InfluxDB pinned.
* **Deployment.** `deploy/` with secrets, private CA, images built locally and
  shipped (building on the server stalled on package downloads).
* **Fixed on the way:** `POST /api/model` rejected every multipart upload
  (parameters read from the body instead of form fields); `/api/alerts`
  returned 500 as soon as one alert existed; the model upload could overwrite
  a published file.

## 8. Limits of the simulation

* Wokwi timings are indicative [I]; accuracy on replayed windows is measured [M].
* The emulator replays real windows and the real Edge forest but does not
  compute features from simulated sensors; only the Wokwi node does that.
* The models are weak (§4). The pipeline is correct; the detector is not yet
  good enough to be relied on by a beekeeper.
* Energy and cost figures are estimates [E] from datasheets and catalogue prices.
* The Edge → Fog link always crosses a real MQTT broker; locally it is plain
  MQTT on `127.0.0.1`, on the server MQTT over TLS with a pinned private CA.

## 9. Earlier work (condensed)

The detailed day-by-day log of 2026-12-02 → 2026-12-14 is in the repository
history of this file. It covers: first live chain, data acquisition through a
Kaggle mirror, the leakage verification, the Edge artifact provenance check,
the code review of 2026-12-10, the broker experiments (public broker, EMQX
Cloud, Tailscale Funnel) and the PostgreSQL rebuild of the Cloud. Where an
older number disagrees with this document, this document is right.
