# SwarmSense — Edge–Fog–Cloud architecture (Milestone 2)

**Requirement covered:** E4 (architecture diagram, topology, data flows, justification of
function placement: latency, bandwidth, security) — and the first bricks of E2/E3/E5.

Diagram: [`../architecture/edge_fog_cloud_architecture.svg`](../architecture/edge_fog_cloud_architecture.svg)
(regenerate with `python3 architecture/make_diagram.py`).

## 1. Problem and placement logic

The system must warn a beekeeper **before** a swarm departs (loss ≈ one third of the colony
plus the queen) and track colony state (normal / honey flow / collapse risk). The warning
horizon dictates the layer:

| Decision | Horizon | Where | Why |
|---|---|---|---|
| "something is happening right now" (sudden weight step, centre-temp drop) | seconds – hours | **Edge** | must work with no backhaul; lowest latency and bandwidth; keeps raw data local |
| "this hive deviates from its apiary peers / brood nest is shrinking" | 2 – 5 days | **Fog** | needs multi-hive context and heavier models (HistGradientBoosting, shipped); must survive internet outages |
| seasonal trend, drift, retraining, model versioning | 10+ days | **Cloud** | heavy training, long history, dashboards; latency-insensitive |

Placement is therefore **not** "where the model fits", but "where the decision deadline is".
Everything that can be decided on a clear signal is kept on the Edge; ambiguity is escalated
upwards (cascaded inference, see §4).

## 2. Topology and data flows

```
EDGE (ESP32, Wokwi)                 FOG (Docker: mosquitto + node-red + python)      CLOUD (VM / free tier)
─────────────────────               ─────────────────────────────────────────        ──────────────────────
sensors → taskAcq → queue           MQTT broker (auth+ACL)                           FastAPI REST
          taskInfer (TinyML tree)   inference service (HistGB, peer-relative)      PostgreSQL (+InfluxDB/Grafana)
          taskCom  (MQTT)    ──MQTT──▶  aggregates, nuisance mask                ──HTTPS REST──▶
alerts (retained, explainable) ──▶  alert engine → Telegram/SMS bridge              training / retraining
ambiguous window (escalate)  ──▶                                                ──pull model vN+1──▶ Fog
config / thresholds (OTA-sim) ◀──  retained message …/edge/commande/model      ◀──drift + criterion──
```

### Topics (hierarchical, prefix per team — Annex F.2)

| Topic | Dir | Payload | QoS | Justification |
|---|---|---|---|---|
| `m2i2a/equipe25/edge/sensors` | E→F | JSON sample batch (ts, t_i_1..5, t_o, h, p, weight) | 1 | telemetry must not be silently lost, duplicates tolerable |
| `m2i2a/equipe25/edge/alerts` | E→F | retained alert + explanation string | 2 | critical, exactly-once; retained so late subscribers (bridge) still see it |
| `m2i2a/equipe25/edge/escalate` | E→F | ambiguous window `{ts,key,cls,conf,w_step,grad}` (Fog derives the full feature vector from rolling telemetry) | 1 | rare, small |
| `m2i2a/equipe25/fog/verdict` | F→E | fused verdict / updated threshold | 0 | periodic, superseded by next |
| `m2i2a/equipe25/edge/commande/model` | F→E | retained model params (OTA-sim) | 1 | retained = applied at (re)connect |
| `m2i2a/equipe25/cloud/aggregate` | F→C | minute aggregates | bridged to REST | Cloud is REST-facing (FastAPI) |

Fog → Cloud link is **REST** (`POST /api/measurements`, `GET /api/model/latest`) —
the spec requires both an MQTT and an HTTP/REST interface (E5). Ingest contract v2
(Postgres cloud, 2026-12-14): the Fog wraps each message as
`{hive_key, observed_at_ms, topic, fields:{device payload}, fog_verdict}`; the Cloud
auto-registers hives, stores `fields` as JSONB with extracted topic/score columns, and
dispatches Telegram alerts per apiary (see `cloud/README.md`, `docs/06_...md`). The Cloud accepts an
optional `X-API-Key` token (`CLOUD_API_TOKEN` on both sides; TLS is terminated in front
of uvicorn in a real deployment — plain HTTP is for the local simulation only).

