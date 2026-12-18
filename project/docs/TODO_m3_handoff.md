# Handoff — what is done, what is left (written 2026-12-18, end of session)

Branch `m3-hardening` (nothing pushed). This file lists what still has to be
done before the M3 submission (Sunday 20 December 2026) and what was left
running.

## 1. Still to do

1. **Review and commit the READMEs and the diagram.** A helper agent was
   rewriting these files when the session ended; they are not part of the last
   commit and have not been reviewed:
   `README.md`, `03_Simulation/README.md`, `cloud/README.md`, `ia/README.md`,
   `architecture/make_diagram.py` and `architecture/edge_fog_cloud_architecture.svg`.
   Check every number against `docs/03_milestone3_progress.md`.
2. **Regenerate the M3 PDF** once the diagram is final:
   `python3 docs/make_pdf.py docs/milestone3_submission.pdf docs/00_project_sheet.md docs/01_milestone2_architecture.md docs/03_milestone3_progress.md docs/06_cloud_telegram_and_tailscale.md --svg architecture/edge_fog_cloud_architecture.svg`
   and check that lists render as lists (the run-in bullet fix in `make_pdf.py`
   was not tested on a real output). `architecture/preview.png` is stale
   (1 December): regenerate it or delete it.
3. **Refresh the local end-to-end log.** `03_Simulation/logs/e2e_2026-12-18.log`
   (28/28) was produced before two later test-only changes (the local Fog now
   uses a temporary copy of the model; the trained model is republished at the
   end; the emulator waits for late verdicts). Re-run
   `python3 03_Simulation/e2e_test.py` and expect 29/29; update the count in
   `docs/03` §5 and `docs/07` if it differs.
4. **Outage test against the server — not run** (interrupted):
   `bash 03_Simulation/robustness_test.sh --remote`. It stops the Cloud and
   the broker on the deployed server for about 15 s each while the emulator
   publishes. The `--remote` mode has never been executed; only the local mode
   was (6/6). Fill the result into `docs/03` §5.
5. **ESP32 live proof against the server — not run.** The private firmware
   config still points at an old broker. Steps:
   read `MOSQUITTO_EDGE_PASSWORD` from `/opt/swarmsense/.env` on the server,
   `MOSQUITTO_EDGE_PASSWORD=… python3 deploy/render_config_h.py --host ssh.alpha.openscaler.net --port 9521 --ca deploy/secrets/ca.crt`,
   then `bash 03_Simulation/esp32_live_capture.sh` (builds the `live` firmware,
   runs it in Wokwi for 180 s, records the serial monitor and the broker
   traffic) → `03_Simulation/logs/esp32_live_2026-12-18.log`. This is the only
   missing M3 evidence: the simulated ESP32 publishing to the deployed broker.
   `esp32_live_capture.sh` has not been executed yet.
6. **Wokwi public project:** `bash 03_Simulation/sync_wokwi_upload.sh`, then
   re-upload `03_Simulation/wokwi_upload/` (contains no password). The local
   Wokwi CLI replay of the current firmware prints `Accuracy on the Edge: 0.323
   (N=300)`.
7. **Screenshots:** none were taken (the browser check was dropped). The folder
   `03_Simulation/screenshots/` is empty.
8. **Merge and push** `m3-hardening` when the team agrees. GitHub `main` and
   the history are untouched.
9. Out of scope for this pass, still owed for the final delivery: WP7 report,
   slides, video, Gantt, contribution table, state of the art.

## 2. Left running — decide what to keep

* **Server:** the new stack (compose project `swarmsense-m3`, `/opt/swarmsense`)
  is up: dashboard `http://ssh.alpha.openscaler.net:9484`, Grafana `:9131`,
  Node-RED dashboard `:9437/ui`, MQTT over TLS `:9521`. The **old** stack
  (`/root/iot/SwarmSense`, compose project `swarmsense`, 3 containers) is still
  running and was not touched; stop it with `cd /root/iot/SwarmSense && docker compose down`
  when nothing else uses it.
* **Server registry:** versions `v2`, `v3`, `v4` are copies of the trained
  model with a test marker, left by the end-to-end test; `v1` and `v5` are the
  trained model and the Fog runs `v5`. Harmless. For a clean list:
  `docker compose -p swarmsense-m3 down -v`, delete `cloud/models/model_fog-*.joblib`
  in `/opt/swarmsense`, `up -d` (erases the stored measurements).
* **Laptop:** the local stack is still up — `docker compose down` in `project/`
  (`-v` also erases its volumes). Local `.env` has the Telegram token emptied
  so that only the server polls the real bot.
* **SSH target:** `deploy/target.env` (git-ignored) holds `SSH_TARGET` and
  `SSH_PORT` for the deploy and test scripts.

## 3. Known limits to state in the report

* The detector is weak: at the deployed operating point about 5 % of alerts are
  true (see `docs/03` §4). Do not present accuracy (0.95) as detection quality.
* `robustness_test.sh --remote` and `esp32_live_capture.sh` are untested.
* The M2 documents (`docs/02`, `docs/04`) still carry older counts (19/19) and
  numbers; they were left as historical records.
* The emulator replays real windows through the real Edge forest but does not
  compute features from sensors; only the Wokwi node does.
