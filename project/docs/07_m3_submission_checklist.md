# Milestone 3 (J3) submission checklist — due Sunday 20 December 2026

J3 = WP4 (communication / broker / security) + WP5 (storage / dashboard) +
WP6 (AI pipeline). Evidence was produced on 2026-12-18 and re-run on
2026-12-19 (local suite and server tests; the server was unreachable that
morning and back by midday); logs are in `project/03_Simulation/logs/`
with their dates in their names.

## What to send

| Item | File | Status |
|---|---|---|
| M3 PDF (project sheet + architecture + M3 progress + Cloud/Telegram + diagram) | `docs/milestone3_submission.pdf` | regenerated 2026-12-19 |
| Architecture diagram (standalone) | `architecture/edge_fog_cloud_architecture.svg` | regenerated 2026-12-19 |
| Public code repository | https://github.com/medjdene22/swarmsense-i2a-equipe25 | work on branch `m3-hardening`, not pushed — merge and push before sending |
| Wokwi public project | https://wokwi.com/projects/482526531106418689 | re-upload `03_Simulation/wokwi_upload/` (no password in it) |

## Live system

| Endpoint | Address |
|---|---|
| Cloud dashboard + API | http://ssh.alpha.openscaler.net:9484 |
| Grafana | http://ssh.alpha.openscaler.net:9131 |
| Node-RED dashboard | http://ssh.alpha.openscaler.net:9437/ui |
| MQTT over TLS (accounts, private CA) | `ssh.alpha.openscaler.net:9521` |

## Evidence (all [M]; local suite 2026-12-19, server runs 2026-12-18)

- **WP4** broker and security: own Mosquitto with accounts, topic ACL and TLS
  (private CA). From the Internet: `server_tls_test.sh` 6/6 — TLS 1.3 verified
  against the pinned CA, anonymous refused, `edge25` cannot publish `fog/#`,
  plain MQTT port 1885 closed (`logs/server_tls_2026-12-19.log`). Locally
  `broker_acl_test.py` 4/4.
- **WP5** storage and dashboards: Cloud on PostgreSQL with a web dashboard;
  Fog SQLite spool proven with the Cloud stopped (`logs/e2e_2026-12-19.log` B3:
  541 rows spooled and all delivered; `logs/robustness_2026-12-18.log`: 403 /
  403); Node-RED, Grafana and InfluxDB running in the deployed stack.
- **WP6** AI pipeline: 505 696 real windows, hive-disjoint splits (18/18
  checks); Edge forest and Fog model retrained; thresholds set by one
  false-alarm budget (`ia/alert_policy.py`); S1–S4 benchmark with
  episode-level metrics (`04_Donnees/ia/metrics_scenarios.json`); Annex F.6
  consistency PASS (PC = C = device, 0.323 on the 300 replay windows).
- **Robustness:** broker stopped 12 s mid-run on the compose stack: 6 nodes
  reconnected alone, 249 windows published, 182 publishes refused, the Fog
  scored 179/179 afterwards.
- **Model update:** publish `v2` → the Fog pulls and hot-reloads it (log line
  `model reloaded from cloud`).
- **Telegram:** `telegram_e2e_test.py` 17/17 (stub Bot API).
- **Test suites:** `e2e_test.py` 29/29 locally (2026-12-19) and 22/22 against
  the deployed server over TLS (`logs/e2e_server_2026-12-18.log`: 359 windows
  emulated, 359 Fog verdicts, 359 stored; model update proven).
- **Remote outage test (2026-12-19):** `robustness_test.sh --remote` 6/6 —
  Cloud stopped: 403 rows spooled, all delivered; broker stopped 12 s:
  251 windows published, 180 refused, 6 nodes reconnected; Fog 179/179
  after (`logs/robustness_server_2026-12-19.log`).
- **ESP32 live capture (2026-12-19):** the Wokwi node connected over TLS
  to the deployed broker, applied retained OTA parameters (`sample_ms=100`),
  published `edge/sensors`, computed its first 60-sample verdict on the
  node and received the Fog's verdict on the same window **379 ms later**
  [M] (`logs/esp32_live_2026-12-19.log`). The verdict takes minutes of
  wall-clock in simulation (60 samples at simulated sensor pacing, inside
  Wokwi's 5-minute free session cap after the pacing changes).
  Dashboard screenshot taken 2026-12-19 (`03_Simulation/screenshots/`).
  See `docs/TODO_m3_handoff.md`.

## Read before sending

- `docs/03_milestone3_progress.md` §4 states the model quality plainly: about
  5 % of alerts are true at the deployed operating point; do not present the
  accuracy figure (0.95) as detection quality.
- `docs/07` file names and counts must match the logs in the folder.

## Team actions before sending

1. Review branch `m3-hardening`, merge, push.
2. Re-upload `03_Simulation/wokwi_upload/` to the public Wokwi project; the
   replay prints `Accuracy on the Edge: 0.323 (N=300)`.
3. Send with the subject used for M2; keep this checklist and the logs in the
   repository as evidence.
