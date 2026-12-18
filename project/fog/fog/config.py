"""Fog service configuration: every environment variable, parsed once."""
import os
from dataclasses import dataclass


def _int(env, name, default):
    try:
        return int(env.get(name, "") or default)
    except ValueError:
        raise SystemExit(f"{name} must be an integer, got {env.get(name)!r}")


def _float(env, name, default):
    try:
        return float(env.get(name, "") or default)
    except ValueError:
        raise SystemExit(f"{name} must be a number, got {env.get(name)!r}")


@dataclass(frozen=True)
class Config:
    mqtt_host: str
    mqtt_port: int
    mqtt_client_id: str
    mqtt_user: str
    mqtt_password: str
    team_prefix: str
    cloud_url: str
    cloud_api_token: str
    sqlite_path: str
    model_path: str
    model_poll_interval_s: float      # 0 disables the Cloud model pull
    influx_url: str                   # empty = no InfluxDB/Grafana writes
    influx_db: str
    ota_sample_ms: int                # 0 = publish no OTA-sim command
    status_interval_s: float

    @classmethod
    def from_env(cls, env=None):
        env = os.environ if env is None else env
        return cls(
            mqtt_host=env.get("MQTT_HOST", "127.0.0.1"),
            mqtt_port=_int(env, "MQTT_PORT", 1883),
            mqtt_client_id=env.get("MQTT_CLIENT_ID", "fog25"),
            mqtt_user=env.get("MQTT_USER", "fog25"),
            mqtt_password=env.get("MQTT_PASSWORD", ""),
            team_prefix=env.get("TEAM_PREFIX", "m2i2a/equipe25"),
            cloud_url=env.get("CLOUD_URL", "http://127.0.0.1:8000").rstrip("/"),
            cloud_api_token=env.get("CLOUD_API_TOKEN", ""),
            sqlite_path=env.get("SQLITE_PATH", "fog.db"),
            model_path=env.get("MODEL_PATH", "model_fog.joblib"),
            model_poll_interval_s=_float(env, "MODEL_POLL_INTERVAL_S", 60.0),
            influx_url=env.get("INFLUX_URL", "").rstrip("/"),
            influx_db=env.get("INFLUX_DB", "swarmsense"),
            ota_sample_ms=_int(env, "OTA_SAMPLE_MS", 0),
            status_interval_s=_float(env, "STATUS_INTERVAL_S", 30.0),
        )
