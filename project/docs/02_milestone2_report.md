# Milestone 2 — Edge/Fog/Cloud architecture & first simulated prototype

**Team:** Equipe 25 · **Theme:** SwarmSense — early swarm warning & colony-state
monitoring · **Due:** Sunday 6 December 2026

## 1. What this milestone delivers

| Spec item | Deliverable | Where |
|---|---|---|
| E4 | Edge–Fog–Cloud architecture diagram + placement justification | `docs/01_milestone2_architecture.md`, `architecture/edge_fog_cloud_architecture.svg` |
| E2 | Firmware with 3 FreeRTOS tasks (acq / infer / com), 2 queues, `esp_timer` tick, justified priorities & periods | `edge/wokwi/swarmsense_edge.ino` |
| E3 | ≥3 sensors (5×DS18B20, DHT22, HX711), preprocessing, timestamped JSON | same sketch + `taskAcq` |
| E5 (start) | MQTT over a real broker, hierarchical team topics, retained alerts, ACL/TLS config for our own Mosquitto | `edge/wokwi/config.example.h`, `fog/mosquitto/config/` |
| E7 (start) | TinyML decision tree exported to C (`model.h`), replay harness with on-device accuracy | `edge/wokwi/model.h`, `test_data.h`, `ia/make_edge_artifacts.py` |
| E8 | Reproducible Wokwi simulation (public link after upload) + Python emulation for load tests | `edge/wokwi/diagram.json` |
| E6 (start) | Fog SQLite spool + Cloud SQLite + FastAPI skeleton | `fog/fog/service.py`, `cloud/app.py` |

## 2. The application idea (one paragraph)

Beekeepers lose colonies to swarming (the queen leaves with up to a third of the
bees) and to slow collapse; inspections are weekly at best, so events are missed
or dated imprecisely. SwarmSense turns a low-cost hive sensor kit (5 internal
temperature probes, outside climate, weight) into a three-layer warning system:
a TinyML tree on the ESP32 catches clear events in seconds, a gateway fuses all
hives of the apiary to spot *relative* anomalies days ahead, and the cloud
retrains and monitors drift. It is validated on the largest public dataset of
its kind (Senger et al., 78 colonies, Germany, 2019–2022).

## 3. First measurements (simulation)

### 3.1 Prototype validation in Wokwi (2026-12-05) — [M]

| Metric | Value | Label |
|---|---|---|
| Firmware build (ESP32, TLS) | RAM 8.5 % (27 848 B), Flash 45.0 % (589 369 B, rebuilt 2026-12-10) | [M] |
| Serial / replay proof | `TEST PASSED`, `logs/wokwi_replay.log` | [M] |
| On-device accuracy, balanced replay set | **0.320** (N = 300) | [M] |
| Mean inference time (simulated ESP32) | 63.7 µs | [I] |
| Deployed `model.h` (RF 8×depth6) | 72.9 KB (72 945 B incl. tree-vote output added 2026-12-10) | [M] |
| Live path | WiFi → TLS (CA pinned) → `[com] mqtt connected` | [M] |

The on-device 4×4 confusion matrix is printed by the sketch in REPLAY_MODE.
Accuracy on a balanced set is low because swarm classes are genuinely hard
(0.8 % of real windows); macro-F1 is the honest metric (see 3.2).

### 3.2 Real dataset replay (Senger et al., Zenodo 10407693)

Acquired 2026-12-04 through the Kaggle mirror (Zenodo blocked our egress; route
documented in `docs/05_data_acquisition.md`). 60-min windows, 30-min hop,
split **by hive** (no row-level leakage), nuisance mask ±2 h:

| Metric | Value | Label |
|---|---|---|
| Windows prepared | 505 696 | [M] |
| Labels (normal / pre / imminent / post) | 501 621 / 2 769 / 649 / 657 | [M] |
| Splits (train / val / test) | 315 307 / 70 112 / 120 277, disjoint hives | [M] |
| Edge RF (8×depth6), test hives | acc 0.910, F1_macro 0.264 | [M] |
| Fog HGB (+ peer-relative features), test hives | acc 0.971, F1_macro 0.268 | [M] |
| Leave-one-hive-out vs row split | 0.816 vs 0.850 acc (**−3.4 pts leakage gap**) | [M] |
| Compression sweep | DT4 1.7 KB @0.243 → RF16×8 357 KB @0.261 | [M] |

### 3.3 Placement comparison on real data (test hives, 11 hives / 120 277 windows)

| Scenario | Accuracy | Macro-F1 | Local decisions | Uplink B/min/hive |
|---|---|---|---|---|
| S1 all-Cloud (HGB, 44 hives) | 0.965 | 0.271 | 0 % | 138 |
| S2 Fog (HGB, 33 hives) | 0.971 | 0.268 | 0 % | 138 |
| S3 Edge (RF 8×depth6) | 0.910 | 0.264 | 100 % | 0 |
| S4 cascade (edge → fog) | 0.969 | 0.268 | 92.4 % | 9 |

