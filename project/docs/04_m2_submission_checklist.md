# Milestone 2 submission checklist — due Sunday 6 December 2026

## What to send

The instructor's Milestone 2 = *Edge/Fog/Cloud architecture and first simulated
prototype*. Prepare one PDF + the project links (per the instructor's preferred
format — confirm by e-mail if unsure):

| Item | File | Status |
|---|---|---|
| Architecture + placement justification (E4) | `docs/milestone2_submission.pdf` (project sheet + architecture doc + milestone report + diagram) | ✅ ready |
| Architecture diagram (standalone) | `architecture/edge_fog_cloud_architecture.svg` | ✅ ready |
| First prototype: ESP32 firmware (E2/E3) | `edge/wokwi/` — compiles clean for ESP32: RAM 8.4 %, Flash 30.1 % [M] | ✅ ready |
| Wokwi public link (E8) | upload `edge/wokwi/*` to wokwi.com and paste the link | ⬜ **team action** |
| Initial Gantt (planning) | `05_Planification/gantt_initial.pdf` (+ `gantt.mmd`, `make_gantt.py`) | ✅ ready |
| Fog/Cloud first bricks (E5/E6) | `fog/docker-compose.yml`, `cloud/app.py` | ✅ ready |
| Team info (Annex A fields) | `00_Equipe/README.md` | ⬜ **fill names/IDs** |

## Team actions before sending

1. **Fill in** team number, member names/IDs in `00_Equipe/README.md` and on
   the PDF cover.
2. **Create the Wokwi project** (ESP32 DevKit v4):
   - paste `swarmsense_edge.ino`, `config.h` (from `config.example.h`),
     `model.h`, `test_data.h`;
   - Wokwi uses `libraries.txt` for library resolution when the project is
     imported from a git repo — otherwise install manually: DHT sensor library,
     Adafruit Unified Sensor, OneWire, DallasTemperature, HX711, PubSubClient,
     ArduinoJson;
   - set `REPLAY_MODE 1` for the demo run (prints accuracy on the replay set);
   - publish the project (Share → public link).
3. **Check the ZIP discipline now**: no secrets in `config.h` (only
   `config.example.h` is committed — Annex F.2).
4. Subject line for the e-mail (when the instructor asks for it):
   `[M2-I2A][SEI][PROJET]-Equipe XX`, instructor in To, all members in Cc.

## Already verified (put these numbers in the message)

- firmware compiles for ESP32 (PlatformIO): RAM 27 448 B / 327 680 B [M],
  Flash 393 985 B / 1 310 720 B [M]
- live chain: emulated hives → MQTT (broker.emqx.io) → fog scoring → REST →
  cloud; 160 msgs / 113 verdicts / 303 stored, 0 errors [M]
- MQTT round trip 172.8 ms ± 1.6 (n = 100) [M]
