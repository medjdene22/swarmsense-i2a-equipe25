# Handoff — status after the 2026-12-19 sessions

Branch `m3-hardening` pushed to origin (branch only; `main` untouched,
per team decision) — `docs/07_...md` is the submission checklist.

## 0. Done on 2026-12-21 (post-M3, deployed on the server)

- **Cloud login auth**: username/password sessions (PBKDF2, throttled)
  alongside the unchanged `X-API-Key` machine token; reads gated only
  when login is enabled. Server admin credentials were appended to
  `/opt/swarmsense/.env` by `deploy.sh` (`CLOUD_ADMIN_*`).
- **Multi-page Cloud UI** (Overview/Alerts/Apiaries/Models/Login, shared
  header/assets), chart hover crosshair/tooltip + legend toggles, then
  a header redesign (logo chip, nav, fog status dot; pills removed,
  Fog status is now a KPI tile). The X-API-Key token was removed from
  the UI entirely (session cookie only; token remains for Fog/scripts).
- **Grafana fixed** (structured queries + explicit datasource uid +
  line style with spanNulls) and **Node-RED dashboard fixed**
  (`ui_group` width 12; sqlite table creation in `render.js`).
- **Fog/Cloud code refactors** (Cloud split into config/state/routes_*;
  Fog split into protocol/cloud_client/forwarder) — behavior unchanged,
  e2e 29/29 + telegram 17/17.
- A Wokwi pacing experiment (10-bit probes, DHT caching, OTA
  `sample_ms=100`) briefly produced a first verdict in 379 ms, then was
  **reverted the same day** at the team's request (`9eaccda`); the
  retained OTA was cleared. Firmware, log and docs are back to the
  state described in §1 item 6 below.

## 1. Done on 2026-12-19

1. **M3 PDF regenerated** (`docs/milestone3_submission.pdf`); lists
   verified as lists. `architecture/preview.png` regenerated.
2. **READMEs/diagram reviewed against `docs/03`**; stale plain-port
   default (1883→1885) and diagram TLS label fixed; numbers updated
   (29/29 e2e, 34.2 µs, live Flash 1,089,315 B).
3. **Local suite re-run**: e2e 29/29, verify_splits 18/18, Wokwi replay
   0.323 (N=300), F.6 PASS — logs dated 2026-12-19.
4. **Wokwi upload re-synced** (new `model.h`/firmware, secret-free
   verified). Fixed `sync_wokwi_upload.sh` guard (matched the commented
   template line). **Manual step left:** re-upload the folder to the
   public Wokwi project via the web UI.
5. **Broker decision recorded** in `config.example.h` (own Mosquitto is
   the graded path; `broker.emqx.io` template default only).
6. **Server tests re-run successfully** (server was unreachable that
   morning, back by ~10:45 UTC):
   - `server_tls_test.sh` 6/6 (TLS 1.3 pinned CA, ACL 4/4, plain 1885 closed);
   - `robustness_test.sh --remote` 6/6 (403 spooled/delivered with Cloud
     down; broker down 12 s: 251 published, 180 refused, 6 reconnects;
     Fog 179/179 after);
   - `esp32_live_capture.sh`: the Wokwi node connected over TLS to the
     deployed broker, applied retained OTA (`sample_ms=100`) and
     published `edge/sensors`, seen by the capture client. Its first
     60-sample verdict did not occur within Wokwi's **5-minute free
     session cap** at simulated sensor pacing, so no Fog verdict for a
     Wokwi-originated window is in the log (emulator runs prove that leg).
     Bugs fixed on the way: `render_config_h.py` spliced from the
     commented template example (now line-start anchored),
     `mqtt_capture.py` crashed on paho 2.x `ReasonCode`,
     `taskAcq` now uses one broadcast DS18B20 conversion.
7. **Screenshots**: Cloud and Grafana dashboards in
   `03_Simulation/screenshots/` (2026-12-19, local and deployed server).
   Grafana was broken under Grafana 11.4 (legacy raw-InfluxQL targets
   rejected by the backend InfluxDB datasource) and is **fixed**: targets
   converted to structured form, explicit datasource uid
   `swarmsense-influx`, dashboard range 24 h — panels verified live
   locally and on the server. The Node-RED UI hangs only under headless
   Chromium (socket.io); it works in a normal browser.
8. **Old server stack stopped** (`/root/iot/SwarmSense`, project
   `swarmsense`, plain `down` — restartable; only `swarmsense-m3` runs).

## 2. Still to do

1. **Send the M3 submission** (due Sunday 20 December 2026), subject
   `[M2-I2A][SEI][PROJET]-Equipe 25` — checklist `docs/07_...md`.
2. **Re-upload `03_Simulation/wokwi_upload/`** to
   https://wokwi.com/projects/482526531106418689 (web UI; replay prints
   `Accuracy on the Edge: 0.323 (N=300)`).
3. Optional: merge `m3-hardening` to `main` when the team agrees.
4. Final delivery (3 Jan 2027): full report (15–25 pp, Annex B),
   slides, demo video, final planned-vs-actual Gantt, contribution
   table (Annex E, still blank in `00_Equipe/README.md`), state of the
   art to ≥10 real references. Demo 10–14 Jan 2027.

## 3. Left running

* **Server:** only the m3 stack (`swarmsense-m3`, `/opt/swarmsense`):
  Cloud :9484, Grafana :9131, Node-RED :9437/ui, MQTT/TLS :9521.
  Registry has e2e test copies `v2`–`v4` next to the trained model;
  harmless. Clean reset (erases measurements):
  `docker compose -p swarmsense-m3 down -v`, delete
  `cloud/models/model_fog-*.joblib`, `up -d`.
* **Laptop:** local compose stack up (`docker compose down` in
  `project/` stops it). Local `.env` has the Telegram token emptied.
* **SSH target:** `deploy/target.env` (git-ignored).

## 4. Known limits to state in the report

* The detector is weak: at the deployed operating point about 5 % of alerts
  are true (`docs/03` §4). Do not present accuracy (0.95) as detection quality.
* The Wokwi ESP32 live run reaches `edge/sensors` but not a first verdict
  within the free plan's 5-minute session cap at simulated sensor pacing
  (`docs/03` §5); the emulator proves the Edge-verdict → Fog leg.
* The Node-RED dashboard does not render under headless Chromium
  (socket.io hang); it works in a normal browser (§1 item 7).
* Training compares a hive with other windows of the same wall-clock hour; the
  live Fog compares with other hives seen in the last 30 minutes.
* The M2 documents (`docs/02`, `docs/04`) still carry older counts and
  numbers; they were left as historical records.
* The emulator replays real windows through the real Edge forest but does not
  compute features from sensors; only the Wokwi node does.
