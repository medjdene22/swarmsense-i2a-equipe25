# Cloud dashboard, Telegram alerts and remote access (2026-12-18)

## 1. Cloud dashboard (`cloud/static/index.html`, served at `/` and `/ui`)

One HTML file, no build step. The FastAPI app serves it and the read
endpoints it needs:

| Endpoint | Content | Access |
|---|---|---|
| `GET /api/overview` | hives, apiaries, measurements and alerts in 24 h, current model version, Fog heartbeat (spool, model hash and version, alert threshold), bot, drift | public |
| `GET /api/hives` | every hive with its latest Edge/Fog verdict | public |
| `GET /api/hives/{key}/series` | last N heartbeats and verdicts of one hive | public |
| `GET /api/alerts` | alert log (newest first) | public |
| `GET /api/model/versions` | model registry | public |
| `GET /api/drift` | hives flagged by the drift monitor | public |
| `POST /api/measurements`, `/api/ping`, `/api/fog/status`, `/api/model`, apiary endpoints | writes | `X-API-Key` |

The page shows status pills (Fog online/offline with spool and model, Telegram,
drift), KPI tiles, a hive picker with four charts (weight, brood-nest and
outside temperature, humidity, Fog score with the alert-threshold line) and
vertical markers where the Fog alerted, the alert feed, and — once the API
token is entered — apiaries with hive assignment and Telegram links, and the
model registry with an upload form. All dynamic text is escaped.

## 2. Model registry and Fog update

The bundled Fog model is published as `v1` when the registry is empty at
start. A new model is published with `POST /api/model` (multipart: `file`,
optional `version`, optional `metrics` as JSON) from the dashboard or by a
script. The Fog polls `GET /api/model/latest` every `MODEL_POLL_INTERVAL_S`
and swaps the bundle atomically when the SHA-256 changes; an artifact that
fails to load is rejected once and the current model stays. A published file
is never overwritten: a second upload with the same name gets a suffix.

Measured (`03_Simulation/logs/e2e_2026-12-18.log`, B4): a model published as
`v2` was pulled and reloaded by the Fog; the heartbeat then reports `v2`.

## 3. Telegram bot (`cloud/telegram_bot.py`)

* `/link <CODE>` binds a chat to an apiary (code created in the dashboard),
  `/status` lists the linked apiaries, `/unlink` removes them.
* An alert (a message on `…/edge/alerts`, or a Fog verdict with `fog_alert`)
  for a hive assigned to an apiary is sent to every chat linked to that
  apiary, at most once per hive per 120 s. Alerts are logged even when nobody
  is linked. Normal traffic never triggers a message.
* The poller survives network errors with back-off; alerts are sent from a
  worker thread so an ingest request never waits on Telegram.
* The token (`TELEGRAM_BOT_TOKEN`) lives only in the stack's `.env`.

Measured: `03_Simulation/telegram_e2e_test.py` — 17/17 PASS against a stub
Bot API (no real Telegram traffic). The deployed server runs the real bot.

## 4. Drift monitor (`cloud/drift.py`)

Each incoming window is compared with the training reference
(`cloud/models/reference_stats.json`, written by `ia/train_fog_model.py`):
a feature more than 2 standard deviations from its training mean counts as a
deviation; a hive is flagged after 24 consecutive deviating windows.
`GET /api/drift` lists the flags; a flag is the signal to retrain and publish
a new model (§2).

## 5. Remote access

The stack is deployed on the project server behind forwarded ports
(`deploy/README.md`): the dashboard on 9484, Grafana on 9131, the Node-RED
dashboard on 9437, MQTT over TLS on 9521 with a pinned private CA.

Before the server was available, the Tailscale Funnel experiment of
2026-12-14 solved the same reachability problem (the Wokwi node cannot reach a
broker on a developer machine's localhost): a TLS-terminated tunnel on port
443, CA pinning, and a firmware fix — the ESP32 clock starts at the epoch, so
the firmware waits for NTP before TLS, otherwise certificate dates fail.
`03_Simulation/tailscale_funnel_test.sh` keeps that path as a fallback; the
logs of the experiment are `03_Simulation/logs/wokwi_funnel_*.log`.
