# 03_Simulation – evidence

## Wokwi project

- Public link: **https://wokwi.com/projects/482526531106418689** ✅
  (replay verified 2026-12-05: `Accuracy on the Edge: 0.320 (N=300) [M]`,
  mean 63.7 µs [I] per `logs/wokwi_replay.log`, full 4×4 confusion matrix.
  2026-12-10 firmware/model re-verified locally (PlatformIO build + Wokwi CLI
  replay 0.320, `logs/wokwi_replay_2026-12-10.log`) — re-upload
  `wokwi_upload/` to the public project before the next demo.)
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
- [x] firmware build proof (PlatformIO, ESP32): SUCCESS — rebuilt 2026-12-10
      (current firmware + votes-patched model): RAM 8.5% (27 848 B / 327 680 B),
      Flash 45.0% (589 369 B / 1 310 720 B) [M], artifacts in `build/`
      (firmware.bin, size_report.txt). Wokwi replay of this ELF:
      `logs/wokwi_replay_2026-12-10.log` — Accuracy 0.320 (N=300) [M], 64.1 µs [I].
- [x] live chain proof: 8 emulated hives -> MQTT -> fog scoring -> REST -> cloud
      (160 msgs, 113 verdicts, 303 stored measurements, 0 errors) — logs in
      `docs/03_milestone3_progress.md`
- [x] MQTT round-trip [M]: 172.8 ms ± 1.6 (100/100) via broker.emqx.io
- [x] REST latency [M]: 69.2 ms ± 13.5 (100/100) to FastAPI
- [x] own-broker ACL proof — `e2e_test.py` phase C (2026-12-10): compose
      Mosquitto (entrypoint-generated passwd + ACL): anonymous rejected,
      edge25 writes `edge/#` but not `fog/verdict`, fog25 writes `fog/verdict` [M]
- [x] own-broker chain + `docker stop mosquitto` variant (WP4 closure,
      2026-12-14) — `logs/wp4_own_broker_2026-12-14.log`: phase 1 nominal
      75/75 msgs (edge25→broker→fog25 subscriber, 0 errors), broker stopped
      8 s and restarted, phase 2 post-restart recovery 75/75 (0 errors) [M]
- [x] broker failure test — `robustness_test.sh`: 75 rows spooled during a
      Cloud-API outage, 75/75 flushed on recovery (0 lost); 10 s broker outage:
      5/5 emulated hives reconnected, 0 errors. Logs in `logs/`
- [x] TLS proof — EMQX Cloud TLS live path + MQTT RTT 169.1 ms (100 reps) [M];
      ACL proof see above (`e2e_test.py` C1–C3)
- [x] Cloud per-apiary UI + Telegram linking — `telegram_e2e_test.py` (stub Bot
      API): **9/9 PASS** 2026-12-14 (create apiary → `/link CODE` poller bind →
      alert dispatch to linked chat → normal telemetry silent → `/unlink`) [M];
      real bot `@SwarmSense_Bot` verified via `getMe` + UI auto-load (token in
      git-ignored `cloud/.env`, never committed). See `docs/06_...md`
- [x] Tailscale Funnel Wokwi→own-Fog — **solved 2026-12-14**
      (`tailscale_funnel_test.sh`, `docs/06_...md` §3): port 443 +
      TLS-terminated + CA pinning + firmware NTP-wait → Wokwi ESP32
      `[com] mqtt connected` to own Mosquitto (`logs/wokwi_funnel_443_connected.log`;
      root cause was the unsynced ESP32 clock failing cert date validation —
      insecure-mode and NTP-wait logs in `logs/wokwi_funnel_*`). Funnel reset
      + broker stopped after the test; restart via the script
- [x] **E2E suite** — `e2e_test.py` (run: `python3 e2e_test.py --quick`):
      **16/16 PASS** 2026-12-10 (Fog unit fixes, live chain + outage spool
      recovery incl. `fog_verdict`, Cloud token 401/200, broker ACL)
- [ ] 3–5 min video of the complete chain

## Security rules (Annex F.2)

- Public broker topics are prefixed `m2i2a/equipe25/...`; no personal data.
- No password in the shared Wokwi project: `config.h` stays out of the repo,
  only `config.example.h` is committed.
