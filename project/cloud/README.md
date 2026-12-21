# SwarmSense Cloud — FastAPI + PostgreSQL

One FastAPI application backed by PostgreSQL. It stores what the Fog
forwards, serves the web dashboard, holds the model registry the Fog pulls
from, watches for feature drift and runs the Telegram bot.

| File | Content |
|---|---|
| `app.py` | application assembly only: lifespan, routers, dashboard page |
| `config.py` | every setting, read from the environment (`Settings.from_env`) |
| `state.py` | in-memory Fog heartbeat store + drift monitor instance |
| `routes_ingest.py` | `POST /api/measurements`, `GET /api/measurements`, `POST /api/ping`, `POST /api/fog/status` |
| `routes_dashboard.py` | reads: health (public), stats, overview, hives, series, alerts, drift, bot status |
| `routes_registry.py` | model versions, latest artifact (Fog pull), upload |
| `routes_apiaries.py` | apiaries, hive assignment, Telegram links (login/token-protected) |
| `routes_auth.py` | login/logout/me (session cookie, see security.py) |
| `helpers.py` | shared hive/apiary lookups, counts, verdict view, alert rule |
| `schemas.py` / `security.py` | request bodies / auth gate (token + sessions + login throttle) |
| `models.py` | SQLAlchemy 2.0 data model; the schema is created from it at start |
| `db.py` | engine and sessions (`DATABASE_URL`, PostgreSQL only, no SQLite fallback) |
| `registry.py` | model registry files: register, save upload, newest version |
| `drift.py` | drift monitor |
| `telegram_bot.py` | bot poller and alert worker (standard library only) |
| `static/*.html` + `static/assets/` | the multi-page dashboard (Overview/Alerts/Apiaries/Models/Login), vanilla JS, no build step |

## Run

### In the Compose stack

```bash
cd project
cp .env.example .env              # first time; .env is git-ignored
docker compose up -d --build
```

The `cloud` service takes its settings from `project/.env`: `POSTGRES_USER`,
`POSTGRES_PASSWORD`, `POSTGRES_DB`, `CLOUD_API_TOKEN`, `TELEGRAM_BOT_TOKEN`.
The dashboard and API answer on `CLOUD_HTTP_PORT` (8000 by default).
The model registry is the bind mount `cloud/models/` → `/app/models`.
The Fog reaches the Cloud at `http://cloud:8000` over the private Compose
network (plain HTTP). Deployment on the server: `deploy/README.md`.

### On the host (development, and how the tests start it)

```bash
cd project && docker compose up -d db            # PostgreSQL on 127.0.0.1:15432
cd cloud && pip install -r requirements.txt
export DATABASE_URL="postgresql+psycopg://<POSTGRES_USER>:<POSTGRES_PASSWORD>@localhost:15432/<POSTGRES_DB>"
export CLOUD_API_TOKEN=... TELEGRAM_BOT_TOKEN=...   # optional
python3 -m uvicorn app:app --host 127.0.0.1 --port 8000
```

`DATABASE_URL` must carry the `POSTGRES_*` values of the stack's `.env`.
`cloud/.env.example` is the template of a `cloud/.env` for such a run
(`set -a; source .env; set +a`); it is also where `deploy/deploy.sh` looks
for the Telegram token on the server's first run. The Compose stack itself
reads only `project/.env`.

### Reset

`docker compose down -v` in `project/` erases the database. There are no
migrations: the tables are created at start when absent, the volume is
meant to be disposable.

## Environment variables

