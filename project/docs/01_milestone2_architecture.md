# SwarmSense — Edge–Fog–Cloud architecture

**Requirement covered:** E4 (architecture diagram, topology, data flows, justification of
function placement: latency, bandwidth, security) — and E2/E3/E5.

Diagram: [`../architecture/edge_fog_cloud_architecture.svg`](../architecture/edge_fog_cloud_architecture.svg)
(regenerate with `python3 architecture/make_diagram.py`). This document describes the system as
implemented on 2026-12-18; measured numbers are in `docs/03_milestone3_progress.md`.

## 1. Problem and placement logic

The system must warn a beekeeper that a hive may swarm, and show each colony's
state (normal / pre-swarm / imminent / post-swarm). The warning horizon dictates
the layer:

| Decision | Horizon | Where | Why |
|---|---|---|---|
| compute the window's features and a first opinion from them | every 60 min of simulated time | **Edge** | works without backhaul; lowest latency and bandwidth; the features are computed where the sensors are |
| compare the hive with its apiary neighbours and decide | hours – days | **Fog** | needs the other hives' features (peer deviations) and the heavier model; keeps working when the Internet is down |
| storage, dashboards, alerts to the beekeeper, model registry, drift | days+ | **Cloud** | long history, versioning, Telegram; latency-insensitive |

Placement is decided by "where the inputs of the decision are", not by "where the
model fits". Only the Edge sees the sensors, so only the Edge computes the
features; only the Fog sees several hives, so only the Fog can use peer context.

## 2. Topology and data flows

```
EDGE (ESP32, Wokwi)                    FOG (Docker host)                      CLOUD (same host, other containers)
─────────────────────                  ─────────────────────────────         ────────────────────────────────
sensors → taskAcq → queue              Mosquitto (accounts, ACL, TLS)        FastAPI + PostgreSQL
taskInfer: 8 features + 8-tree forest  inference service (Python):           web dashboard (/)
        │ verdict {f, votes}           features as sent + peer deviations,    model registry, drift monitor,
taskCom (MQTT, offline queue) ──MQTT──▶ HistGradientBoosting, SQLite spool ──REST──▶ Telegram bot
retained parameters ◀── retained ────── Node-RED dashboard, InfluxDB, Grafana ──model pull──▶ Fog
```

### Topics (prefix per team — Annex F.2)

| Topic | Dir | Payload | Retained | Role |
|---|---|---|---|---|
| `m2i2a/equipe25/edge/verdict` | E→F | `{ts, key, cls, abnormal, n_trees, escalate, f:[8 features]}`, one per inference (~163 B); a missing feature is `null` | no | the only message the Fog scores |
| `m2i2a/equipe25/edge/sensors` | E→F | raw sample heartbeat (~218 B) | no | dashboards only |
| `m2i2a/equipe25/edge/alerts` | E→F | alert of the Edge alone | yes | last alert stays visible to late subscribers |
| `m2i2a/equipe25/fog/verdict` | F→all | `{ts, key, edge_cls, escalated, fog_cls, fog_score, fog_class, fog_alert, model}` | no | superseded by the next window |
| `m2i2a/equipe25/fog/status` | F→all | heartbeat: Cloud reachable, spool, model hash and version, alert threshold | yes | dashboards |
| `m2i2a/equipe25/edge/commande/model` | F→E | sampling period, vote thresholds | yes | applied at (re)connect |

Fog → Cloud is **REST** (`POST /api/measurements`, `POST /api/fog/status`,
`GET /api/model/latest`), so the project has both an MQTT and an HTTP interface
(E5). The Cloud requires `X-API-Key` on writes; the Fog sends
`CLOUD_API_TOKEN`. Inside the Docker network the REST calls are plain HTTP;
the Edge → broker hop is MQTT over TLS with a pinned private CA.

**QoS policy.** Publishers use QoS 0 (PubSubClient has no other publish mode)
and durability is built above it: the Fog writes every message to its SQLite
spool before any network I/O and drops a row only when the Cloud has accepted
it (measured in `03_Simulation/e2e_test.py` B3 and `robustness_test.sh`); the
Edge keeps a bounded queue of unsent messages while offline. Messages refused
by the broker during an outage are lost and counted as such in the robustness
log.

## 3. Security (E5)

* **Broker:** Mosquitto 2.0 with `allow_anonymous false`, three accounts
  (`edge25`, `fog25`, `nodered25`) and a topic ACL (`fog/mosquitto/config/acl`):
  the Edge publishes `edge/#` only, the Fog owns the prefix, Node-RED reads.
  Passwords are generated at container start from the stack's `.env`; nothing
  is committed. TLS on 8883 uses a private certificate authority created on the
  server by `deploy/gen-certs.sh`; the firmware pins the CA
  (`WiFiClientSecure`, `setInsecure()` is never used) and waits for NTP so the
  certificate dates can be checked.
