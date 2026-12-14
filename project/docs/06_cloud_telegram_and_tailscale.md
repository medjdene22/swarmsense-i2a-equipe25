# Cloud per-apiary UI + Telegram alerts · Tailscale Funnel demo path (2026-12-14)

## 1. Per-apiary Cloud UI and Telegram linking

Implemented in `cloud/` (FastAPI + **PostgreSQL** via SQLAlchemy — redesigned
2026-12-14, Postgres-only, no SQLite/legacy carry-over; schema in
`cloud/models.py`, details in `cloud/README.md`; stdlib-only Telegram client):

- **UI** at `GET /ui` (also `/`): create an apiary → get its **link code** →
  assign hives (`hive_id`, e.g. `hive-001`) → see linked Telegram chats and
  recent measurements. If `CLOUD_API_TOKEN` is set, paste it in the UI token
  field (stored in `localStorage`, sent as `X-API-Key`).
- **API**: `POST/GET /api/apiaries`, `GET /api/apiaries/{id}`,
  `POST /api/apiaries/{id}/hives`, `GET /api/apiaries/{id}/telegram`,
  `POST /api/apiaries/{id}/telegram/unlink`, `GET /api/telegram/status`.
- **Linking flow**: beekeeper opens the bot (bot username shown in the UI,
  from `getMe`) and sends **`/link <CODE>`**. A background poller
  (`getUpdates`, daemon thread, started when a token is configured) binds
  `chat_id` → apiary in the `telegram_links` table and replies with a
  confirmation. `/status` lists linked apiaries, `/unlink` removes them.
- **Alert dispatch**: explicit alert measurements (`class`/`cls` ≠ normal, or
  an `…/edge/alerts` payload) for a hive assigned to an apiary are pushed to
  all its linked chats (per-hive+class dedupe, default 120 s; log in
  `alert_log`). Normal telemetry never dispatches.
- **Token handling**: `TELEGRAM_BOT_TOKEN` env var (via git-ignored
  `cloud/.env` for compose — see `cloud/.env.example`). **Never commit the
  token.** The bot username is resolved live via `getMe`.
- **Test**: `03_Simulation/telegram_e2e_test.py` — 9/9 PASS against a local
  stub Telegram API (link → alert → no-spam → unlink), no real traffic needed.

## 2. Fog interface improvements (2026-12-14)

- Retained **`…/fog/status`** every 30 s: `{model, cloud_ok, spool_pending,
  broker}` — visible in Node-RED (`fog-status` template widget; ACL
  `nodered25` gained read on `fog/#`) and by any subscriber.
- Robust paho callbacks (named functions, no fragile `*args` indexing) and
  safe numeric parsing (`_f()`: nulls/strings/NaN in telemetry no longer
  crash feature derivation).

## 3. Tailscale Funnel: Wokwi → own Fog demo (EXPERIMENT)

**Problem:** Wokwi-GUEST cannot reach a broker on the demo PC's localhost.
**Idea:** expose the local Docker Mosquitto through Tailscale Funnel
(public `<node>.<tailnet>.ts.net:<port>`), so the simulated ESP32 talks to
*our* broker (auth+ACL) from anywhere:

- Raw TCP mode: `tailscale funnel --bg --yes --tcp 8883 localhost:1883`
- TLS-terminated mode (recommended): `--tls-terminated-tcp 8883 …` —
  the ESP32 does TLS to the funnel hostname with the funnel cert chain as
  `MQTT_CA` (fetch with `openssl s_client -showcerts`), Tailscale forwards
  plaintext to Mosquitto after termination.

**Status (2026-12-14): SOLVED — Wokwi → own Fog via Funnel works on port 443.**
Done with the owner's one-time `sudo tailscale set --operator=$USER`, then
`03_Simulation/tailscale_funnel_test.sh`. Isolation trail (all logs in
`03_Simulation/logs/wokwi_funnel_*.log`):

- ✅ Funnel TLS-terminated TCP on **443** → authenticated compose Mosquitto.
  Host probe via funnel hostname: TLS chain verified (Let's Encrypt YE2 →
  ISRG Root YE → Root X2, + appended public Root X1), `edge25` publish
  delivered to a `fog25` subscriber.
- ❌ First attempts on **8883** failed everywhere (host→edge-IP and
  Wokwi→edge): that port toward the Tailscale edge is unreachable from
  Wokwi's gateway and this LAN; **443 works** (host→edge-IP TLS verified).
- ❌ Raw TCP (no TLS) times out (`rc=-4`): the edge demuxes by TLS SNI, so
  raw MQTT bytes are never routed — TLS-terminated is required.
- 🔍 With `setInsecure()` (test build only) the ESP32 **connected** —
  proving TCP + TLS + SNI routing were all fine and isolating the failure
  to **certificate validation**: the ESP32 clock starts at the epoch, so
  the 2026-valid Let's Encrypt cert failed the date check.
- ✅ **Fix (now in repo firmware):** when `MQTT_TLS`, wait bounded ≤10 s for
  NTP sync before the comms task connects. Rebuilt repo firmware then
  connected **with full CA pinning** (`[com] mqtt connected`, broker logged
  `esp32-equipe25-edge`) — `logs/wokwi_funnel_443_connected.log`.
- The funnel was **reset and the broker stopped** after the experiment
  (no public exposure left running); restart anytime with the script
  (defaults now: TLS-terminated, port 443).

**Security (read before enabling):** Funnel makes the port reachable from the
**public internet**. Only ever funnel the authenticated compose Mosquitto
(never an anonymous broker), prefer TLS-terminated mode with the
`edge25` credentials in `config.h`, and stop the exposure after the demo
with `tailscale funnel reset`. Dev-default passwords must be changed if the
funnel is left up.

**Broker decision:** the project's canonical broker is our own Mosquitto;
the Funnel is only the transport that makes it reachable from Wokwi.
EMQX Cloud TLS remains the fallback demo path (F.4-B, §3 of
`docs/01_milestone2_architecture.md`).