| Variable | Default | Role |
|---|---|---|
| `DATABASE_URL` | none, required | PostgreSQL URL, e.g. `postgresql+psycopg://user:password@db:5432/swarmsense`; the app refuses to start without it |
| `CLOUD_API_TOKEN` | empty | machine token (`X-API-Key` header, Fog/scripts); empty + no admin password = everything open (local dev only) |
| `CLOUD_ADMIN_USER` | `admin` | web UI login user |
| `CLOUD_ADMIN_PASSWORD` | empty | web UI login password (plaintext, local dev); empty + no hash = login disabled |
| `CLOUD_ADMIN_PASSWORD_HASH` | empty | preferred: PBKDF2 hash — `python3 -c "from security import hash_password; print(hash_password('…'))"` in `cloud/` |
| `CLOUD_SESSION_TTL_S` | `43200` | login session lifetime (12 h) |
| `CLOUD_COOKIE_SECURE` | empty | `1` only behind HTTPS (the public forwarder is plain HTTP) |
| `CLOUD_LOGIN_MAX_ATTEMPTS` / `CLOUD_LOGIN_LOCKOUT_S` | `5` / `60` | failed-login throttle per IP (429 during lockout) |
| `TELEGRAM_BOT_TOKEN` | empty | empty = bot disabled; alerts are still logged |
| `MODEL_DIR` | `models` | registry directory (`/app/models` in the container) |
| `TELEGRAM_API_BASE` | `https://api.telegram.org` | Bot API base; the stub of `telegram_e2e_test.py` overrides it |
| `TELEGRAM_POLL_INTERVAL_S` | `2` | pause between two empty `getUpdates` |
| `ALERT_DEDUPE_S` | `120` | minimum time between two Telegram alerts for one hive |

## API

Authentication has two credentials, accepted interchangeably by the gate
(`security.require_auth` for writes, `require_read_auth` for reads):

* **Login session** — `POST /api/auth/login` with
  `{username, password}` against `CLOUD_ADMIN_USER` /
  `CLOUD_ADMIN_PASSWORD[_HASH]` sets an httpOnly cookie (12 h). Enabled
  only when an admin password is configured; `deploy/deploy.sh` generates
  one into the server `.env` (first run, or appended once on older servers).
  Failed logins are throttled per IP (429 after 5 failures, 60 s lockout).
* **`X-API-Key` token** — `CLOUD_API_TOKEN`, unchanged for the Fog/scripts.

Reads (`/api/*` GETs below) require login-or-token **only when login is
enabled**; with no admin password they stay public as before. Writes always
need token-or-session (open only when neither is configured). `GET /health`
and the static assets stay public; the HTML pages redirect to `/login`
when login is enabled and there is no session.

### Public (read-only, gated by login when enabled)

| Method and path | Returns |
|---|---|
| `GET /health` | liveness + database ping (always public) |
| `GET /`, `/overview`, `/alerts`, `/apiaries`, `/models`, `/login` | the dashboard pages (`/ui` is a legacy alias of `/`) |
| `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/me` | session login/logout/whoami |
| `GET /api/overview` | counts, Fog status, bot, current model, drift flags, Fog rule |
| `GET /api/hives` | the hives with their latest Edge / Fog verdict |
| `GET /api/hives/{hive_key}/series?limit=300` | of one hive, oldest first: `sensors` (heartbeat: `t`, `w`, `t_center`, `t_o`, `h`) and `verdicts`; `limit` 2–2000; 404 for an unknown hive |
| `GET /api/alerts?limit=50` | the alert log, newest first; `limit` 1–500 |
| `GET /api/model/versions` | the registry, newest first |
| `GET /api/drift` | drift status |
| `GET /api/stats` | counts: measurements, hives, apiaries, alerts |
| `GET /api/telegram/status` | bot configured, bot username |

### Token-or-login protected (writes)

A valid `X-API-Key` header **or** a login session cookie; 401 otherwise
(open only when neither credential is configured).

| Method and path | Role |
|---|---|
| `POST /api/measurements` | Fog ingest (contract below) |
| `GET /api/measurements?hive_key=&limit=20` | raw measurements, newest first; `limit` 1–200 |
| `POST /api/fog/status` | Fog heartbeat |
| `POST /api/ping` | latency probe on the full path (auth + database round trip); stores nothing |
| `GET /api/model/latest` | artifact of the newest version, with an `X-Model-Version` header; 404 when nothing is published |
| `POST /api/model` | publish a model (multipart, see below) |
| `POST /api/apiaries` | `{name}` → `id`, `name`, `link_code` |
| `GET /api/apiaries` | the apiaries with their hive and link counts |
| `GET /api/apiaries/{id}` | one apiary with its hives and its Telegram links |
| `DELETE /api/apiaries/{id}` | delete it; its hives stay registered |
| `POST /api/apiaries/{id}/hives` | `{hive_key, label?}`: assign a hive (created if unknown) |
| `DELETE /api/apiaries/{id}/hives/{hive_key}` | unassign |
| `GET /api/apiaries/{id}/telegram` | the chats linked to the apiary |
| `POST /api/apiaries/{id}/telegram/unlink` | `{chat_id}` |

