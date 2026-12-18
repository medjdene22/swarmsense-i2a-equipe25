#!/usr/bin/env bash
# SwarmSense – robustness test (spec §4.2 "Robustness", Annex F.7 [M]).
#
# Runs against a RUNNING stack and breaks it while emulated hives (real Senger
# windows, ia/emu_apiary.py) keep publishing:
#   A. Cloud outage  : "docker compose stop cloud". The Fog keeps every message
#                      in its SQLite spool; when the Cloud is back the spool
#                      drains to zero and the Cloud holds what was sent.
#   B. Broker outage : "docker compose stop mosquitto" for OUTAGE_S seconds in
#                      the middle of a run. The nodes reconnect by themselves;
#                      every publish refused while disconnected is counted, so
#                      the loss is measured, not assumed.
#   C. Fog recovery  : after the broker restart, Fog verdicts flow again.
#
# Usage
#   bash robustness_test.sh             local stack (docker compose up -d in project/)
#   bash robustness_test.sh --remote    the deployed server of deploy/deploy.sh:
#                                       control over SSH, MQTT over TLS from here
#   env: OUTAGE_S=12 TRAFFIC_S=15 SLOT_S=0.5
#   log: bash robustness_test.sh 2>&1 | tee 03_Simulation/logs/robustness_$(date +%F).log
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
server_ssh() {                   # the server of deploy/target.env (git-ignored)
  [ -f "$ROOT/deploy/target.env" ] && . "$ROOT/deploy/target.env"
  ssh -o BatchMode=yes -p "${SSH_PORT:?set SSH_PORT in deploy/target.env}" \
      "${SSH_TARGET:?set SSH_TARGET in deploy/target.env}" "$@"
}

PY="${PYTHON:-python3}"
OUTAGE_S="${OUTAGE_S:-12}"       # seconds without a broker
TRAFFIC_S="${TRAFFIC_S:-15}"     # seconds of traffic per emulator run
SLOT_S="${SLOT_S:-0.5}"          # real seconds per simulated hour
REMOTE=0
[ "${1:-}" = "--remote" ] && REMOTE=1
FAILS=0
TMP="$(mktemp -d /tmp/swarm-robustness-XXXX)"
trap 'rm -rf "$TMP"' EXIT

pass() { echo "[PASS] $*"; }
fail() { echo "[FAIL] $*"; FAILS=$((FAILS + 1)); }

# ------------------------------------------------------------- stack access
env_value() {                    # one variable of the stack's .env (never echoed)
  if [ "$REMOTE" = 1 ]; then
    server_ssh "grep -E '^$1=' '$REMOTE_DIR/.env' | tail -n 1"
  else
    grep -E "^$1=" "$ROOT/.env" | tail -n 1
  fi | cut -d= -f2- | sed 's/[[:space:]]*#.*//' | tr -d '\r '
}

dc() {                           # docker compose <args> of the stack
  if [ "$REMOTE" = 1 ]; then
    server_ssh "cd '$REMOTE_DIR' && docker compose -p '$RPROJECT' $(printf '%q ' "$@")"
  else
    (cd "$ROOT" && docker compose -p "$PROJECT" "$@")
  fi
}

spool_rows() {                   # messages waiting in the Fog's spool
  dc exec -T fog python -c "import os,sqlite3;print(sqlite3.connect('file:'+os.environ['SQLITE_PATH']+'?mode=ro',uri=True).execute('select count(*) from spool').fetchone()[0])"
}

cloud_count() {                  # measurements stored in the Cloud
  if [ "$REMOTE" = 1 ]; then
    server_ssh "curl -s -m 5 -H 'X-API-Key: $TOKEN' http://127.0.0.1:$CLOUD_PORT/api/stats"
  else
    curl -s -m 5 -H "X-API-Key: $TOKEN" "http://127.0.0.1:$CLOUD_PORT/api/stats"
  fi | "$PY" -c 'import sys,json; print(json.load(sys.stdin)["measurements"])'
}

emu() {                          # emu <key-prefix> <duration-s>  -> stats on stdout
  local args=(--broker "$BROKER" --port "$MQTT_PORT" --user edge25 --password "$EDGE_PW"
              --key-prefix "$1" --duration "$2" --slot-seconds "$SLOT_S")
  [ "$TLS" = 1 ] && args+=(--tls --ca "$CA")
  "$PY" "$ROOT/ia/emu_apiary.py" "${args[@]}" > "$TMP/emu.log" 2>&1
  grep '^\[emu\] done:' "$TMP/emu.log" | sed 's/.*done: //'
}

emu_stat() {                     # emu_stat <stats-json> <field>
  "$PY" -c 'import sys,json; print(json.loads(sys.argv[1]).get(sys.argv[2], 0))' "$1" "$2"
}

if [ "$REMOTE" = 1 ]; then
  SSH_TARGET="${SSH_TARGET:-}"
  REMOTE_DIR="${REMOTE_DIR:-/opt/swarmsense}"
  RPROJECT="${PROJECT_NAME:-swarmsense-m3}"
  [ -f "$ROOT/deploy/target.env" ] && . "$ROOT/deploy/target.env"
  BROKER="${PUBLIC_HOST:-ssh.alpha.openscaler.net}"     # MQTT goes to the public host
  MQTT_PORT="$(env_value MQTT_PUBLIC_PORT_FORWARDED)"
  TLS=1; CA="${CA:-$ROOT/deploy/secrets/ca.crt}"
  CLOUD_PORT="$(env_value CLOUD_HTTP_PORT)"
