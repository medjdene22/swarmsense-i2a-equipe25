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
| "this hive deviates from its apiary peers / brood nest is shrinking" | 2 – 5 days | **Fog** | needs multi-hive context and heavier models (LSTM / gradient boosting); must survive internet outages |
| seasonal trend, drift, retraining, model versioning | 10+ days | **Cloud** | heavy training, long history, dashboards; latency-insensitive |

Placement is therefore **not** "where the model fits", but "where the decision deadline is".
Everything that can be decided on a clear signal is kept on the Edge; ambiguity is escalated
upwards (cascaded inference, see §4).

## 2. Topology and data flows

```
EDGE (ESP32, Wokwi)                 FOG (Docker: mosquitto + node-red + python)      CLOUD (VM / free tier)
─────────────────────               ─────────────────────────────────────────        ──────────────────────
sensors → taskAcq → queue           MQTT broker (ACL, TLS)                           FastAPI REST
          taskInfer (TinyML tree)   inference service (LSTM/GBM, peer-relative)      SQLite/InfluxDB storage
          taskCom  (MQTT)    ──MQTT──▶  aggregates, nuisance mask                ──HTTPS REST──▶
alerts (retained, explainable) ──▶  alert engine → Telegram/SMS bridge              training / retraining
ambiguous window (escalate)  ──▶                                                ──pull model vN+1──▶ Fog
config / thresholds (OTA-sim) ◀──  retained message …/edge/commande/model      ◀──drift + criterion──
```

### Topics (hierarchical, prefix per team — Annex F.2)

| Topic | Dir | Payload | QoS | Justification |
|---|---|---|---|---|
| `m2i2a/equipeXX/edge/sensors` | E→F | JSON sample batch (ts, t_i_1..5, t_o, h, p, weight) | 1 | telemetry must not be silently lost, duplicates tolerable |
| `m2i2a/equipeXX/edge/alerts` | E→F | retained alert + explanation string | 2 | critical, exactly-once; retained so late subscribers (bridge) still see it |
| `m2i2a/equipeXX/edge/escalate` | E→F | ambiguous window (feature vector) | 1 | rare, small |
| `m2i2a/equipeXX/fog/verdict` | F→E | fused verdict / updated threshold | 0 | periodic, superseded by next |
| `m2i2a/equipeXX/edge/commande/model` | F→E | retained model params (OTA-sim) | 1 | retained = applied at (re)connect |
| `m2i2a/equipeXX/cloud/aggregate` | F→C | minute aggregates | bridged to REST | Cloud is REST-facing (FastAPI) |

Fog → Cloud link is **HTTPS REST** (`POST /api/measurements`, `GET /api/model/latest`) —
the spec requires both an MQTT and an HTTP/REST interface (E5).

## 3. Security (E5)

- **Demo path (Annex F.4 option A/B):** public broker `broker.emqx.io` with team-prefixed
  topics, no personal data. For the graded security proof we run our own **Mosquitto** with
  `allow_anonymous false`, `password_file`, `acl_file` (option C/E) — files are in
  `fog/mosquitto/config/`; screenshots and `mosquitto_sub -v` logs are kept in
  `03_Simulation/`.
- TLS: `WiFiClientSecure` + CA certificate on the Edge (option B), or tunnel to our own
  broker (option C). `setInsecure()` is used only as a declared fallback for tests.
- No password ever appears in the shared Wokwi project: `edge/config.h` is git-ignored,
  `config.example.h` is committed.

## 4. AI placement and cascaded inference

| Layer | Model | Features | Compression |
|---|---|---|---|
| Edge | small decision tree (scikit-learn → `micromlgen`/`emlearn` → `model.h`) | 60 s window stats: weight slope & step, centre-margin gradient, gradient variance, hour-of-day | depth ≤ 8, ~1–4 KB C array |
| Fog | gradient boosting or 1-layer LSTM | multi-hive peer-relative scores, 6 h history, weather context | ONNX / joblib |
| Cloud | retraining + model registry + drift detector | full dataset | — |

**Cascade rule (dynamic offloading):** the Edge tree outputs a class + confidence.
Clear cases (confidence ≥ θ, e.g. class normal or confident imminent) are decided locally;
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
- [ ] Full Senger replay — data download in progress (see `04_Donnees/README.md`)