## Ingest contract (Fog → Cloud)

Example of a window message as the Fog forwards it (not valid JSON as a
whole: the first line is the request):

```
POST /api/measurements
{"hive_key": "hive-001", "observed_at_ms": 1700000000000,
 "topic": "m2i2a/equipe25/edge/verdict",
 "fields": {"ts": 1700000000000, "key": "hive-001", "cls": 0, "abnormal": 3, "n_trees": 8,
            "escalate": true, "f": [0.12, -0.3, 1.1, 0.02, 34.8, 18.0, 62.0, 0.5]},
 "fog_verdict": {"ts": 1700000000000, "key": "hive-001", "edge_cls": 0, "escalated": true,
                 "fog_cls": 1, "fog_class": "pre-swarm", "fog_score": 0.31,
                 "fog_alert": false, "model": "fog"}}
```

On receipt the Cloud:

1. registers the hive if unknown and updates `last_seen_at`;
2. stores one `measurements` row: `observed_at` from `observed_at_ms`, `topic`,
   `fog_score`, and `payload` = `{"fields": …, "fog_verdict": …}`;
3. for a message on a `…/verdict` topic that carries `f`, gives the 8
   features to the drift monitor;
4. looks for an alert: a message on a `…/alerts` topic (class = `class` or
   `cls`, text = `explain`), or a verdict whose `fog_verdict.fog_alert` is
   true (text: "Fog model: P(swarm window) = …; Edge: a/n trees vote
   abnormal"). An alert goes to the Telegram queue.

## Data model (`models.py`)

| Table | Purpose | Key points |
|---|---|---|
| `apiaries` | a beekeeper's apiary | `link_code` unique (Telegram linking), non-empty name |
| `hives` | the sensor nodes | `hive_key` unique, `label`, `apiary_id` (NULL until assigned), `first_seen_at`, `last_seen_at` |
| `measurements` | the forwarded device messages | `observed_at`, `received_at`, `topic` and `fog_score` columns; `payload` JSONB (GIN index); index `(hive_id, observed_at)` |
| `telegram_links` | chat ↔ apiary | unique `(apiary_id, chat_id)` |
| `alert_logs` | every alert that passed de-duplication | `cls`, `message`, `recipients` (0 when no chat is linked) |
| `model_versions` | the registry rows | `version` unique, `file_name` (file in `MODEL_DIR`), `metrics` JSONB |

Hives are auto-registered on first measurement; an operator assigns them to
apiaries (dashboard, or the `/api/apiaries…` endpoints). Deleting an apiary
unassigns its hives, deletes its links and keeps its alerts. Deleting a hive
deletes its measurements.

## Dashboard

Multi-page, no build step (`static/`, shared `assets/app.css` +
`assets/common.js` with the header/nav/auth guard); `/ui` remains as an
alias of `/`:

* `/` **Overview** — KPIs, status pills, hive picker with four charts
  (hover crosshair + tooltip, clickable legend toggles, alert-threshold
  line) and the latest-alerts preview; refreshes every 5 s. The latest
  verdict line shows Edge trees abnormal / handed to the Fog and
  Fog P(swarm window) against the alert threshold.
* `/alerts` — the full alert log with a text filter.
* `/apiaries` — apiaries and Telegram links (create, assign/unassign a
  hive, unlink a chat, delete).
* `/models` — model registry (publish a `.joblib` with an optional
  version, list versions) and the drift-monitor status.
* `/login` — username/password (or the dev API token).
Writes from the pages go through the login session cookie; when login is
disabled the pages still work and accept the legacy `X-API-Key` token from
local storage.

## Model registry

The artifacts live in `MODEL_DIR`; the database holds one row per version.

* **First start** with an empty registry: the bundled `model_fog.joblib` is
  published as `v1`. `ia/train_fog_model.py` writes it, together with
  `reference_stats.json`.
* **Upload**: `POST /api/model`, `multipart/form-data`:

  | Field | Required | Content |
  |---|---|---|
  | `file` | yes | the model, named `*.joblib`, at most 50 MB |
  | `version` | no | registry name; default `v<n+1>`; 409 if already used |
  | `metrics` | no | a JSON object stored with the version (400 if it is not an object); the server adds the file's `sha256` |

  ```bash
  curl -H "X-API-Key: $CLOUD_API_TOKEN" http://localhost:8000/api/model \
       -F "file=@model_fog.joblib" -F "version=v2" -F 'metrics={"note": "retrained"}'
  ```

  Response: `{"ok": true, "version": "v2", "file_name": "model_fog-2.joblib", "sha256": "…"}`.
  A published file is never overwritten: a second upload with the same name
  is stored as `name-2.joblib`, `name-3.joblib`, …
* **Pull**: `GET /api/model/latest` returns the artifact of the most recent
  version. The Fog polls it (`MODEL_POLL_INTERVAL_S`, 60 s by default) and
  swaps its model when the file's SHA-256 changes (`fog/README.md`).
* The artifact is a joblib pickle that the Fog unpickles: publish only your
  own files, trained with the scikit-learn version pinned in
  `fog/fog/requirements.txt`.

## Fog heartbeat

`POST /api/fog/status` receives the status the Fog publishes on MQTT:
broker, `cloud_ok`, `spool_pending`, model source, hash and version,
`alert_threshold`, uptime. It is kept in the memory of the API process (lost
at restart). `/api/overview` reports it as `fog` with `online: true` while a
heartbeat is younger than 90 s, and as `fog_rule`: the threshold in use, the
bundled threshold and the false-alarm budget they were set for.

## Drift monitor (`drift.py`)

* Reference: `MODEL_DIR/reference_stats.json`, the training mean and
  standard deviation of the 8 Edge features, written by
  `ia/train_fog_model.py`. Without the file the monitor is disabled.
* Every `…/verdict` message that carries `f` is one observation for its
  hive. For a window the monitor keeps the feature with the largest
  |z| = |value − mean| / std; a missing value is skipped.
* A hive is flagged when that largest |z| stays ≥ 2.0 for 24 consecutive
  windows; a lower window resets the streak.
* `GET /api/drift` returns `{enabled, window, z_limit, hives: [{hive_key,
  flagged, consecutive_windows, worst_feature, worst_z}]}`; `/api/overview`
  lists the flagged hives. The state is in memory: a restart clears it.
* A flagged hive is the retraining criterion: retrain and publish a new
  model.

## Telegram bot (`telegram_bot.py`)

* A poller thread answers `/link <CODE>`, `/status` and `/unlink`
  (`/start` and `/help` list them).
* The ingest endpoint queues alerts; a worker thread sends them, so an HTTP
  request never waits for Telegram. An alert goes to every chat linked to
  the apiary of its hive, at most one alert per hive per 120 s
  (`ALERT_DEDUPE_S`). One that falls inside that window is dropped and not
  logged; one that passes is logged in `alert_logs` even when no chat is
  linked (`recipients` = 0).
* Without `TELEGRAM_BOT_TOKEN` there is no poller; alerts are still logged.

Linking flow: create an apiary (dashboard or `POST /api/apiaries`), send
`/link <CODE>` to the bot with the code shown, then assign the hives to the
apiary. Normal traffic never triggers a message.

## Tests

```bash
python3 03_Simulation/telegram_e2e_test.py   # the Cloud alone, with a stub Bot API
python3 03_Simulation/e2e_test.py            # Fog → Cloud chain (phase B), needs Docker
```

Recorded 2026-12-19 locally / 2026-12-18 against the server
(`03_Simulation/logs/`): `telegram_e2e_test.py` 17/17, `e2e_test.py` 29/29
locally and 22/22 against the deployed server.
