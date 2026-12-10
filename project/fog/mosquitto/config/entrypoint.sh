#!/bin/sh
# SwarmSense fog broker entrypoint (E5: authentication + ACL).
#
# Generates the Mosquitto password file at container start from environment
# variables, so NO password is committed to the repository (Annex F.2).
# The *-dev defaults exist only so the local simulation stack starts
# out-of-the-box; they are throwaway credentials for a broker bound to
# localhost. Set MOSQUITTO_*_PASSWORD to real secrets before exposing 1883.
set -e
PASS=/mosquitto/config/passwd
rm -f "$PASS"   # idempotent across container restarts (-c refuses existing files)
mosquitto_passwd -b -c "$PASS" edge25    "${MOSQUITTO_EDGE_PASSWORD:-edgepass-dev}"
mosquitto_passwd -b "$PASS"    fog25     "${MOSQUITTO_FOG_PASSWORD:-fogpass-dev}"
mosquitto_passwd -b "$PASS"    nodered25 "${MOSQUITTO_NODERED_PASSWORD:-noderedpass-dev}"
# mosquitto drops privileges to its own user before reading the password file
chown mosquitto:mosquitto "$PASS" && chmod 600 "$PASS"
# config + ACL contain no secrets but must be readable by that user even if
# the host checkout has restrictive (0600) file modes
chmod 644 /mosquitto/config/mosquitto.conf /mosquitto/config/acl
chown mosquitto:mosquitto /mosquitto/config/mosquitto.conf /mosquitto/config/acl
echo "[mosquitto] password file generated for edge25/fog25/nodered25 (values from env)"
exec mosquitto -c /mosquitto/config/mosquitto.conf
