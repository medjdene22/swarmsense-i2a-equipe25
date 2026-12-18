# Handoff — what is done, what is left (written 2026-12-18, end of session)

Branch `m3-hardening` (two commits on top of `main`, nothing pushed).

## 1. Still to do, in order

1. **Regenerate the M3 PDF:**
   `python3 docs/make_pdf.py docs/milestone3_submission.pdf docs/00_project_sheet.md docs/01_milestone2_architecture.md docs/03_milestone3_progress.md docs/06_cloud_telegram_and_tailscale.md --svg architecture/edge_fog_cloud_architecture.svg`
   Check that lists render as lists (the run-in bullet fix in `make_pdf.py` was
   not tested on a real output). `architecture/preview.png` is stale
   (1 December): regenerate it or delete it.
2. **Review the READMEs and the diagram.** `README.md`,
   `03_Simulation/README.md`, `cloud/README.md`, `ia/README.md` and
   `architecture/make_diagram.py` (+ the SVG) were rewritten by a helper agent
   and committed as a second commit without a line-by-line review. Check every
   number against `docs/03_milestone3_progress.md`.
3. **ESP32 live proof against the server — not run.** This is the one M3
   evidence still missing: the simulated ESP32 publishing to the deployed
   broker. The private firmware config still points at an old broker. Steps:
   read `MOSQUITTO_EDGE_PASSWORD` from `/opt/swarmsense/.env` on the server, then
   `MOSQUITTO_EDGE_PASSWORD=… python3 deploy/render_config_h.py --host ssh.alpha.openscaler.net --port 9521 --ca deploy/secrets/ca.crt`
   and `bash 03_Simulation/esp32_live_capture.sh` (builds the `live` firmware,
   runs it in Wokwi for 180 s, records the serial monitor and the broker
   traffic) → `03_Simulation/logs/esp32_live_2026-12-18.log`. The script has
   never been executed; expect to debug it once. Then fill the row in
   `docs/03` §5.
4. **Outage test against the server — not run.** The first attempt
   (`robustness_test.sh --remote`) failed before stopping anything: the SSH
   target was not loaded in the main shell and the remote `docker compose`
   arguments were not quoted. Both are now fixed in the script, but the fix is
   untested. Run it, then fill the row in `docs/03` §5. The TLS test now
   checks the stack's own plain port (1885) by default; re-run
   `server_tls_test.sh` so its log shows 1885 instead of 1883.
5. **Refresh the local end-to-end log.** `logs/e2e_2026-12-18.log` (28/28) was
   produced before two later test-only changes (the local Fog now works on a
   temporary copy of the model; the trained model is republished at the end).
   Re-run `python3 03_Simulation/e2e_test.py`, expect 29/29, and update the
   count in `docs/03` §5 and `docs/07`.
6. **Wokwi public project:** `bash 03_Simulation/sync_wokwi_upload.sh`, then
   re-upload `03_Simulation/wokwi_upload/` (no password in it). The local Wokwi
   CLI replay of the current firmware prints `Accuracy on the Edge: 0.323
   (N=300)`. `wokwi_upload/model.h` and `03_Simulation/build/` still hold the
   10 December build until the sync runs.
7. **Optional refresh of three logs.** `wokwi_replay_`, `f6_consistency_` and
   `verify_splits_` logs were written before the last export of `model.h`; the
   file is byte-identical (same SHA-256 before and after), so the evidence
   stands, but re-running makes the dates consistent.
8. **Decide on the public broker name.** `broker.emqx.io` (the free public
   broker, not a private host) still appears in `edge/wokwi/config.example.h`,
   in the M2 documents and in old logs.
9. **Screenshots:** none were taken; `03_Simulation/screenshots/` is empty.
10. **Merge and push** `m3-hardening` when the team agrees.
11. Out of scope for this pass, still owed for the final delivery: WP7 report,
    slides, video, Gantt, contribution table, state of the art.

## 2. Left running — decide what to keep

* **Server:** the new stack (compose project `swarmsense-m3`, `/opt/swarmsense`)
  is up: dashboard `http://ssh.alpha.openscaler.net:9484`, Grafana `:9131`,
  Node-RED dashboard `:9437/ui`, MQTT over TLS `:9521`. The **old** stack
  (`/root/iot/SwarmSense`, compose project `swarmsense`, 3 containers) is still
  running and was not touched; stop it with
  `cd /root/iot/SwarmSense && docker compose down` when nothing else uses it.
* **Server registry:** `v2`, `v3`, `v4` are copies of the trained model with a
  test marker, left by the end-to-end test; `v1` and `v5` are the trained model
  and the Fog runs `v5`. Harmless. For a clean list:
  `docker compose -p swarmsense-m3 down -v`, delete
  `cloud/models/model_fog-*.joblib` in `/opt/swarmsense`, `up -d` (this erases
  the stored measurements).
* **Laptop:** the local stack is still up — `docker compose down` in `project/`
  (`-v` also erases its volumes). The local `.env` has the Telegram token
  emptied, so only the server polls the real bot.
* **SSH target:** `deploy/target.env` (git-ignored) holds `SSH_TARGET` and
  `SSH_PORT` for the deploy and test scripts.

## 3. Known limits to state in the report

* The detector is weak: at the deployed operating point about 5 % of alerts
  are true (`docs/03` §4). Do not present accuracy (0.95) as detection quality.
* `robustness_test.sh --remote` and `esp32_live_capture.sh` are untested.
* Training compares a hive with other windows of the same wall-clock hour; the
  live Fog compares with other hives seen in the last 30 minutes.
* The M2 documents (`docs/02`, `docs/04`) still carry older counts and
  numbers; they were left as historical records.
* The emulator replays real windows through the real Edge forest but does not
  compute features from sensors; only the Wokwi node does.
