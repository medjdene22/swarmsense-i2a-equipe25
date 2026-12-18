#!/usr/bin/env bash
# SwarmSense – broker security test against the deployed server (spec 4.2
# "Security", Annex F.7): the public MQTT port in isolation.
#
#   T1 the public port speaks TLS with the private CA (openssl verify)
#   A1 anonymous login is refused                      (broker_acl_test.py)
#   A2 edge25 may publish edge/#   A3 but never fog/#
#   A4 fog25 may publish fog/#
#   T5 the plain MQTT listener is not reachable from outside
#
# Usage:  bash server_tls_test.sh [--broker HOST] [--port 9521] [--ca FILE]
#   defaults: deploy/deploy.sh values. The two broker passwords are read from
#   the server's .env over SSH and never printed.
#   log: bash server_tls_test.sh 2>&1 | tee 03_Simulation/logs/server_tls_$(date +%F).log
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
server_ssh() {                   # the server of deploy/target.env (git-ignored)
  [ -f "$ROOT/deploy/target.env" ] && . "$ROOT/deploy/target.env"
  ssh -o BatchMode=yes -p "${SSH_PORT:?set SSH_PORT in deploy/target.env}" \
      "${SSH_TARGET:?set SSH_TARGET in deploy/target.env}" "$@"
}

PY="${PYTHON:-python3}"
BROKER="${PUBLIC_HOST:-ssh.alpha.openscaler.net}"
PORT=9521
CA="$ROOT/deploy/secrets/ca.crt"
PLAIN_PORT="${PLAIN_PORT:-1883}"
while [ $# -gt 0 ]; do
  case "$1" in
    --broker) BROKER="$2"; shift 2 ;;
    --port) PORT="$2"; shift 2 ;;
    --ca) CA="$2"; shift 2 ;;
    *) echo "unknown argument $1"; exit 2 ;;
  esac
done
TMP="$(mktemp -d /tmp/swarm-tls-XXXX)"
trap 'rm -rf "$TMP"' EXIT
CHECKS="$TMP/checks.txt"
: > "$CHECKS"
pass() { echo "[PASS] $*" | tee -a "$CHECKS"; }
fail() { echo "[FAIL] $*" | tee -a "$CHECKS"; }

echo "== SwarmSense broker security test =="
echo "# date:   $(date -u '+%Y-%m-%d %H:%M:%S UTC')"
echo "# target: $BROKER:$PORT (MQTT over TLS)"
[ -f "$CA" ] || { echo "missing CA: $CA (deploy/deploy.sh fetches it)"; exit 1; }

echo
echo "== T1. TLS on the public port, certificate signed by the private CA"
if echo | openssl s_client -connect "$BROKER:$PORT" -servername "$BROKER" -CAfile "$CA" \
     -verify_return_error > "$TMP/s_client.txt" 2>&1; then
  pass "T1 TLS handshake verified against the pinned CA"
else
  fail "T1 TLS handshake failed: $(grep -i 'verify\|error' "$TMP/s_client.txt" | tail -n 2)"
fi
grep -E "^subject=|^issuer=|Protocol|Cipher" "$TMP/s_client.txt" | sed 's/^ *//' | sed 's/^/         /'

echo
echo "== A1-A4. Authentication and topic ACL"
server_ssh "grep -E '^MOSQUITTO_(EDGE|FOG)_PASSWORD=' /opt/swarmsense/.env" \
  | sed -n 's/^MOSQUITTO_EDGE_PASSWORD=//p' > "$TMP/edge.pass"
server_ssh "grep -E '^MOSQUITTO_FOG_PASSWORD=' /opt/swarmsense/.env" | sed -n 's/^MOSQUITTO_FOG_PASSWORD=//p' > "$TMP/fog.pass"
if [ ! -s "$TMP/edge.pass" ] || [ ! -s "$TMP/fog.pass" ]; then
  echo "could not read the broker passwords on the server"; exit 1
fi
"$PY" "$ROOT/03_Simulation/broker_acl_test.py" --broker "$BROKER" --port "$PORT" --tls --ca "$CA" \
  --edge-password-file "$TMP/edge.pass" --fog-password-file "$TMP/fog.pass" | tee -a "$CHECKS"

echo
echo "== T5. Plain MQTT ($PLAIN_PORT) must not be reachable from outside"
if timeout 6 bash -c "echo > /dev/tcp/$BROKER/$PLAIN_PORT" 2>/dev/null; then
  fail "T5 port $PLAIN_PORT is reachable from outside"
else
  pass "T5 port $PLAIN_PORT is not reachable from outside"
fi

P="$(grep -c '^\[PASS\]' "$CHECKS")"
F="$(grep -c '^\[FAIL\]' "$CHECKS")"
echo
echo "== $P of $((P + F)) checks passed =="
[ "$F" = 0 ]
