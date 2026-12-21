# SwarmSense

**Edge–Fog–Cloud AIoT system for swarm warning in beehives**

Master 2 I2A — Embedded Systems & IoT (UMBB), student project 2026-2027,
Equipe 25. Theme: precision apiculture. Data: Senger et al., BeeObserver
dataset (Zenodo 10407693), plus a same-schema synthetic fallback
(`04_Donnees/synthetic/`).

An ESP32 node (simulated in Wokwi) computes 8 window features from the hive
sensors and runs a small random forest. A Fog service scores the same
features with the context of the neighbouring hives. A Cloud stores and shows
the data, serves the models, watches for drift and sends Telegram alerts.
The Fog and the Cloud run in one Docker Compose stack.

## Layout

```
project/
├── docker-compose.yml      Fog + Cloud stack: mosquitto, nodered, influxdb, grafana, fog, db, cloud
├── .env.example            settings of the stack → copy to .env (git-ignored)
├── 00_Equipe/              team sheet
├── 03_Simulation/          evidence: test scripts, dated logs/, wokwi_upload/          (README)
├── 04_Donnees/             datasets: real/, synthetic/, prepared*/ and metrics in ia/ (README)
├── 05_Planification/       Gantt source and export
├── architecture/           Edge–Fog–Cloud diagram: make_diagram.py → edge_fog_cloud_architecture.svg
├── cloud/                  FastAPI + PostgreSQL: API, web dashboard, model registry,
│                           drift monitor, Telegram bot                                    (README)
├── deploy/                 deploy.sh, gen-certs.sh, render_config_h.py                   (README)
├── docs/                   project sheet, architecture note, milestone reports, PDF exports
├── edge/wokwi/             ESP32 firmware (PlatformIO + Wokwi), model.h, test_data.h,
│                           config.example.h (public template; config.h is private)
├── fog/                    fog/fog/ inference service · mosquitto/ broker config + ACL ·
│                           nodered/ · grafana/                                             (README)
└── ia/                     data and AI pipeline: prep, train, export, calibrate, benchmark (README)
```

The delivery-only folders of earlier versions of this README (report, code
source, slides, video) do not exist in the repository yet.

## What the chain does

Topics are prefixed with `m2i2a/equipe25` (`TEAM_PREFIX`). Details:
`fog/README.md`.

| Topic | Direction | Payload |
|---|---|---|
| `edge/sensors` | Edge → Fog, dashboards | heartbeat with the last raw sample (display only, never scored) |
| `edge/verdict` | Edge → Fog | one per window: `{ts, key, cls, abnormal, n_trees, escalate, f:[8 features]}` |
| `edge/alerts` | Edge → Fog, dashboards | local alert of the Edge alone (retained) |
| `fog/verdict` | Fog → Edge, dashboards | `{ts, key, edge_cls, escalated, fog_cls, fog_score, fog_class, fog_alert, model}` |
| `fog/status` | Fog → dashboards | retained heartbeat |
| `edge/commande/model` | Fog → Edge | retained parameters (`sample_ms`, vote thresholds) |

Decision rule, fixed by one false-alarm budget of 30 false alarms per hive
per month (`ia/alert_policy.py`, calibrated out of fold on non-test hives):

* **Edge**: `abnormal` = number of the 8 trees that did not vote "normal".
  Local alert when all 8 vote abnormal; `escalate` is true from 4. Every
  window is published and the Fog scores all of them.
* **Fog**: the 8 features exactly as the Edge sent them, plus 3 deviations
  from the other hives; alert when P(swarm window) ≥ 0.8263. The Fog never
  derives features itself.
* The Fog keeps every message in a bounded SQLite spool until the Cloud has
  accepted it, and pulls the newest model from the Cloud registry.

## Quick start

