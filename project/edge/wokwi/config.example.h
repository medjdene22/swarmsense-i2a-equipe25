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
// Three broker options – pick ONE; the active defines below are option A.
//
// Option A – public broker (DEFAULT; quick tests, no security proof):
//   broker.emqx.io:1883, plain TCP, anonymous. Works out-of-the-box in Wokwi
//   with the empty user/password below – no secrets required.
//
// Option B – EMQX Cloud / HiveMQ Cloud free tier: TLS + user/pass
//   [RECOMMENDED for the graded security proof, Annex F.4 option B].
//   Change the default defines below to:
//     #define MQTT_HOST "your-instance.your-region.example.com" // from the cloud dashboard
//     #define MQTT_PORT 8883
//     #define MQTT_TLS 1            // (you must change the 0 below to 1)
//     #define MQTT_USER "your-user"
//     #define MQTT_PASSWORD "your-password"
//     #define MQTT_CA "-----BEGIN CERTIFICATE-----\n...server chain...\n-----END CERTIFICATE-----\n"
//   (fetch the chain with: openssl s_client -connect HOST:8883 -showcerts)
//
// Option C – own Mosquitto (fog/mosquitto/config) via tunnel:
//   allow_anonymous false + password_file + acl_file (ACL evidence).
//
// NOTE: swarmsense_edge.ino now gates TLS with "#if MQTT_TLS" (value checked,
// with a safe #ifndef default of 0). Keep MQTT_TLS 0 for option A (plain TCP);
// set 1 together with MQTT_CA for option B.
#define MQTT_HOST      "broker.emqx.io"
#define MQTT_PORT      1883
#define MQTT_TLS       0           // 1 only for option B, WITH MQTT_CA below
#define MQTT_USER      ""          // empty = anonymous (option A)
#define MQTT_PASSWORD  ""          // empty = anonymous (option A)
#define MQTT_CLIENT_ID "esp32-equipe25-edge"
#define HIVE_ID        "hive-001"  // this node's hive id (Fog peer grouping)

// --- Team topic prefix (mandatory, Annex F.2) ------------------------------
#define TEAM_PREFIX  "m2i2a/equipe25"

#define TOPIC_TELEMETRY TEAM_PREFIX "/edge/sensors"
#define TOPIC_ALERT     TEAM_PREFIX "/edge/alerts"
#define TOPIC_ESCALATE  TEAM_PREFIX "/edge/escalate"
#define TOPIC_CMD_MODEL TEAM_PREFIX "/edge/commande/model"   // retained OTA-sim

// --- Behaviour -------------------------------------------------------------
#define REPLAY_MODE 1     // 1 = replay test_data.h and print accuracy [M]
                          // 0 = live sensors + MQTT
