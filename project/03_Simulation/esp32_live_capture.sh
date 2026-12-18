#!/usr/bin/env bash
# SwarmSense – ESP32 live proof (Annex F.6, device leg; spec 4.2 end-to-end).
#
# The simulator in the cloud must reach the broker, so the "live" firmware runs
# against the deployed server, not against localhost. Steps:
#   1. build the `live` firmware (edge/wokwi/platformio.ini) and keep its sizes
#   2. record every MQTT message of the team prefix with a second client
#   3. run the firmware in Wokwi for SECONDS and record its serial monitor
#   4. join both sides: what the device published, what came back, how fast
# Result: 03_Simulation/logs/esp32_live_<date>.log
#
# Needs: PlatformIO (pio), wokwi-cli ($WOKWI_CLI, default tmp/tmp/bin/wokwi-cli),
# the Wokwi token in tmp/tmp/wokwi_token.txt ($WOKWI_TOKEN_FILE) - never printed,
# the broker's CA (deploy/secrets/ca.crt) and the private edge/wokwi/config.h
# written for this broker by deploy/render_config_h.py.
#
#   bash esp32_live_capture.sh [--seconds 180] [--broker HOST] [--port 9521]
#                              [--ca FILE] [--password-file FILE]
#   Without --password-file the fog25 password is read from the server's .env
#   over SSH (same target as deploy/deploy.sh).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
server_ssh() {                   # the server of deploy/target.env (git-ignored)
  [ -f "$ROOT/deploy/target.env" ] && . "$ROOT/deploy/target.env"
  ssh -o BatchMode=yes -p "${SSH_PORT:?set SSH_PORT in deploy/target.env}" \
      "${SSH_TARGET:?set SSH_TARGET in deploy/target.env}" "$@"
}

EDGE="$ROOT/edge/wokwi"
LOGS="$ROOT/03_Simulation/logs"
PY="${PYTHON:-python3}"
PIO="${PIO:-$HOME/.platformio/penv/bin/pio}"
WOKWI_CLI="${WOKWI_CLI:-$ROOT/../tmp/tmp/bin/wokwi-cli}"
TOKEN_FILE="${WOKWI_TOKEN_FILE:-$ROOT/../tmp/tmp/wokwi_token.txt}"
BROKER="${PUBLIC_HOST:-ssh.alpha.openscaler.net}"
PORT=9521
CA="$ROOT/deploy/secrets/ca.crt"
SECONDS_RUN=180
PASSWORD_FILE=""
while [ $# -gt 0 ]; do
  case "$1" in
    --seconds) SECONDS_RUN="$2"; shift 2 ;;
    --broker) BROKER="$2"; shift 2 ;;
    --port) PORT="$2"; shift 2 ;;
    --ca) CA="$2"; shift 2 ;;
    --password-file) PASSWORD_FILE="$2"; shift 2 ;;
    *) echo "unknown argument $1"; exit 2 ;;
  esac
done
TMP="$(mktemp -d /tmp/swarm-esp32-XXXX)"
trap 'rm -rf "$TMP"' EXIT
mkdir -p "$LOGS"
STAMP="$(date +%F)"
LOG="$LOGS/esp32_live_$STAMP.log"

for f in "$PIO" "$WOKWI_CLI" "$TOKEN_FILE" "$CA" "$EDGE/config.h"; do
  [ -e "$f" ] || { echo "missing: $f"; exit 1; }
done
grep -q "#define MQTT_HOST      \"$BROKER\"" "$EDGE/config.h" \
  || { echo "edge/wokwi/config.h targets another broker; run deploy/render_config_h.py for $BROKER"; exit 1; }
if [ -z "$PASSWORD_FILE" ]; then
  server_ssh "grep -E '^MOSQUITTO_FOG_PASSWORD=' /opt/swarmsense/.env | cut -d= -f2-" > "$TMP/fog.pass"
  PASSWORD_FILE="$TMP/fog.pass"
fi

echo "== 1. build (live)"
(cd "$EDGE" && "$PIO" run -e live) > "$TMP/build.log" 2>&1 || { tail -n 30 "$TMP/build.log"; exit 1; }
grep -E "RAM:|Flash:" "$TMP/build.log" | sed 's/^ *//' > "$TMP/size.txt"
cat "$TMP/size.txt"

