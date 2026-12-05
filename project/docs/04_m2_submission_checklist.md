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
| Wokwi public link (E8) | upload `edge/wokwi/*` to wokwi.com and paste the link here + in `03_Simulation/README.md` | ⬜ **team action** |
| Initial Gantt (planning) | `05_Planification/gantt_initial.pdf` (+ `gantt.mmd`, `make_gantt.py`) | ✅ ready |
| Fog/Cloud first bricks (E5/E6) | `fog/docker-compose.yml`, `cloud/app.py` | ✅ ready |
| Team info (Annex A fields) | `00_Equipe/README.md` — Team 25, 5 members | ✅ done |

## Team actions before sending

1. **Create the Wokwi project** (ESP32 **DevKitC V4** — diagram part
   `board-esp32-devkit-c-v4`):
   - paste `swarmsense_edge.ino`, `config.h` (copied **from
     `config.example.h`** — public broker, no secrets), `model.h`,
     `test_data.h`, `diagram.json`;
   - Wokwi uses `libraries.txt` for library resolution when the project is
     imported from a git repo — otherwise install manually: DHT sensor library,
     Adafruit Unified Sensor, OneWire, DallasTemperature, HX711, PubSubClient,
     ArduinoJson;
   - set `REPLAY_MODE 1` for the demo run (prints accuracy on the replay set);
   - confirm serial prints `Accuracy on the Edge: ... (N=300) [M]`;
   - publish the project (Share → public link) and paste the link in
     `03_Simulation/README.md`.
2. **Screenshot** the serial monitor (replay output) into `03_Simulation/`.
3. **Check ZIP discipline**: no secrets in `config.h` — only
   `config.example.h` is committed (Annex F.2). The real `config.h` (EMQX
   credentials/TLS CA) must never be uploaded to the public Wokwi project.
4. Subject line for the e-mail:
   `[M2-I2A][SEI][PROJET]-Equipe 25`, instructor in To, all members in Cc.

## Already verified (put these numbers in the message)

- firmware compiles for ESP32 (PlatformIO): RAM 27 848 B / 327 680 B (8.5 %),
  Flash 589 181 B / 1 310 720 B (45.0 %) [M]
- Wokwi replay: `TEST PASSED` — on-device accuracy 0.320 (N=300 balanced),
  mean inference 63.7 µs [I], 4×4 confusion matrix printed [M]
- live chain: emulated hives → MQTT (broker.emqx.io) → fog scoring → REST →
  cloud; 160 msgs / 113 verdicts / 303 stored, 0 errors [M]
- MQTT round trip 172.8 ms ± 1.6 (n = 100) [M]; EMQX Cloud TLS 169.1 ms ± 0.8
  (n = 100) [M]
- real dataset: 505 396 windows, hive-independent split, edge RF acc 0.910 /
  F1m 0.264, fog HGB acc 0.966 / F1m 0.274 [M]
