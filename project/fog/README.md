# Fog: broker, inference service, dashboards

The Fog runs on one Docker host together with the Cloud
(`project/docker-compose.yml`, see `deploy/README.md`). Three groups of
containers live here:

| Container | Image / build | Role |
|---|---|---|
| `mosquitto` | `eclipse-mosquitto:2.0.20` + `mosquitto/config/` | MQTT broker: accounts, topic ACL, TLS on 8883 |
| `fog` | built from `fog/` | the inference service (Python): scores every Edge window, forwards to the Cloud |
| `influxdb`, `grafana`, `nodered` | pinned images + `grafana/`, `nodered/` | time series, dashboards |

## Message contract (`TEAM_PREFIX`, default `m2i2a/equipe25`)

| Topic | Direction | Payload |
|---|---|---|
| `edge/sensors` | Edge → Fog | heartbeat with the raw sample (display only, never scored) |
| `edge/verdict` | Edge → Fog | one per inference: `{ts, key, cls, abnormal, n_trees, escalate, f:[8 features]}` — a missing feature is `null` |
| `edge/alerts` | Edge → Fog | local alert of the Edge alone (retained) |
| `fog/verdict` | Fog → Edge, dashboards | `{ts, key, edge_cls, escalated, fog_cls, fog_score, fog_class, fog_alert, model}` |
| `fog/status` | Fog → dashboards | retained heartbeat: broker, Cloud reachable, spool, model hash and version, alert threshold |
| `edge/commande/model` | Fog → Edge | retained parameter update (`sample_ms`, vote thresholds) |

The Fog uses the 8 features exactly as the Edge sends them, plus the deviation
of each weight/temperature feature from the median of the other hives seen in
the last 30 minutes. It never derives features itself: the model is served what
it was trained on (`ia/train_fog_model.py`).

Decision rule, calibrated by `ia/alert_policy.py` (false-alarm budget of 30 per
calendar hive-month, out of fold on non-test hives):

* Edge: a local alert needs `EDGE_ALERT_VOTES` trees of 8 voting abnormal (in
  `edge/wokwi/model.h`); fewer votes may still escalate the window.
* Fog: `fog_alert = P(swarm window) >= threshold` (stored in the model file).
* The system alerts when either does.

## Inference service (`fog/fog/`)

| File | Content |
|---|---|
| `config.py` | every setting, read from the environment |
| `protocol.py` | wire translation: device payload → Cloud envelope / InfluxDB lines (pure functions) |
| `model.py` | model bundle, feature parsing, peer deviations, scoring |
| `spool.py` | SQLite store-and-forward (bounded) |
| `cloud_client.py` | Fog → Cloud HTTP: measurements, health, Fog status, model pull |
| `forwarder.py` | spool drain thread: Cloud posts + InfluxDB writes, retry/back-off |
| `service.py` | the `Fog` coordinator: MQTT ingest/scoring, heartbeat, model poll/swap, lifecycle |

Environment variables:

| Variable | Default | |
|---|---|---|
| `MQTT_HOST`, `MQTT_PORT` | `mosquitto`, `1883` | broker |
| `MQTT_USER`, `MQTT_PASSWORD` | | `fog25` and its password |
| `MQTT_CLIENT_ID` | `fog25` | |
| `TEAM_PREFIX` | `m2i2a/equipe25` | |
| `CLOUD_URL` | | Cloud API, `http://cloud:8000` in the stack |
| `CLOUD_API_TOKEN` | | `X-API-Key` for the Cloud |
| `SQLITE_PATH` | `fog.db` | spool file (a Docker volume in the stack) |
| `MODEL_PATH` | `model_fog.joblib` | bundle at start; the newest registry model is saved here |
| `MODEL_POLL_INTERVAL_S` | `60` | pull `GET /api/model/latest`; `0` disables |
| `STATUS_INTERVAL_S` | `30` | heartbeat period |
| `INFLUX_URL`, `INFLUX_DB` | | leave empty to disable the time series |
| `OTA_SAMPLE_MS` | `0` | if set, published once as a retained `edge/commande/model` |

Robustness: every message is written to the spool before any network I/O and
leaves it only when the Cloud has accepted it (4xx other than 401/408/429
drops the row, 20 failed attempts drop it, otherwise exponential back-off). The
spool holds at most 20 000 rows. On a broker restart the service re-subscribes
by itself; on a new registry model it swaps the bundle atomically and logs
`model reloaded from cloud (version=…, sha256=…)`.

## Broker (`mosquitto/`)

`config/entrypoint.sh` writes the password file and `mosquitto.conf` at start
(no secret in the repository) from `MOSQUITTO_EDGE_PASSWORD`,
`MOSQUITTO_FOG_PASSWORD` and `MOSQUITTO_NODERED_PASSWORD`. `config/acl` is the
topic policy: `edge25` publishes `edge/#` only, `fog25` publishes `fog/#` and
reads everything, Node-RED reads. With `MQTT_TLS_ENABLED=1` the listener on
8883 requires TLS with the certificates in `MQTT_CERT_DIR` (see
`deploy/gen-certs.sh`); the plain listener stays on `127.0.0.1`.

## Dashboards

* **Grafana** (`grafana/`): the InfluxDB datasource and the `swarmsense`
  dashboard are provisioned; anonymous visitors are viewers.
* **Node-RED** (`nodered/`): `swarmsense_flow.json` subscribes to `edge/#` and
  `fog/#`; `render.js` renders the flows, credentials and `settings.js` at
  start. Without `NODERED_ADMIN_PASSWORD` the editor is disabled and only the
  dashboard is served.

## Deploying the Fog alone (independent host)

`fog/docker-compose.yml` is the complete Fog stack (broker, dashboards,
InfluxDB, fog service) and runs **without the Cloud**: the fog service
works from its bundled model and spools every message locally until the
Cloud accepts it. Point it at the deployed Cloud to enable forwarding
and model pulls:

```bash
# on the Fog host, in a directory containing this fog/ tree:
cp ../.env.example .env          # then adapt: ports, passwords,
                                 # CLOUD_URL=http://<cloud-host>:9484
                                 # CLOUD_API_TOKEN=<the Cloud's token>
docker compose -f fog/docker-compose.yml --env-file .env up -d --build
# or, with fog/ as the working directory:
docker compose up -d --build
```

TLS towards the Edge needs `ca.crt`/`server.crt`/`server.key` in
`MQTT_CERT_DIR` (default `./mosquitto/certs` relative to `fog/`;
`deploy/gen-certs.sh` in the repo creates them) with
`MQTT_TLS_ENABLED=1`, and the Edge `config.h` pins that CA. The combined
single-host stack (root `docker-compose.yml`, which includes this file
and `cloud/docker-compose.yml`) remains the default deployment.

## Running the service alone (no Docker)

```bash
cd fog/fog && pip install -r requirements.txt
MQTT_HOST=127.0.0.1 MQTT_PORT=1885 MQTT_USER=fog25 MQTT_PASSWORD=... \
CLOUD_URL=http://127.0.0.1:8000 CLOUD_API_TOKEN=... INFLUX_URL= python3 service.py
```

Tests: `03_Simulation/e2e_test.py` (unit checks, live chain, model update) and
`03_Simulation/robustness_test.sh` (Cloud and broker outages).