* **Verified** by `03_Simulation/broker_acl_test.py` and
  `server_tls_test.sh`: anonymous login refused, `edge25` cannot publish
  `fog/#`, the public port presents the pinned certificate, the plain MQTT
  listener is not reachable from outside.
* **Cloud:** token check with `hmac.compare_digest`; uploaded model files are
  stored under `MODEL_DIR` only and never overwrite a published file; the
  dashboard escapes all dynamic text.
* **Secrets:** the server's `.env` (mode 600) holds the generated passwords; the
  private `edge/wokwi/config.h` is git-ignored and rendered by
  `deploy/render_config_h.py`; the public Wokwi upload never contains a
  password (`03_Simulation/sync_wokwi_upload.sh` refuses to build one).
* **Deployment:** the old public-broker and Tailscale/EMQX experiments of
  December 2026 are superseded by the deployed server
  (`deploy/README.md`); `tailscale_funnel_test.sh` stays as a fallback path.

## 4. AI placement and decision rules

| Layer | Model | Inputs | Size |
|---|---|---|---|
| Edge | RandomForest 8 × depth 6 → micromlgen → `model.h` (tree votes exposed) | 8 features of a 60-min window: weight step and slope, centre-margin gradient mean and variance, centre and outside temperature, humidity, hour of day | ~70.7 KB C source; Flash 44.8 % (replay build) |
| Fog | HistGradientBoosting (depth 3, 8 leaves, 300 iterations) | the same 8 features as sent + 3 peer deviations (own − median of the other hives in the last 30 min) | 813 KB joblib bundle with median imputer and threshold |
| Cloud | no inference model: registry, drift monitor (z-scores against the training reference), retraining by the `ia/` scripts | — | — |

**Decision rules** (`ia/alert_policy.py`, one false-alarm budget of 30 per hive-month):

* Edge: `abnormal` = number of trees not voting "normal"; local alert at 8 of
  8, "hand to the Fog" flag from 4 of 8.
* Fog: alert when P(swarm window) ≥ 0.8263.
* The system alerts when either does (S4 in `ia/benchmark_scenarios.py`).

**Why not let the Edge decide alone:** on the held-out hives the Edge alone
flags 3 of 4 swarm episodes with 30 false alarms per hive-month; the Fog alone
flags 3 of 4 with 16; together 4 of 4 with 37. Neither is precise (about 5 % of
alerts are true) — see the progress report §4 for the full trade-off table.

## 5. Robustness

* Edge: bounded offline queue, drained on reconnect; OTA values win over the
  adaptive sampling tick until reboot.
* Fog: SQLite spool (20 000 rows max) when the Cloud is unreachable, with
  back-off; re-subscribes alone after a broker restart; an invalid registry
  artifact is rejected and the current model kept.
* Cloud: alert sending runs in a worker thread; the Telegram poller backs off
  on errors; at most one Telegram alert per hive per 120 s.
* Model update is a *pull*: the Fog polls `GET /api/model/latest` every
  `MODEL_POLL_INTERVAL_S` and swaps the bundle atomically when the SHA-256
  changes; the Edge receives retained parameters — no push channel.

## 6. Simulation constraints (Annex F.1, F.8)

* Wokwi timing is indicative [I]; accuracy on replayed `test_data.h` is measured [M].
* The Python emulator replays real windows through the real Edge forest; it does
  not compute features from sensors. Only the Wokwi node does.
* Energy and cost are estimates [E] from datasheets and catalogue prices.
* The Edge → Fog link always crosses a real MQTT broker.

## 7. Status at the M3 gate (2026-12-18)

- [x] Wokwi ESP32 firmware: 3 FreeRTOS tasks + queues + `esp_timer`, sensors
      DHT22 + DS18B20 (×5) + HX711, JSON over MQTT/TLS, reproducible PlatformIO build
- [x] `test_data.h` replay with on-device accuracy printout; F.6 consistency check PASS
- [x] One compose stack: broker (auth + ACL + TLS), Node-RED, InfluxDB, Grafana, Fog, PostgreSQL, Cloud
- [x] Cloud: ingest, PostgreSQL, dashboard, model registry, drift monitor, Telegram bot
- [x] Full Senger dataset: 505 696 windows, hive-disjoint splits (18/18 checks)
- [x] E2E suite 29/29 (2026-12-19), robustness 6/6, Telegram/admin 17/17, broker ACL 4/4
- [x] Deployed on the project server behind forwarded ports (`deploy/README.md`)
