#!/bin/sh
# SwarmSense broker entrypoint (E5: authentication + ACL, optional TLS).
#
# The password file and the final configuration are generated at container
# start from environment variables, under /mosquitto/data (a writable volume):
# no secret is committed and the mounted config directory stays read-only.
#   MQTT_TLS_ENABLED=1 adds a TLS listener on 8883 using /mosquitto/certs
#   (ca.crt, server.crt, server.key; see deploy/gen-certs.sh).
# Everything the daemon reads is handed to the `mosquitto` user: the daemon
# drops to it at start and must be able to open its own password file and key.
set -e
umask 077
RUN=/mosquitto/data/run
mkdir -p "$RUN"
rm -f "$RUN/passwd" "$RUN"/*.crt "$RUN"/*.key "$RUN/acl"
cp /mosquitto/config/acl "$RUN/acl"                  # private copy: mosquitto refuses a world-readable ACL
mosquitto_passwd -b -c "$RUN/passwd" edge25    "${MOSQUITTO_EDGE_PASSWORD:?MOSQUITTO_EDGE_PASSWORD is required}"
mosquitto_passwd -b "$RUN/passwd"    fog25     "${MOSQUITTO_FOG_PASSWORD:?MOSQUITTO_FOG_PASSWORD is required}"
mosquitto_passwd -b "$RUN/passwd"    nodered25 "${MOSQUITTO_NODERED_PASSWORD:?MOSQUITTO_NODERED_PASSWORD is required}"

{
  echo "listener 1883"
  echo "protocol mqtt"
  echo "allow_anonymous false"
  echo "password_file $RUN/passwd"
  echo "acl_file $RUN/acl"
  if [ "${MQTT_TLS_ENABLED:-0}" = "1" ]; then
    for f in ca.crt server.crt server.key; do
      cp "/mosquitto/certs/$f" "$RUN/$f"       # private copy with the right owner
    done
    echo "listener 8883"
    echo "protocol mqtt"
    echo "cafile $RUN/ca.crt"
    echo "certfile $RUN/server.crt"
    echo "keyfile $RUN/server.key"
    echo "tls_version tlsv1.2"
  fi
} > "$RUN/mosquitto.conf"
chown -R mosquitto:mosquitto "$RUN"

echo "[mosquitto] password file generated for edge25/fog25/nodered25 (values from env); TLS ${MQTT_TLS_ENABLED:-0}"
exec mosquitto -c "$RUN/mosquitto.conf"
