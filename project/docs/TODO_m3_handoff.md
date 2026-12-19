# Handoff — status after the 2026-12-19 session

Branch `m3-hardening` (on top of `main`; push/merge still pending team
agreement — see §2).

## 1. Done on 2026-12-19

1. **M3 PDF regenerated** (`docs/milestone3_submission.pdf`, ~166 KB).
   Lists verified as lists in the output (bullet glyphs present;
   `separate_run_in_lists` fix works). `architecture/preview.png`
   regenerated from the current SVG (was stale, 1 December).
2. **READMEs/diagram reviewed against `docs/03`** — numbers agree
   (505,696 windows, 70.7 KB `model.h`, threshold 0.8263, spool 20,000).
   Fixes applied: `03_Simulation/README` plain-port default 1883 → 1885
   (script default), diagram TLS label now says "8883 in container
   (public 9521 on the server)", inference time updated to the
   re-measured 34.2 µs [I].
3. **Local e2e re-run: 29/29 PASS** (`logs/e2e_2026-12-19.log`; B3 again
   239 sent while the Cloud was down, 541 spooled/delivered). Counts in
   `docs/03`, `docs/07`, `docs/01`, `README.md`, `03_Simulation/README.md`,
   `cloud/README.md` updated 28/28 → 29/29.
4. **Three logs refreshed**: `verify_splits_2026-12-19.log` (18/18 PASS),
   `wokwi_replay_2026-12-19.log` (0.323 @ N=300, TEST PASSED, 34.2 µs [I]),
   `f6_consistency_2026-12-19.log` (PASS all three legs, 100 % agreement).
5. **Wokwi upload folder re-synced** (`03_Simulation/wokwi_upload/`,
   new `model.h` 70,709 B, hashes match `edge/wokwi/`). Fixed a bug in
   `sync_wokwi_upload.sh`: its credential guard matched the *commented*
   example line in the template and always refused; the guard now only
   matches uncommented `#define MQTT_PASSWORD "…"` lines. The folder
   carries no password (verified). **Still to do manually:** re-upload
   the folder to the public Wokwi project (web UI step).
6. **Broker-name decision recorded** (`edge/wokwi/config.example.h`):
   the deployed own Mosquitto (TLS 9521, via `render_config_h.py`) is
   the graded path; `broker.emqx.io` stays only as the no-secrets
   template default so the public Wokwi replay runs (Annex F.2).
7. **Screenshot taken** into `03_Simulation/screenshots/`
   (Cloud dashboard — local stack, 2026-12-19: 25 hives, alert feed).
   Grafana/Node-RED captures were attempted and dropped: the Grafana
   panels error under Grafana 11.4 (the dashboard's legacy raw-InfluxQL
   targets are rejected by the backend InfluxDB datasource —
   "error parsing query: found FROM"; the datasource now has an
   explicit uid `swarmsense-influx`, but the targets need a
   structured-query rewrite), and the Node-RED UI hangs under headless
   Chromium. The Cloud dashboard is the primary UI evidence.

## 2. Blocked: the deployed server is unreachable

On 2026-12-19, `ssh.alpha.openscaler.net` resolved but connections
timed out (TLS 9521 and Cloud 9484 both unreachable). The server passed
its tests on 2026-12-18 (TLS 6/6, e2e 22/22), and no server-side code
changed since. The following could therefore **not** be re-run and are
still owed when the server is back:

- `robustness_test.sh --remote` — outage test against the server.
- `esp32_live_capture.sh` — ESP32 live proof against the server
  (render `config.h` for 9521 first, per `deploy/README.md`).
- `server_tls_test.sh` re-run so its log shows plain port 1885.

Each result must then be added to `docs/03` §5. Do not fill those rows
from the 2026-12-18 logs without saying so.

## 3. Still to do, in order

1. **Merge and push `m3-hardening`** when the team agrees; send the M3
   submission (due Sunday 20 December 2026) with subject
   `[M2-I2A][SEI][PROJET]-Equipe 25` — checklist: `docs/07_...md`.
2. **Re-upload `03_Simulation/wokwi_upload/`** to the public Wokwi
   project (https://wokwi.com/projects/482526531106418689); replay
   prints `Accuracy on the Edge: 0.323 (N=300)`.
3. **When the server is back:** run the three tests in §2, refresh the
   screenshots from the deployed dashboards if wanted, and stop the old
   server stack (`/root/iot/SwarmSense`) if nothing uses it.
4. Out of scope for M3, still owed for the final delivery (3 Jan 2027):
   full report (15–25 pp, Annex B), slides, demo video, final
   planned-vs-actual Gantt, contribution table (Annex E, still blank in
   `00_Equipe/README.md`), state of the art to ≥10 real references.

## 4. Left running — decide what to keep

* **Server:** state unknown on 2026-12-19 (unreachable, see §2). When
  back: the new stack (compose project `swarmsense-m3`, `/opt/swarmsense`)
  should be the only one kept; the old stack (`/root/iot/SwarmSense`,
  project `swarmsense`) was still untouched as of 2026-12-18.
* **Server registry:** `v2`–`v4` are e2e test copies; `v1`/`v5` are the
  trained model. Harmless. Clean reset (erases measurements):
  `docker compose -p swarmsense-m3 down -v`, delete
  `cloud/models/model_fog-*.joblib` in `/opt/swarmsense`, `up -d`.
* **Laptop:** the local compose stack is up (`docker compose down` in
  `project/` stops it; `-v` also erases volumes). The local `.env` has
  the Telegram token emptied, so only the server polls the real bot.
* **SSH target:** `deploy/target.env` (git-ignored) holds `SSH_TARGET`
  and `SSH_PORT` for the deploy and test scripts.

## 5. Known limits to state in the report

* The detector is weak: at the deployed operating point about 5 % of alerts
  are true (`docs/03` §4). Do not present accuracy (0.95) as detection quality.
* `robustness_test.sh --remote` and `esp32_live_capture.sh` are untested;
  the server was unreachable on 2026-12-19 (§2).
* The Grafana dashboard panels error under Grafana 11.4 (legacy
  raw-InfluxQL targets vs the backend InfluxDB datasource); the Cloud
  web dashboard works and is the UI evidence (§1 item 7).
* Training compares a hive with other windows of the same wall-clock hour; the
  live Fog compares with other hives seen in the last 30 minutes.
* The M2 documents (`docs/02`, `docs/04`) still carry older counts and
  numbers; they were left as historical records.
* The emulator replays real windows through the real Edge forest but does not
  compute features from sensors; only the Wokwi node does.
