"""Cloud configuration: every environment variable, parsed once.

Mirrors fog/fog/config.py: a frozen dataclass built from the environment,
so the rest of the Cloud code reads settings, not os.environ directly.
"""
import os
from dataclasses import dataclass
from pathlib import Path

STATIC_DIR = Path(__file__).parent / "static"


@dataclass(frozen=True)
class Settings:
    api_token: str                    # X-API-Key for write endpoints; empty = open (local dev)
    model_dir: str                    # registry directory (artifact files + reference_stats.json)
    static_dir: Path = STATIC_DIR
    fog_stale_s: float = 90           # no Fog heartbeat for this long = offline

    @classmethod
    def from_env(cls, env=None):
        env = os.environ if env is None else env
        return cls(
            api_token=env.get("CLOUD_API_TOKEN", ""),
            model_dir=env.get("MODEL_DIR", "models"),
        )


settings = Settings.from_env()
