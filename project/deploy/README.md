# Deploying SwarmSense (Fog + Cloud) to a server

One Docker host runs the whole chain (spec 4.1: "Linux VM or Docker"). The
stack is `project/docker-compose.yml`; the host's settings are its `.env`.

```
laptop                                   server (/opt/swarmsense)
---------------------------------------  -------------------------------------------
deploy/deploy.sh      --rsync-->         docker-compose.yml, fog/, cloud/, deploy/
                        ssh -->          .env  (secrets, mode 600, first run only)
                                          secrets/mosquitto/  (private CA + broker cert)
                        ssh: docker compose -p swarmsense-m3 up -d --build
                                        (all images built on the server)
deploy/secrets/ca.crt  <--rsync--        secrets/mosquitto/ca.crt (public part)
```

Everything — the three application images (fog, cloud, nodered) included —
is built and run by the one compose file on the server. The script is a
thin wrapper: sync sources, ensure secrets/certificates exist (first run),
`docker compose up -d --build`, wait for the Cloud health check.

## Public endpoints

The server has no IP of its own: a forwarder maps four public ports of
`ssh.alpha.openscaler.net` to the container ports.

| Public | Container | Service | Reachable from |
|---|---|---|---|
| `9484` | 4000 | Cloud dashboard + API (login required; admin in the server `.env`) | Internet |
| `9131` | 4001 | Grafana (view-only, no login) | Internet |
| `9437` | 4002 | Node-RED dashboard (editor disabled) | Internet |
| `9521` | 8883 | MQTT over TLS (Edge nodes, private CA) | Internet |
| – | 1885 | plain MQTT | `127.0.0.1` only (tools on the server) |
| – | 15432 / 18086 | PostgreSQL / InfluxDB | `127.0.0.1` only |

## Requirements

* On the server: Docker Engine with the compose plugin, `openssl`, `curl`.
* On the laptop: `ssh`, `rsync`, and the project's Python environment for the
  test scripts.
* SSH access by key. Put the target in `deploy/target.env` (git-ignored):
  `SSH_TARGET=user@host` and `SSH_PORT=port` — the script refuses password
  prompts (`BatchMode=yes`).

## First run and updates

```bash
bash deploy/deploy.sh             # all: sync, first-run secrets/certificates, build on the server, start
bash deploy/deploy.sh fog         # redeploy only the Fog half (broker, dashboards, fog service)
bash deploy/deploy.sh cloud       # redeploy only the Cloud half (db + cloud)
```

The subset modes use the same project name, volumes and network, so they
restart only their own services; the other half keeps running untouched.
A Fog on a *separate host* uses `fog/docker-compose.yml` standalone —
see `fog/README.md` ("Deploying the Fog alone").

The first run writes `/opt/swarmsense/.env` with fresh random passwords for
PostgreSQL, the Cloud API, Grafana, Node-RED and the two MQTT accounts, and
generates a private certificate authority with a broker certificate for the
public host name. Nothing is printed here; the values live only on the server:

```bash
ssh -p $SSH_PORT $SSH_TARGET cat /opt/swarmsense/.env
```

The Telegram bot token is the one exception: it is copied from the local
`cloud/.env` (if present) and appended to the server's `.env`. The script then
fetches the public `ca.crt` into `deploy/secrets/` (git-ignored): every client
that connects to port 9521 pins it.

To rotate a password, edit the server's `.env` and run `deploy.sh` again.

## Point the ESP32 firmware at the server

The private `edge/wokwi/config.h` (git-ignored) is generated from the public
template. The broker password comes from the environment or a file, never from
the command line:

```bash
MOSQUITTO_EDGE_PASSWORD=... python3 deploy/render_config_h.py \
    --host ssh.alpha.openscaler.net --port 9521 --ca deploy/secrets/ca.crt
```

Then build and run the simulated node against the server:

```bash
bash 03_Simulation/esp32_live_capture.sh        # Wokwi, 180 s, both sides recorded
```

## Verifying a deployment

```bash
bash 03_Simulation/server_tls_test.sh                        # TLS, anonymous refused, topic ACL
bash 03_Simulation/e2e_test.py --cloud-url http://ssh.alpha.openscaler.net:9484 \
     --broker ssh.alpha.openscaler.net --port 9521 --tls --ca deploy/secrets/ca.crt \
     --token <CLOUD_API_TOKEN> --mqtt-password <MOSQUITTO_EDGE_PASSWORD>
bash 03_Simulation/robustness_test.sh --remote               # stops Cloud and broker mid-traffic
```

`e2e_test.py` publishes a second model version (the same model with a marker)
to prove the Fog hot-reload; the Cloud UI lists it under Model versions.

## Operating the stack

```bash
cd /opt/swarmsense
docker compose -p swarmsense-m3 ps                 # status
docker compose -p swarmsense-m3 logs -f fog cloud
docker compose -p swarmsense-m3 restart fog
docker compose -p swarmsense-m3 down              # stop, data kept (volumes)
docker compose -p swarmsense-m3 down -v           # stop and erase the databases
```

The model registry directory is `cloud/models/` on the server: the bundled
`model_fog.joblib` (published as v1 on first start), `reference_stats.json`
(drift reference and alert budget) and every uploaded model.