*(Regenerated 2026-12-10 with pinned sklearn 1.10 — the 2026-12-05 run read
S2 0.966/0.274, S4 0.966/0.275; differences are version noise, not method changes.)*

On quality the placements are **statistically tied** (macro-F1 0.264–0.271):
the Cloud's extra data buys nothing measurable, so placement is decided by
latency/energy/bandwidth — where the cascade keeps Fog-level quality while
deciding 92.4 % of windows on-node at ~9 B/min/hive (15× less uplink than
S1/S2). Under the exported-C decision rule the Edge scores 0.883/0.254 and
S4 0.974/0.271 (cascade still matches/beats every single placement).

Note: "normal" dominates (99 %), so accuracy alone is misleading; macro-F1 is
reported for every model. Splits are by hive, verified programmatically
(**19/19 leakage checks PASS**, `ia/verify_splits.py`).

## 4. How to run the prototype (E8)

1. **Edge (Wokwi):** [https://wokwi.com/projects/482526531106418689](https://wokwi.com/projects/482526531106418689)
   (ESP32 DevKitC V4; sources in `03_Simulation/wokwi_upload/`). `REPLAY_MODE 1` replays
   `test_data.h` and prints the on-device accuracy [M]; set `0` for live MQTT
   telemetry to `broker.emqx.io` under `m2i2a/equipe25/edge/#`.
2. **Fog:** `cd fog && docker compose up --build` — starts Mosquitto (auth+ACL,
   passwords generated at start from `MOSQUITTO_*_PASSWORD`), Node-RED
   dashboard, inference/spool service, InfluxDB + Grafana. Set `CLOUD_API_TOKEN`
   (Cloud + Fog) to require the ingest token.
3. **Cloud:** `cd cloud && uvicorn app:app --port 8000` — receives
   `POST /api/measurements`, serves `GET /api/model/latest`.
4. **Verify:** `python3 03_Simulation/e2e_test.py --quick` — 16/16 PASS (2026-12-10):
   Fog unit fixes, live emu→Fog→Cloud chain with outage spool recovery, Cloud
   token auth, and own-broker ACL enforcement.
5. **Evidence:** `mosquitto_sub -v -t "m2i2a/equipe25/#"`, `docker compose logs`,
   Wokwi serial monitor screenshots → `03_Simulation/`.

## 5. Risks / open points

- ~~Zenodo download blocked (403)~~ → **resolved 2026-12-04** via the Kaggle
  mirror; the real dataset is prepared and shipped in `04_Donnees/`
  (route + schema findings in `docs/05_data_acquisition.md`).
- QoS: the topic policy is designed at QoS 1/2, but PubSubClient only publishes
  at QoS 0 — as shipped (declared limitation, not hidden): alerts are retained,
  telemetry is periodic/self-superseding, and the Fog spool gives at-least-once
  Fog→Cloud delivery independently of broker QoS. See `docs/01_...md` §2 note.
- S1/S2/S3 placement comparison: **done on real data** — all placements tie on
  quality (macro-F1 0.264–0.271); S4 keeps Fog-level quality with 92.4 % local
  decisions at 9 B/min/hive. Network/energy/cost measurements preserved in
  `04_Donnees/ia/metrics_scenarios.json`.
- ~~Firmware confidence hard-coded to 1.0 (escalation never fires)~~ → **FIXED
  2026-12-10:** `model.h` now exposes per-tree votes (`votes_out`, patched in by
  `ia/make_edge_artifacts.py`); firmware confidence = winning-vote share, so the
  escalation rule (`cls!=0 && conf<0.8` → Fog) fires as benchmarked (7.6 %).

## 6. Next (Milestone 3, due 20 Dec)

1. ~~Real Senger data through the pipeline; leave-one-hive-out study.~~ ✅ done
   (505 696 windows; LOHO gap −3.4 pts; 19/19 leakage checks PASS).
2. ~~Fog LSTM/GBM + peer-relative anomaly detection.~~ ✅ done (HGB, F1_macro
   0.268 on test hives, regenerated 2026-12-10).
3. ~~S1/S2/S3 (+ cascade) comparison table~~ ✅ done on real data: placements
   tie on quality; S4 = Fog-level quality at 9 B/min/hive; latency ≥100 reps,
   bytes/min, RAM/Flash, energy [E], cost [E] all recorded.
4. Own-broker ACL evidence ✅ (`e2e_test.py` phase C, 2026-12-10: anonymous
   rejected, edge25/fog25 ACL split enforced; TLS proof via EMQX Cloud stands).
   Remaining: the `docker stop mosquitto` variant on the team PC.
5. Node-RED dashboard wiring ✅ fixed + flow mounted/generated by compose,
   Grafana/InfluxDB provisioned in compose (stack verification: see
   `docs/03_milestone3_progress.md` §12).
