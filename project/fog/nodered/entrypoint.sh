#!/bin/sh
# Node-RED entrypoint: render flows.json, flows_cred.json and settings.js from
# the environment (see render.js), then start Node-RED with /data as the user
# directory. Editor changes made in the running instance are overwritten on
# restart: the versioned flow is the source of truth.
set -e
: "${NODERED_MQTT_PASSWORD:?NODERED_MQTT_PASSWORD is required}"
node /opt/render.js
# --userDir /data is essential: the stock image defaults to ~/.node-red,
# which would ignore both the generated flows.json and the palette packages.
exec /usr/local/bin/docker-entrypoint.sh node-red --userDir /data
