#!/usr/bin/env bash
# Regenerate the public Wokwi upload folder from edge/wokwi/.
# It carries NO secret: config.h is the template (config.example.h), so the
# public project runs the replay and cannot log in to the broker (Annex F.2).
#
# Usage: bash 03_Simulation/sync_wokwi_upload.sh     (run from anywhere)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SRC="$ROOT/edge/wokwi"
DST="$ROOT/03_Simulation/wokwi_upload"

mkdir -p "$DST"
for f in swarmsense_edge.ino model.h test_data.h diagram.json libraries.txt; do
  cp "$SRC/$f" "$DST/$f"
done
cp "$SRC/config.example.h" "$DST/config.h"

# refuse to publish anything that looks like a credential (commented lines in
# the template, e.g. the "// #define MQTT_PASSWORD <...>" example, are not)
if grep -n -E '^[[:space:]]*#define +MQTT_PASSWORD +"[^"]+' "$DST/config.h"; then
  echo "config.example.h holds a broker password: not publishing" >&2
  exit 1
fi
echo "wrote $DST:"
ls -1 "$DST"
