#!/bin/bash
# SwarmSense - Tailscale Funnel: Wokwi-reachable own Fog broker (fallback path).
#
# Why: Wokwi-GUEST cannot reach a broker on this PC (localhost). Funnel exposes
# the local Docker Mosquitto on a public <node>.<tailnet>.ts.net TCP endpoint,
# so the simulated ESP32 can talk to OUR broker (auth+ACL) instead of a public one.
# The primary broker is the deployed server (deploy/deploy.sh, MQTT on public
# port 9521); this script is the alternative when that host is not available.
#
# ONE-TIME (interactive, needs your password):
#   sudo tailscale set --operator=$USER
# Then:
#   bash tailscale_funnel_test.sh              # TLS-terminated TCP (recommended)
#   MODE=raw bash tailscale_funnel_test.sh     # raw TCP forwarding (no TLS at edge)
#   RESET_AFTER=1 bash tailscale_funnel_test.sh
#
# SECURITY: Funnel = PUBLIC internet exposure of the broker port. This script
# only ever exposes the AUTHENTICATED compose Mosquitto (edge25/fog25), never an
# anonymous broker. Stop it after the demo:  tailscale funnel reset
set -u
cd "$(dirname "$0")/.." || exit 1                   # project/: the one compose file
MODE="${MODE:-tls-terminated}"
# 443 proven 2026-12-14 (Wokwi ESP32 + CA pinning + NTP-wait connects);
# 8883 to the funnel edge was unreachable from Wokwi and this LAN.
FUNNEL_PORT="${FUNNEL_PORT:-443}"
PY="${PYTHON:-python3}"

command -v tailscale >/dev/null || { echo "tailscale not installed"; exit 1; }
$PY -c "import paho.mqtt.client" 2>/dev/null || { echo "paho-mqtt missing: $PY -m pip install paho-mqtt"; exit 1; }

echo "== start own Mosquitto (auth+ACL) =="
docker compose up -d mosquitto || exit 1
sleep 3

LOCAL_PORT="$(grep -E '^MQTT_LOCAL_PORT=' .env 2>/dev/null | cut -d= -f2- | tr -d '\r')"
LOCAL_PORT="${LOCAL_PORT:-1885}"                    # compose default: plain MQTT on 127.0.0.1

echo "== enable Funnel ($MODE) :$FUNNEL_PORT -> localhost:$LOCAL_PORT =="
if [ "$MODE" = "raw" ]; then
  tailscale funnel --bg --yes --tcp "$FUNNEL_PORT" "localhost:$LOCAL_PORT" || {
    echo "Funnel failed. One-time fix: sudo tailscale set --operator=\$USER"; exit 1; }
else
  tailscale funnel --bg --yes --tls-terminated-tcp "$FUNNEL_PORT" "localhost:$LOCAL_PORT" || {
    echo "Funnel failed. One-time fix: sudo tailscale set --operator=\$USER"; exit 1; }
fi
tailscale funnel status

HOST=$(tailscale status --json | $PY -c "import sys,json;print(json.load(sys.stdin)['Self']['DNSName'].rstrip('.'))")
echo "== funnel host: $HOST:$FUNNEL_PORT =="

if [ "$MODE" = "raw" ]; then
  echo "== plain MQTT publish via funnel (edge25) =="
  HOST="$HOST" FUNNEL_PORT="$FUNNEL_PORT" $PY - <<'PYEOF'
import os, json, time, paho.mqtt.client as mqtt
h, p = os.environ["HOST"], int(os.environ["FUNNEL_PORT"])
c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="funnel-probe-raw")
c.username_pw_set("edge25", "edgepass-dev")
c.on_connect = lambda cl, u, f, rc, *a: print("funnel raw connect rc=", rc)
c.connect(h, p, keepalive=30); c.loop_start(); time.sleep(2)
c.publish("m2i2a/equipe25/edge/sensors", json.dumps({"ts": 1700000000000, "key": "hive-001", "w": 42.0}))
print("published via funnel (raw)"); time.sleep(2); c.disconnect()
PYEOF
else
  echo "== fetch funnel TLS chain (for ESP32 MQTT_CA) =="
  echo | openssl s_client -connect "$HOST:$FUNNEL_PORT" -servername "$HOST" -showcerts 2>/dev/null \
    | sed -n '/BEGIN CERTIFICATE/,/END CERTIFICATE/p' > /tmp/funnel_ca.pem
  # funnel chain ends at ISRG Root X2 cross-signed by Root X1 (not presented):
  # append the public root so verifiers (paho/BearSSL) can build the path
  [ -f /etc/ssl/certs/ISRG_Root_X1.pem ] && cat /etc/ssl/certs/ISRG_Root_X1.pem >> /tmp/funnel_ca.pem
  echo "chain saved to /tmp/funnel_ca.pem ($(grep -c 'BEGIN CERT' /tmp/funnel_ca.pem) certs incl. root)"
  echo "NOTE: if the hostname does not resolve locally, this LAN's DNS may NXDOMAIN *.ts.net;"
  echo "      use tailscale set --accept-dns=true for host-side probes (Wokwi DNS is unaffected)."
  echo "== TLS MQTT publish via funnel (edge25, CA-verified) =="
  HOST="$HOST" FUNNEL_PORT="$FUNNEL_PORT" $PY - <<'PYEOF'
import os, json, time, ssl, paho.mqtt.client as mqtt
h, p = os.environ["HOST"], int(os.environ["FUNNEL_PORT"])
c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="funnel-probe-tls")
c.username_pw_set("edge25", "edgepass-dev")
c.tls_set(ca_certs="/tmp/funnel_ca.pem", tls_version=ssl.PROTOCOL_TLS_CLIENT)
c.on_connect = lambda cl, u, f, rc, *a: print("funnel TLS connect rc=", rc)
c.connect(h, p, keepalive=30); c.loop_start(); time.sleep(3)
c.publish("m2i2a/equipe25/edge/sensors", json.dumps({"ts": 1700000000000, "key": "hive-001", "w": 42.0}))
print("published via funnel (TLS)"); time.sleep(2); c.disconnect()
PYEOF
  echo
  echo "== ESP32 config.h snippet (option D: own Fog via Tailscale Funnel) =="
  CA_ESC=$(awk 'BEGIN{ORS=""} {print} END{}' /tmp/funnel_ca.pem | sed 's/"/\\"/g' | awk '{printf "%s\\n", $0}')
  cat <<EOF
#define MQTT_HOST      "$HOST"
#define MQTT_PORT      $FUNNEL_PORT
#define MQTT_TLS       1
#define MQTT_USER      "edge25"
#define MQTT_PASSWORD  "edgepass-dev"   // dev default - change for real demo
// #define MQTT_CA "<paste lines of /tmp/funnel_ca.pem, each ending \\n>"
EOF
fi

echo
echo "Broker log tail (connections as edge25 via funnel should appear):"
docker compose logs mosquitto 2>/dev/null | grep -E "New client connected|not authorised" | tail -4
if [ "${RESET_AFTER:-0}" = "1" ]; then
  echo "== RESET_AFTER=1: disabling funnel =="
  tailscale funnel reset || sudo tailscale funnel reset
else
  echo "Funnel still ACTIVE (public). Stop after demo with: tailscale funnel reset"
fi