**QoS final policy (WP4 closed 2026-12-14):** the table above is the *design intent*;
the shipped, evaluated policy is QoS 0 at the publisher with application-level durability
where it matters — this is a deliberate, justified choice, not an unfinished item:

| Topic class | Shipped QoS | Justification |
|---|---|---|
| `edge/sensors` telemetry | 0 | periodic (≤5 s) and self-superseding; a lost sample is stale by seconds, duplicates/retransmits cost more bandwidth than they save |
| `edge/alerts` | 0 + **retained** | last-alert semantics: any late consumer (dashboard, bridge) still sees the current alert; Fog verdicts continue while an event persists |
| `edge/escalate` | 0 | rare and small; the underlying window is re-escalated next hop if still ambiguous |
| `fog/verdict`, `edge/commande/model` | 0 (commande **retained**) | periodic/retained state, superseded by the next publish |

End-to-end durability does not depend on broker QoS: the Fog spools every message to
SQLite before forwarding and flushes at-least-once to the Cloud (proven in
`03_Simulation/e2e_test.py` B3 and `logs/wp4_own_broker_2026-12-14.log`).
PubSubClient has no QoS-1/2 publish API; claiming broker QoS 1/2 without that plumbing
would be exactly the kind of unevidenced claim the report must avoid. (Node-RED
subscribes requesting QoS 1/2, but effective delivery QoS is the publisher's.)

## 3. Security (E5)

- **Demo path (Annex F.4 option A/B):** public broker `broker.emqx.io` with team-prefixed
  topics, no personal data. For the graded security proof we run our own **Mosquitto** with
  `allow_anonymous false`, `password_file`, `acl_file` (option C/E) — files are in
  `fog/mosquitto/config/`. The password file is **generated at container start** by
  `entrypoint.sh` from `MOSQUITTO_*_PASSWORD` env vars (no secret is committed; the
  `*-dev` defaults are throwaway local-simulation passwords). ACL enforcement is verified
  by `03_Simulation/e2e_test.py` phase C (anonymous rejected; `edge25` can write `edge/#`
  but not `fog/#`; `fog25` can write `fog/#`) — 16/16 PASS on 2026-12-10.
- **Broker decision (final, for the report/defense):** the project's broker is
  **our own Mosquitto** (Docker, auth+ACL). Tailscale Funnel `:443` is only the
  *transport* that lets the Wokwi-simulated Edge reach it; EMQX Cloud is the
  fallback demo path if Funnel is unavailable; the public broker is for quick
  tests only. Matrix of where each was used/proven:

  | Broker | Spec option | Used for | Why there |
  |---|---|---|---|
  | `broker.emqx.io:1883` (public, anonymous) | F.4-A | quick Wokwi/emu tests, RTT measurements, robustness scripts | reachable from Wokwi-GUEST; zero setup |
  | EMQX Cloud `…emqxsl.com:8883` (TLS + user/pass) | F.4-B | Edge **live** path (`edge/wokwi/config.h`, git-ignored), Fog TLS test (`03_Simulation/emqx_tls_test.sh`) | graded TLS proof on the real Edge→Fog hop, CA-pinned |
  | Own **Mosquitto** in Docker (`fog/docker-compose.yml`) | F.4-C/E | Fog/Node-RED/emulator locally, ACL proof, `docker stop` robustness | full auth+ACL control; Wokwi-GUEST cannot reach a PC-localhost broker, so the *simulated Edge* uses A/B while Fog-side components prove C/E |
  | Own Mosquitto via **Tailscale Funnel** (`…ts.net:443`) | F.4-C variant | Wokwi → own Fog demo without a public broker | **proven 2026-12-14** (`docs/06_...md` §3): TLS-terminated 443 + CA pinning + firmware NTP-wait → Wokwi ESP32 connected to own Mosquitto; 8883-to-edge unreachable, raw TCP unrouted (SNI demux). Funnel stopped after test |

  A real broker on the Edge→Fog hop is mandatory (F.2) — all three paths cross a real
  network broker, never a shared file. Evidence: `logs/wp4_own_broker_2026-12-14.log`
  (own-broker delivery under ACL + stop/start recovery), `logs/emqx_*.log` (TLS path).
- TLS: `WiFiClientSecure` + CA certificate on the Edge (option B, gated by `#if MQTT_TLS`
  with a safe default of 0), or tunnel to our own broker (option C). `setInsecure()` is
  **not used anywhere** in the shipped firmware.
- No password ever appears in the shared Wokwi project: `edge/config.h` is git-ignored,
  `config.example.h` is committed.

## 4. AI placement and cascaded inference

| Layer | Model | Features | Compression |
|---|---|---|---|
| Edge | RandomForest 8×depth6 (scikit-learn → `micromlgen` → `model.h`, votes exposed for cascade confidence) | 60-min windows (30-min hop), 8 features: weight slope & step, centre-margin gradient mean/var, centre/outside temperature, humidity, hour-of-day | 72.9 KB C array (target <100 KB) |
| Fog | HistGradientBoosting (shipped; LSTM was the M2 hypothesis, dropped at M3 for trainability on tabular windows) | 8 edge features + 3 peer-relative deviations, rolling per-hive state | joblib bundle with median imputer |
| Cloud | retraining + model registry + drift detector | full dataset | — |

**Cascade rule (dynamic offloading):** the Edge forest outputs a class + confidence, where
confidence = share of the 8 trees voting for the winning class (exposed by `model.h`'s
`votes_out` parameter). Clear cases (`cls==0` or confidence ≥ 0.8) are decided locally;
ambiguous windows are published to `…/edge/escalate` and resolved by the Fog model. This is
compared against all-Cloud / all-Fog / all-Edge scenarios (S1/S2/S3) on: F1, lead time,
false alarms per hive-month, latency (≥100 reps), bytes/min, RAM, Flash, energy [E], cost [E].

## 5. Robustness

- Edge: ring buffer of last N minutes; store-and-forward on Wi-Fi loss.
- Fog: SQLite spool when Cloud unreachable; `docker stop mosquitto` is part of the
  robustness test plan.
- Model update is a *pull*: Fog polls `GET /api/model/latest`; Edge receives retained
  parameters — no push channel needed, no bricking risk.

## 6. Simulation constraints (Annex F.1, F.8)

- Wokwi timing is indicative [I]; accuracy on replayed `test_data.h` is measured [M].
- Energy and cost are estimates [E] from datasheets and catalog prices, method stated.
- The Edge node runs real C/C++ firmware in Wokwi; Python emulation is used only for the
  20-hive load test (paho-mqtt), never as a replacement for the node firmware.
- The Edge→Fog link crosses a real MQTT broker, not a shared file.

## 7. First prototype status (this milestone)

- [x] Wokwi ESP32 project: 3 FreeRTOS tasks + queues + `esp_timer`, sensors DHT22 +
      DS18B20(×5) + HX711, JSON over MQTT (see `edge/wokwi/`)
- [x] `test_data.h` replay harness with on-device accuracy printout
- [x] Fog `docker-compose.yml`: Mosquitto (auth + ACL) + Node-RED + inference service
- [x] Cloud FastAPI skeleton: `POST /api/measurements`, `GET /api/model/latest`
- [x] Full Senger replay — real data acquired via Kaggle mirror (Zenodo 403):
      505 696 windows prepared, hive-split verified (see `04_Donnees/README.md`)
- [x] Own-Mosquitto ACL proof + Fog/Cloud E2E — `03_Simulation/e2e_test.py` (16/16 PASS, 2026-12-10)
- [x] On-device cascade confidence — `model.h` exposes tree votes (`votes_out`);
      firmware escalation rule fires as benchmarked (fixed 2026-12-10)