echo "== 2. MQTT capture on m2i2a/equipe25/# ($BROKER:$PORT)"
"$PY" "$ROOT/03_Simulation/mqtt_capture.py" --broker "$BROKER" --port "$PORT" \
  --tls --ca "$CA" --user fog25 --password-file "$PASSWORD_FILE" \
  --seconds "$((SECONDS_RUN + 15))" --out "$TMP/capture.jsonl" > "$TMP/capture.status" &
CAPTURE_PID=$!
sleep 5                                   # let the capture client connect first

echo "== 3. Wokwi simulation for ${SECONDS_RUN}s"
(cd "$EDGE" && WOKWI_CLI_TOKEN="$(cat "$TOKEN_FILE")" "$WOKWI_CLI" . \
   --elf .pio/build/live/firmware.elf --timeout "$((SECONDS_RUN * 1000))") > "$TMP/serial.log" 2>&1 \
   || echo "(wokwi-cli exit $?)"
wait "$CAPTURE_PID"
cat "$TMP/capture.status"

echo "== 4. both sides of the link"
"$PY" - "$TMP/capture.jsonl" "$TMP/serial.log" > "$TMP/summary.txt" <<'PYEOF'
import json, sys
from collections import Counter

rows = [json.loads(line) for line in open(sys.argv[1]) if line.strip()]
topics = Counter(r["topic"].rsplit("/", 2)[-2] + "/" + r["topic"].rsplit("/", 1)[-1] for r in rows)
print(f"MQTT messages seen: {len(rows)}")
for k in sorted(topics):
    print(f"  {k:16s} {topics[k]}")
edge = {(r["payload"].get("key"), r["payload"].get("ts")): r["t"] for r in rows
        if r["topic"].endswith("/edge/verdict")}
fog = {(r["payload"].get("key"), r["payload"].get("ts")): r["t"] for r in rows
       if r["topic"].endswith("/fog/verdict")}
lat = sorted((fog[k] - t) * 1000 for k, t in edge.items() if k in fog)
if lat:
    print(f"Edge verdict -> Fog verdict on the same window: n={len(lat)}, median {lat[len(lat)//2]:.0f} ms, "
          f"max {lat[-1]:.0f} ms  [M]")
else:
    print("no Edge verdict was answered by the Fog")
for r in rows:
    if r["topic"].endswith("/edge/verdict"):
        p = r["payload"]
        print("  last Edge verdict:", json.dumps({k: p[k] for k in ("key", "cls", "abnormal", "n_trees", "escalate") if k in p}))
    if r["topic"].endswith("/fog/verdict"):
        p = r["payload"]
        print("  last Fog verdict :", json.dumps({k: p.get(k) for k in ("key", "fog_class", "fog_score", "fog_alert", "model")}))
serial = open(sys.argv[2], errors="replace").read().splitlines()
keep = [l for l in serial if l.startswith(("[wifi]", "[mqtt]", "[com] mqtt", "[com] tx", "[infer]", "[com] config"))]
print(f"serial lines of interest: {len(keep)} (showing the first 40)")
for l in keep[:40]:
    print("  " + l)
PYEOF
cat "$TMP/summary.txt"

{
  echo "# SwarmSense ESP32 live capture (Wokwi, REPLAY_MODE=0) - generated by esp32_live_capture.sh"
  echo "# date:   $(date -u '+%Y-%m-%d %H:%M:%S UTC')"
  echo "# broker: $BROKER:$PORT (MQTT over TLS, private CA)"
  echo "# build:  $(tr '\n' ' ' < "$TMP/size.txt")"
  echo "# firmware sha256: $(sha256sum "$EDGE/.pio/build/live/firmware.bin" | cut -d' ' -f1)"
  echo "# wokwi:  $("$WOKWI_CLI" --version 2>/dev/null | head -n 1)"
  echo "# command: wokwi-cli . --elf .pio/build/live/firmware.elf --timeout $((SECONDS_RUN * 1000))"
  echo "# ==========================================================================="
  cat "$TMP/summary.txt"
  echo
  echo "--- device serial monitor ---"
  cat "$TMP/serial.log"
} > "$LOG"
echo "wrote $LOG"