```bash
# 0) Python for the pipeline, the Fog service on the host and the test scripts
pip install -r ia/requirements.txt          # pinned: the joblib pickles are version-sensitive
pip install -r cloud/requirements.txt       # FastAPI stack, started on the host by two tests

# 1) Data + models, in this order (from ia/)
cd ia
python3 prep_dataset.py --zip /path/to/bob_publication_data.zip \
        --include <event subsets> --out ../04_Donnees/prepared_real   # windows.csv is not in git
python3 verify_splits.py --prep ../04_Donnees/prepared_real           # leakage check, must PASS
python3 make_edge_artifacts.py --prep ../04_Donnees/prepared_real --edge ../edge/wokwi
python3 train_fog_model.py --prep ../04_Donnees/prepared_real --out ../fog/fog
python3 alert_budget.py --prep ../04_Donnees/prepared_real
python3 check_f6_consistency.py --prep ../04_Donnees/prepared_real --edge ../edge/wokwi \
        --log ../03_Simulation/logs/wokwi_replay_<date>.log
python3 benchmark_scenarios.py --prep ../04_Donnees/prepared_real --skip-network
cd ..

# 2) Edge firmware (from edge/wokwi/). The build includes config.h (git-ignored):
#    copy config.example.h to config.h, or let deploy/render_config_h.py write it
#    for the deployed broker.
cd edge/wokwi
pio run -e replay        # REPLAY_MODE 1: replays test_data.h, prints the on-device accuracy [M]
pio run -e live          # REPLAY_MODE 0: Wi-Fi + MQTT node with the sensors of diagram.json
cd ../..

# 3) Fog + Cloud stack (from project/)
cp .env.example .env     # first time only
docker compose up -d --build
docker compose logs -f fog cloud
#    Cloud http://localhost:8000 · Grafana http://localhost:3000 · Node-RED http://localhost:1880/ui
#    plain MQTT on 127.0.0.1:1885 (tools on the host); MQTT_TLS_ENABLED=1 adds the TLS listener

# 4) Tests (need Docker; see 03_Simulation/README.md)
python3 03_Simulation/e2e_test.py
python3 03_Simulation/telegram_e2e_test.py
bash 03_Simulation/robustness_test.sh        # against the running local stack
```

Synthetic fallback for a smoke test of the pipeline only (always declared as
synthetic): `python3 ia/synth_data.py --out ../04_Donnees/synthetic --hives 14 --days 30`.

## Deployed server

`bash deploy/deploy.sh` installs the same stack on the server (first run:
secrets, certificates, start; later `--update`). Procedure and requirements:
`deploy/README.md`.

| Service | Public address | Access |
|---|---|---|
| Cloud dashboard + API | http://ssh.alpha.openscaler.net:9484 | login required (admin user/pass in the server `.env`); Fog/scripts keep `X-API-Key` |
| Grafana | http://ssh.alpha.openscaler.net:9131 | view-only, no login |
| Node-RED dashboard | http://ssh.alpha.openscaler.net:9437/ui | open |
| MQTT over TLS | `ssl://ssh.alpha.openscaler.net:9521` | accounts + topic ACL, private CA `deploy/secrets/ca.crt` |

The internal ports 4000 / 4001 / 4002 / 8883 map to those public ports.
Plain MQTT, PostgreSQL and InfluxDB are local-only on the server.

## Where the project stands (2026-12-19)

* Data: 505,696 windows from 55 hives, hive-disjoint splits train / val /
  test 315,307 / 70,112 / 120,277 windows (33 / 11 / 11 hives).
* Edge: RandomForest 8 trees × depth 6, about 70.7 KB as `model.h`. The PC
  forest, the exported C code and the simulated device agree on the 300
  replay windows (accuracy 0.323 each) [M]; 34.2 µs per inference on the
  simulator [I].
* Fog: HistGradientBoosting (depth 3, 8 leaves, 300 iterations) on the 8
  Edge features + 3 peer deviations.
* Detection quality on the 11 held-out test hives is modest: window recall
  0.205 / precision 0.054 for the Edge rule, 0.127 / 0.063 for the Fog. Each
  flags 3 of the 4 swarm episodes, but alerts placed at random at the same
  rate would also "detect" almost every episode, so the episode counts are
  not evidence of skill by themselves (`ia/README.md`).
* Tests recorded 2026-12-19 (`03_Simulation/logs/`; first server runs
  2026-12-18): `e2e_test.py` 29/29
  locally and 22/22 against the deployed server, `telegram_e2e_test.py`
  17/17, `robustness_test.sh` 6/6, `server_tls_test.sh` 6/6 (broker TLS and
  ACL on the deployed server).

## Design in one picture

`architecture/edge_fog_cloud_architecture.svg` shows the implemented
system. Regenerate it with `python3 architecture/make_diagram.py` (from
`project/`). The SVG is written next to the script, whatever the current
directory.

## Honesty rules (spec §9 + Annex F)

Every measurement in the report carries a label: **[M]** measured, **[I]**
indicative (simulator timing), **[E]** estimated by calculation (energy, cost).
The "Limits of the simulation" box is mandatory. Synthetic data is always
declared as such.

* An episode count is only meaningful next to chance: quote the false alarms
  per hive-month and the share of episodes that random alerts would "detect"
  at that rate (`ia/metrics_events.py`, `ia/alert_budget.py`).
* Thresholds are chosen on non-test hives only; test hives are never used
  for selection or calibration (`ia/alert_policy.py`).
* A log is evidence only for the build and the model named in its header,
  and only when every check is PASS. Read the header before quoting a number
  (`03_Simulation/README.md`).
