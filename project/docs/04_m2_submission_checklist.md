# Milestone 2 submission checklist — due Sunday 6 December 2026

## What to send

The instructor's Milestone 2 = *Edge/Fog/Cloud architecture and first simulated
prototype*. Prepare one PDF + the project links (confirm the preferred format
by e-mail if unsure):

| Item | File | Status |
|---|---|---|
| Architecture + placement justification (E4) | `docs/milestone2_submission.pdf` (project sheet + architecture doc + milestone report + diagram) | ✅ ready (regenerated with Team 25) |
| Architecture diagram (standalone) | `architecture/edge_fog_cloud_architecture.svg` | ✅ ready |
| First prototype: ESP32 firmware (E2/E3) | `edge/wokwi/` — compiles clean; Wokwi replay `TEST PASSED` [M] | ✅ ready |
| Wokwi public link (E8) | **https://wokwi.com/projects/482526531106418689** — replay `TEST PASSED` [M] | ✅ done |
| Public code repository | **https://github.com/medjdene22/swarmsense-i2a-equipe25** (public, branch `main`) | ✅ done |
| Initial Gantt (planning) | `05_Planification/gantt_initial.pdf` (+ `gantt.mmd`, `make_gantt.py`) | ✅ ready |
| Fog/Cloud first bricks (E5/E6) | `fog/docker-compose.yml`, `cloud/app.py` | ✅ ready |
| Team info (Annex A fields) | `00_Equipe/README.md` — Team 25, 5 members | ✅ done |

## Team actions before sending

1. ~~Create the Wokwi project~~ ✅ done — public link:
   **https://wokwi.com/projects/482526531106418689**
   (ESP32 DevKitC V4, `REPLAY_MODE 1`, serial replay verified).
2. **Screenshot** the serial monitor (replay output) into `03_Simulation/`.
   (Log evidence already exists: `03_Simulation/logs/wokwi_replay.log` —
   `TEST PASSED`, 0.320 @ N=300.)
3. ~~ZIP discipline~~ ✅ verified: the public project uses the secret-free
   `config.h` from `03_Simulation/wokwi_upload/`; the real `config.h` (EMQX
   credentials/TLS CA) is git-ignored and never published.
4. Subject line for the e-mail:
   `[M2-I2A][SEI][PROJET]-Equipe 25`, instructor in To, all members in Cc.

## Already verified (put these numbers in the message)

- firmware compiles for ESP32 (PlatformIO): RAM 27 848 B / 327 680 B (8.5 %),
  Flash 589 369 B / 1 310 720 B (45.0 %) [M] *(rebuilt 2026-12-10)*
- Wokwi replay: `TEST PASSED` — on-device accuracy 0.320 (N=300 balanced),
  mean inference 63.7 µs [I], 4×4 confusion matrix printed [M]
- live chain: emulated hives → MQTT (broker.emqx.io) → fog scoring → REST →
  cloud; 160 msgs / 113 verdicts / 303 stored, 0 errors [M]
- MQTT round trip 172.8 ms ± 1.6 (n = 100) [M]; EMQX Cloud TLS 169.1 ms ± 0.8
  (n = 100) [M]
- real dataset: 505 696 windows, hive-independent split (19/19 checks PASS),
  edge RF acc 0.910 / F1m 0.264, fog HGB acc 0.971 / F1m 0.268, S4 cascade
  matches Fog quality at 9 B/min/hive (0.969 / 0.268) [M]
  *(regenerated 2026-12-10 with pinned sklearn 1.10; originally 0.966/0.274
  and S4 0.966/0.275 — version noise)*
- E2E suite (2026-12-10): `03_Simulation/e2e_test.py` 16/16 PASS — Fog unit
  fixes, live chain + outage recovery, Cloud token auth, Mosquitto ACL [M]
