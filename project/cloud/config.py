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
    api_token: str                    # X-API-Key for machine writes; empty = no token auth
    model_dir: str                    # registry directory (artifact files + reference_stats.json)
    admin_user: str = "admin"         # web UI login user (see security.py)
    admin_password: str = ""          # plaintext fallback (local dev only)
    admin_password_hash: str = ""     # preferred: pbkdf2 hash (security.hash_password)
    session_ttl_s: int = 43200        # login session lifetime (12 h)
    cookie_secure: bool = False       # True only behind HTTPS (the public forwarder is plain HTTP)
    login_max_attempts: int = 5       # failed logins before a temporary lockout (per IP)
    login_lockout_s: int = 60         # lockout duration after too many failed logins
    static_dir: Path = STATIC_DIR
    fog_stale_s: float = 90           # no Fog heartbeat for this long = offline

    @property
    def auth_enabled(self) -> bool:
        """Login is on exactly when an admin password (hash or plaintext) is configured."""
        return bool(self.admin_password_hash or self.admin_password)

    @classmethod
    def from_env(cls, env=None):
        env = os.environ if env is None else env
        return cls(
            api_token=env.get("CLOUD_API_TOKEN", ""),
            model_dir=env.get("MODEL_DIR", "models"),
            admin_user=env.get("CLOUD_ADMIN_USER", "admin"),
            admin_password=env.get("CLOUD_ADMIN_PASSWORD", ""),
            admin_password_hash=env.get("CLOUD_ADMIN_PASSWORD_HASH", ""),
            session_ttl_s=int(env.get("CLOUD_SESSION_TTL_S", "") or 43200),
            cookie_secure=(env.get("CLOUD_COOKIE_SECURE", "") or "").lower() in ("1", "true", "yes"),
            login_max_attempts=int(env.get("CLOUD_LOGIN_MAX_ATTEMPTS", "") or 5),
            login_lockout_s=int(env.get("CLOUD_LOGIN_LOCKOUT_S", "") or 60),
        )


settings = Settings.from_env()
