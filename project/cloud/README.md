# SwarmSense Cloud — FastAPI + PostgreSQL

Clean Postgres-only design (2026-12-14, no SQLite/legacy carry-over).

## Run

```bash
# recommended (Postgres + Cloud in Docker):
cp .env.example .env        # fill TELEGRAM_BOT_TOKEN etc. (.env is git-ignored)
docker compose up --build   # Cloud on :8000, Postgres on :5432 (volume pgdata)

# local development (Cloud on host, DB in Docker):
docker compose up -d db
set -a; source .env; set +a
DATABASE_URL=postgresql+psycopg://swarmsense:${POSTGRES_PASSWORD}@localhost:5432/swarmsense \
  uvicorn app:app --port 8000
```

Reset everything (schema is created from `models.py` at startup):
`docker compose down -v`

## Data model (`models.py`, SQLAlchemy 2.0)

| Table | Purpose | Key points |
|---|---|---|
| `apiaries` | a beekeeper's apiary | `link_code` UNIQUE (Telegram linking), name checked non-empty |
| `hives` | physical sensor nodes | `hive_key` UNIQUE (device id, e.g. `hive-001`), `apiary_id` FK SET NULL (NULL until assigned in UI), `last_seen_at` on ingest |
| `measurements` | Fog-forwarded device messages | `observed_at` TIMESTAMPTZ + extracted `topic`/`fog_score` columns, original fields as **JSONB** (GIN index), index `(hive_id, observed_at)` |
| `telegram_links` | chat ↔ apiary bindings | UNIQUE(apiary_id, chat_id), `chat_id` BIGINT |
| `alert_logs` | every Telegram alert dispatch | recipients count |
| `model_versions` | trained-artifact registry | `version` UNIQUE, file name only (artifact in `MODEL_DIR`) |

Hives are **auto-registered** on first measurement; operators assign them to
apiaries via `POST /api/apiaries/{id}/hives`. Telegram alerts dispatch only
for hives assigned to an apiary with linked chats.

## Ingest contract (Fog → Cloud, v2)

```json
POST /api/measurements
{"hive_key": "hive-001", "observed_at_ms": 1700000000000,
 "topic": "m2i2a/equipe25/edge/sensors",
 "fields": {"t_i": [34.5, 35.0, 35.2, 34.8, 33.9], "t_o": 18.0, "h": 55.0, "w": 42.5},
 "fog_verdict": {"anomaly_score": 0.42, "model": "fog"}}
```

## API summary

Public: `GET /health`, `GET /api/stats`, `GET /api/model/latest`,
`GET /api/telegram/status`, `GET /ui`.
Token-protected when `CLOUD_API_TOKEN` is set (`X-API-Key` header):
measurements ingest/list, drift, all apiary endpoints.
See `docs/06_cloud_telegram_and_tailscale.md` for the Telegram linking flow.
