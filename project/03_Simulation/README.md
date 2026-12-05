# 03_Simulation – evidence

## Wokwi project

- Public link: **https://wokwi.com/projects/482526531106418689** ✅
  (replay verified 2026-12-05: `Accuracy on the Edge: 0.320 (N=300) [M]`,
  mean 65.2 µs [I], full 4×4 confusion matrix)
- Public code repository: **https://github.com/medjdene22/swarmsense-i2a-equipe25**
- **Ready-to-upload folder: `03_Simulation/wokwi_upload/`** — contains
  `diagram.json`, `swarmsense_edge.ino`, `config.h` (public option A, **no
  secrets**), `model.h`, `test_data.h`, `libraries.txt`.
  Do **not** upload `edge/wokwi/config.h` (real EMQX credentials/TLS CA).

## What the jury can reproduce

1. **REPLAY_MODE = 1** → serial monitor prints on-device accuracy [M],
   mean inference time [I] and the 4×4 confusion matrix over the replayed
   Senger (or declared synthetic) test windows.
2. **REPLAY_MODE = 0** → node joins Wokwi-GUEST, publishes JSON telemetry to
   `m2i2a/equipe25/edge/sensors`; alerts (retained) on `.../edge/alerts`;
   ambiguous windows on `.../edge/escalate`.
3. **Fog/Cloud chain** → `mosquitto_sub -v -t "m2i2a/equipe25/#"` shows the
   traffic; `docker compose logs` shows buffering + REST forwarding;
   `curl localhost:8000/api/stats` shows stored data.

## Evidence checklist (fill during Milestone 3)

- [x] serial monitor proof (REPLAY_MODE replay accuracy) — Wokwi CLI run
      2026-12-05, `logs/wokwi_replay.log`: `=== SwarmSense edge node ===`,
      `Accuracy on the Edge: 0.320 (N=300) [M]`, mean 63.7 us [I], 4x4
      confusion matrix, `TEST PASSED` (exit 0). Root cause fixed: diagram
      board part was `board-esp32-devkit-v4` (does not exist) → corrected to
      `board-esp32-devkit-c-v4`, so TX/RX actually attach to UART0.
- [x] live-path serial (REPLAY_MODE = 0) — `logs/wokwi_live.log`:
      `=== SwarmSense edge node ===`, `[wifi] connected, ip=10.13.37.2`,
      `[mqtt] TLS enabled, CA pinned`, `[com] mqtt connected`. (Telemetry
      JSON is published to MQTT, not printed to Serial; `[infer]` needs 60
      samples ≈ 15 min at the calm 15 s period.)
- [x] firmware build proof (PlatformIO, ESP32): SUCCESS — rebuilt 2026-12-05
      RAM 8.5% (27 848 B / 327 680 B), Flash 45.0% (589 181 B / 1 310 720 B)
      [M], artifacts in `build/` (firmware.bin/.elf, size_report.txt)
- [x] live chain proof: 8 emulated hives -> MQTT -> fog scoring -> REST -> cloud
      (160 msgs, 113 verdicts, 303 stored measurements, 0 errors) — logs in
      `docs/03_milestone3_progress.md`
- [x] MQTT round-trip [M]: 172.8 ms ± 1.6 (100/100) via broker.emqx.io
- [x] REST latency [M]: 69.2 ms ± 13.5 (100/100) to FastAPI
- [ ] `mosquitto_sub -v` log (own broker, Docker)
- [x] broker failure test — `robustness_test.sh`: 75 rows spooled during a
      Cloud-API outage, 75/75 flushed on recovery (0 lost); 10 s broker outage:
      5/5 emulated hives reconnected, 0 errors. Logs in `logs/`
- [ ] TLS/ACL proof (mosquitto logs, failed unauthorized publish)
- [ ] 3–5 min video of the complete chain

## Security rules (Annex F.2)

- Public broker topics are prefixed `m2i2a/equipe25/...`; no personal data.
- No password in the shared Wokwi project: `config.h` stays out of the repo,
  only `config.example.h` is committed.