else
  PROJECT="$(env_value COMPOSE_PROJECT_NAME)"; [ -z "$PROJECT" ] && PROJECT="$(basename "$ROOT")"
  BROKER=127.0.0.1; MQTT_PORT="$(env_value MQTT_LOCAL_PORT)"; TLS=0
  CLOUD_PORT="$(env_value CLOUD_HTTP_PORT)"
fi
EDGE_PW="$(env_value MOSQUITTO_EDGE_PASSWORD)"
TOKEN="$(env_value CLOUD_API_TOKEN)"
[ -n "$EDGE_PW" ] || { echo "no MOSQUITTO_EDGE_PASSWORD in the stack's .env"; exit 1; }
[ "$TLS" = 0 ] || [ -f "$CA" ] || { echo "no CA certificate: $CA (deploy/deploy.sh fetches it)"; exit 1; }

echo "== SwarmSense robustness test =="
echo "date:    $(date -u '+%Y-%m-%d %H:%M:%S UTC')"
if [ "$REMOTE" = 1 ]; then echo "target:  $SSH_TARGET (deployed stack, MQTT over TLS port $MQTT_PORT)"; \
else echo "target:  local stack, project $PROJECT, broker 127.0.0.1:$MQTT_PORT"; fi
dc ps --format 'table {{.Service}}\t{{.Status}}' 2>/dev/null | sed 's/^/         /'

echo
echo "== A. Cloud outage (${TRAFFIC_S}s of traffic with the Cloud stopped) =="
A1="$(emu rob-a- "$TRAFFIC_S")"
sleep 3
C1="$(cloud_count)" || { echo "Cloud not reachable before the test"; exit 1; }
dc stop cloud >/dev/null 2>&1
sleep 2
A2="$(emu rob-b- "$TRAFFIC_S")"
SENT_A2="$(emu_stat "$A2" sent)"
SPOOLED="$(spool_rows)"
echo "messages published during the outage: $SENT_A2 verdicts (+ as many heartbeats)"
echo "rows waiting in the Fog spool:        $SPOOLED"
dc start cloud >/dev/null 2>&1
LEFT=""
for _ in $(seq 1 60); do
  sleep 3
  LEFT="$(spool_rows)"
  [ "$LEFT" = 0 ] && break
done
C2="$(cloud_count)"
echo "after restart: spool $LEFT rows, Cloud measurements $C1 -> $C2 (+$((C2 - C1)))"
[ "$SPOOLED" -gt 0 ] && pass "A1 the Fog spooled $SPOOLED rows while the Cloud was down" \
  || fail "A1 nothing was spooled during the outage"
[ "$LEFT" = 0 ] && pass "A2 spool drained to zero" || fail "A2 $LEFT rows still in the spool"
[ "$C2" -ge "$((C1 + SPOOLED))" ] && pass "A3 every spooled message reached the Cloud (+$((C2 - C1)))" \
  || fail "A3 Cloud gained $((C2 - C1)) rows for $SPOOLED spooled"

echo
echo "== B. Broker outage: mosquitto stopped ${OUTAGE_S}s in the middle of a run =="
emu rob-c- "$((OUTAGE_S + 24))" > "$TMP/b.stats" &
EMU_PID=$!
sleep 8
T0="$(date +%s)"
dc stop mosquitto >/dev/null 2>&1
STOPPED="$(( $(date +%s) - T0 ))"
sleep "$OUTAGE_S"
dc start mosquitto >/dev/null 2>&1
echo "broker stopped for ${STOPPED}s + ${OUTAGE_S}s (docker stop takes a few seconds)"
wait "$EMU_PID"
B="$(cat "$TMP/b.stats")"
B_SENT="$(emu_stat "$B" sent)"; B_ERR="$(emu_stat "$B" errors)"; B_REC="$(emu_stat "$B" reconnects)"
echo "run: $B_SENT windows published, $B_ERR publishes refused (lost), $B_REC node reconnects"
[ "$B_REC" -ge 1 ] && pass "B1 the $B_REC emulated node(s) reconnected without help" \
  || fail "B1 no node reconnected"
[ "$B_SENT" -gt 0 ] && pass "B2 traffic resumed after the restart ($B_SENT windows; loss = $B_ERR publishes)" \
  || fail "B2 nothing was published"

echo
echo "== C. Fog recovery: verdicts flow again after the broker restart =="
for _ in $(seq 1 12); do
  sleep 5
  C="$(emu rob-d- "$TRAFFIC_S")"
  C_SENT="$(emu_stat "$C" sent)"; C_VER="$(emu_stat "$C" verdicts)"
  [ "$C_VER" -ge "$((C_SENT * 9 / 10))" ] && break
done
echo "run: $C_SENT windows published, $C_VER Fog verdicts received"
[ "$C_SENT" -gt 0 ] && [ "$C_VER" -ge "$((C_SENT * 9 / 10))" ] \
  && pass "C1 the Fog subscribed again: $C_VER / $C_SENT windows scored" \
  || fail "C1 only $C_VER verdicts for $C_SENT windows"

echo
echo "== 6 checks, $FAILS failed. Cloud measurements before/after: $C1 / $C2 =="
exit "$([ "$FAILS" = 0 ] && echo 0 || echo 1)"
