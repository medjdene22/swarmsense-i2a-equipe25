#pragma once
// ---------------------------------------------------------------------------
// SwarmSense edge node – configuration TEMPLATE
// Copy to config.h (git-ignored) and fill in. NEVER commit credentials:
// Annex F.2 forbids passwords in publicly shared Wokwi projects.
// ---------------------------------------------------------------------------

// --- Wi-Fi (Wokwi simulation) ---------------------------------------------
#define WIFI_SSID    "Wokwi-GUEST"
#define WIFI_PASS    ""
#define WIFI_CHANNEL 6            // pin channel 6: much faster connect in Wokwi

// --- MQTT (Annex F.4) ------------------------------------------------------
// Decision (2026-12-19): the deployed, graded path is Option C below (own
// Mosquitto on the project server, TLS 9521, written by
// deploy/render_config_h.py). Option A remains only as the template default,
// so the public Wokwi project runs its replay with no secrets (Annex F.2).
//
// Option A – public broker (template default; quick tests, no security proof):
//   broker.emqx.io:1883, plain TCP, anonymous. Works out-of-the-box in Wokwi
//   with the empty user/password below – no secrets required.
//
// Option C – own Mosquitto (fog/mosquitto) on the project server, through its
//   public TLS port [RECOMMENDED: the graded security proof, Annex F.4 option C].
//   The broker password lives only in the private config.h:
//     #define MQTT_HOST "ssh.alpha.openscaler.net"
//     #define MQTT_PORT 9521
//     #define MQTT_TLS 1
//     #define MQTT_USER "edge25"
//     #define MQTT_PASSWORD "<MOSQUITTO_EDGE_PASSWORD from the server .env>"
//     #define MQTT_CA "-----BEGIN CERTIFICATE-----\n...\n-----END CERTIFICATE-----\n"
//   (deploy/render_config_h.py writes this block from the server's CA certificate)
#define MQTT_HOST      "broker.emqx.io"
#define MQTT_PORT      1883
#define MQTT_TLS       0           // 1 only with MQTT_CA (own broker, TLS)
#define MQTT_USER      ""          // empty = anonymous (option A)
#define MQTT_PASSWORD  ""          // empty = anonymous (option A)
#define MQTT_CLIENT_ID "esp32-equipe25-edge"
#define HIVE_ID        "hive-001"  // this node's hive id (Fog peer grouping)

// --- Team topic prefix (mandatory, Annex F.2) ------------------------------
#define TEAM_PREFIX  "m2i2a/equipe25"

#define TOPIC_TELEMETRY TEAM_PREFIX "/edge/sensors"     // raw sample heartbeat
#define TOPIC_VERDICT   TEAM_PREFIX "/edge/verdict"     // window features + Edge decision
#define TOPIC_ALERT     TEAM_PREFIX "/edge/alerts"      // retained explainable alert
#define TOPIC_CMD_MODEL TEAM_PREFIX "/edge/commande/model"   // retained OTA-sim

// --- Behaviour -------------------------------------------------------------
#ifndef REPLAY_MODE
#define REPLAY_MODE 1     // 1 = replay test_data.h and print accuracy [M] (default)
#endif                     // 0 = live sensors + MQTT  (pio run -e live)
