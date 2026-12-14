#!/bin/bash
# SwarmSense – robustness test (spec §4.2 "Robustness", Annex F.7 [M]).
#
# Part A – Cloud outage:  the Fog must buffer to SQLite and flush when the
#          Cloud API comes back (no data loss).
# Part B – Broker outage: emulated hives drop the MQTT connection mid-run and
#          must reconnect and resume publishing (emu_apiary.py --outage).
#
# Run:  bash robustness_test.sh [broker]      (default broker.emqx.io)
# Logs: 03_Simulation/logs/robustness_*.log
set -u
BROKER="${1:-broker.emqx.io}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LOGS="$ROOT/03_Simulation/logs"
mkdir -p "$LOGS"
CLOUD_URL="http://127.0.0.1:8000/api/stats"

# Cloud is Postgres-only: ephemeral container unless DATABASE_URL is preset
PG_NAME="swarm-robust-pg-$$"; PG_STARTED=0
if [ -z "${DATABASE_URL:-}" ]; then
  docker run -d --rm --name "$PG_NAME" -e POSTGRES_PASSWORD=test -e POSTGRES_DB=swarmtest \
    -p 127.0.0.1:55441:5432 postgres:16-alpine >/dev/null || { echo "ERROR: cannot start PostgreSQL container (docker?)"; exit 1; }
  DATABASE_URL="postgresql+psycopg://postgres:test@127.0.0.1:55441/swarmtest"; export DATABASE_URL; PG_STARTED=1
  for _ in $(seq 1 60); do docker exec "$PG_NAME" pg_isready -U postgres >/dev/null 2>&1 && break; sleep 1; done
fi

echo "== Part A: cloud outage =="
(cd "$ROOT/cloud" && exec python3 -m uvicorn app:app --port 8000 >"$LOGS/cloud.log" 2>&1) & echo $! > /tmp/swarm_cloud.pid
sleep 4
(cd "$ROOT/fog/fog" && MQTT_HOST="$BROKER" MQTT_USER= MQTT_PASSWORD= CLOUD_URL=http://127.0.0.1:8000 SQLITE_PATH=/tmp/fog_robust.db MODEL_PATH=model_fog.joblib \
  exec python3 service.py >"$LOGS/fog.log" 2>&1) & echo $! > /tmp/swarm_fog.pid
sleep 3

echo "-- baseline traffic (cloud up)"
python3 "$ROOT/ia/emu_apiary.py" --broker "$BROKER" --hives 5 --duration 15 --rate 1 \
  >"$LOGS/emu_baseline.log" 2>&1
sleep 2
C1=$(curl -s --max-time 5 "$CLOUD_URL" | python3 -c "import sys,json;print(json.load(sys.stdin)['measurements'])")
echo "cloud measurements after baseline: $C1"

echo "-- killing cloud API ..."
kill "$(cat /tmp/swarm_cloud.pid)" 2>/dev/null; sleep 2
python3 "$ROOT/ia/emu_apiary.py" --broker "$BROKER" --hives 5 --duration 15 --rate 1 \
  >"$LOGS/emu_outage.log" 2>&1
SPOOLED=$(python3 -c "import sqlite3;print(sqlite3.connect('/tmp/fog_robust.db').execute('SELECT COUNT(*) FROM spool WHERE forwarded=0').fetchone()[0])")
echo "rows spooled while cloud down: $SPOOLED"

echo "-- restarting cloud API ..."
(cd "$ROOT/cloud" && exec python3 -m uvicorn app:app --port 8000 >>"$LOGS/cloud.log" 2>&1) & echo $! > /tmp/swarm_cloud.pid
echo "waiting for the 30 s flush cycle ..."
sleep 45
C2=$(curl -s --max-time 5 "$CLOUD_URL" | python3 -c "import sys,json;print(json.load(sys.stdin)['measurements'])")
LEFT=$(python3 -c "import sqlite3;print(sqlite3.connect('/tmp/fog_robust.db').execute('SELECT COUNT(*) FROM spool WHERE forwarded=0').fetchone()[0])")
echo "cloud measurements after recovery: $C2 (delta $((C2-C1)), spool left: $LEFT)"

echo "== Part B: broker outage =="
python3 "$ROOT/ia/emu_apiary.py" --broker "$BROKER" --hives 5 --duration 40 --rate 1 --outage \
  >"$LOGS/emu_broker_outage.log" 2>&1
tail -1 "$LOGS/emu_broker_outage.log"

kill "$(cat /tmp/swarm_fog.pid)" "$(cat /tmp/swarm_cloud.pid)" 2>/dev/null
[ "$PG_STARTED" = 1 ] && docker rm -f "$PG_NAME" >/dev/null 2>&1
echo "== done; logs in $LOGS =="
