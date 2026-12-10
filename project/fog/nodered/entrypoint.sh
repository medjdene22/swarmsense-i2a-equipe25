#!/bin/sh
# Node-RED entrypoint: materialize flows.json from the versioned template,
# substituting the MQTT broker password from the environment (never committed).
# NOTE: editor changes made in the running Node-RED are overwritten on restart
# (config-as-code). The *-dev default is a throwaway local-simulation password.
set -e
PW="${NODERED_MQTT_PASSWORD:-noderedpass-dev}"
sed "s/__NODERED_MQTT_PASSWORD__/${PW}/g" /opt/swarmsense_flow.json > /data/flows.json
# settings.js sets credentialSecret:false, so credentials are stored unencrypted
sed "s/__NODERED_MQTT_PASSWORD__/${PW}/g" /opt/flows_cred_template.json > /data/flows_cred.json
cp /opt/settings.js /data/settings.js
# the sqlite node does not create its table; do it here (idempotent)
node -e "const db=require('/data/node_modules/sqlite3').verbose(); const d=new db.Database('/data/fog.db'); d.serialize(()=>{d.run('CREATE TABLE IF NOT EXISTS measurements(ts INTEGER, hive TEXT, payload TEXT)',()=>d.close())});" \
  || echo "[nodered] WARNING: could not create measurements table (sqlite storage degraded)"
echo "[nodered] flows.json + flows_cred.json written (broker user nodered25, password from env)"
# --userDir /data is essential: the stock image defaults to ~/.node-red,
# which would ignore both the generated flows.json and the palette packages.
exec /usr/local/bin/docker-entrypoint.sh node-red --userDir /data
