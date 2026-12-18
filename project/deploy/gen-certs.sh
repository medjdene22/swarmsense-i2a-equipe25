#!/bin/sh
# Private CA + broker certificate for MQTT over TLS.
#
# The broker is reached through a forwarded public hostname that is not ours,
# so no public certificate authority can issue for it. We run our own CA and
# pin it in every client instead:
#   firmware      MQTT_CA in config.h (deploy/render_config_h.py)
#   Python tools  --ca ca.crt
#   mosquitto_sub --cafile ca.crt
# The ESP32 checks the certificate against MQTT_HOST, so the server
# certificate carries the public hostname as its subjectAltName.
#
# Usage: sh gen-certs.sh <out-dir> <public-hostname> [mosquitto-uid]
set -eu
OUT="$1"
HOST="$2"
MOSQ_UID="${3:-1883}"          # user "mosquitto" in the eclipse-mosquitto image
mkdir -p "$OUT"
cd "$OUT"
if [ -f ca.key ] && [ -f server.crt ]; then
  echo "certificates already exist in $OUT (nothing done)"
  exit 0
fi
openssl req -x509 -newkey rsa:4096 -sha256 -days 3650 -nodes \
  -keyout ca.key -out ca.crt -subj "/CN=SwarmSense Private CA" \
  -addext "basicConstraints=critical,CA:TRUE" \
  -addext "keyUsage=critical,keyCertSign,cRLSign"
openssl req -newkey rsa:2048 -sha256 -nodes \
  -keyout server.key -out server.csr -subj "/CN=$HOST"
printf "subjectAltName=DNS:%s\nbasicConstraints=CA:FALSE\nextendedKeyUsage=serverAuth\n" "$HOST" > san.ext
openssl x509 -req -in server.csr -CA ca.crt -CAkey ca.key -CAcreateserial \
  -days 825 -sha256 -extfile san.ext -out server.crt
rm -f server.csr san.ext ca.srl
chmod 600 ca.key server.key
chmod 644 ca.crt server.crt
# the broker (not root) must read the key and walk to it
chmod 755 "$OUT"
chown "$MOSQ_UID:$MOSQ_UID" server.key ca.crt server.crt 2>/dev/null || true
chmod 640 server.key
echo "wrote $OUT/{ca.crt,ca.key,server.crt,server.key} for $HOST"
openssl x509 -in server.crt -noout -subject -enddate -ext subjectAltName
