#!/bin/bash
# E5 evidence run: private EMQX Cloud broker over TLS (Annex F.4 option B).
# Credentials are read from an env file OUTSIDE the repo (never committed):
#   default <workspace>/tmp/tmp/emqx_env.sh
#   override: EMQX_ENV=/path/to/emqx_env.sh bash emqx_tls_test.sh
# The env file must export MQTT_HOST, MQTT_PORT, MQTT_TLS, MQTT_CA_FILE,
# MQTT_USER, MQTT_PASSWORD (values are never echoed or logged here).
# Logs: 03_Simulation/logs/emqx_*.log
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LOGS="$ROOT/03_Simulation/logs"
ENVF="${EMQX_ENV:-$ROOT/../tmp/tmp/emqx_env.sh}"
if [ ! -f "$ENVF" ]; then
  echo "ERROR: EMQX env file not found: $ENVF" >&2
  echo "       Set EMQX_ENV=/path/to/emqx_env.sh exporting MQTT_HOST, MQTT_PORT," >&2
  echo "       MQTT_TLS, MQTT_CA_FILE, MQTT_USER, MQTT_PASSWORD." >&2
  exit 1
fi
# shellcheck disable=SC1090
. "$ENVF"
for v in MQTT_HOST MQTT_PORT MQTT_TLS MQTT_CA_FILE MQTT_USER MQTT_PASSWORD; do
  if [ -z "${!v:-}" ]; then
    echo "ERROR: $v is missing or empty in $ENVF" >&2
    exit 1
  fi
done
mkdir -p "$LOGS"
rm -f /tmp/cloud_emqx.db /tmp/fog_emqx.db

(cd "$ROOT/cloud" && CLOUD_DB=/tmp/cloud_emqx.db exec python3 -m uvicorn app:app --port 8000 >"$LOGS/emqx_cloud.log" 2>&1) &
CLOUD_PID=$!
sleep 3

(cd "$ROOT/fog/fog" && exec python3 service.py >"$LOGS/emqx_fog.log" 2>&1) &
FOG_PID=$!
sleep 5

python3 "$ROOT/ia/emu_apiary.py" --broker "$MQTT_HOST" --tls --ca "$MQTT_CA_FILE" \
  --user "$MQTT_USER" --password "$MQTT_PASSWORD" --hives 5 --duration 15 --rate 1 \
  >"$LOGS/emqx_emu.log" 2>&1
sleep 3

echo "=== fog log:"
head -10 "$LOGS/emqx_fog.log"
echo "=== emu result:"
tail -1 "$LOGS/emqx_emu.log"
echo "=== cloud stats:"
curl -s --max-time 5 http://127.0.0.1:8000/api/stats
echo
kill "$FOG_PID" "$CLOUD_PID" 2>/dev/null
echo "=== evidence run done"
