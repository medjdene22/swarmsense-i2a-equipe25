"""Authentication for the Cloud: API token (machines) + login sessions (humans).

Two credentials, one gate (`require_auth`):
  * `X-API-Key: $CLOUD_API_TOKEN` — the Fog and scripts (unchanged);
  * a session cookie from POST /api/auth/login — the web UI (username/password).

Login is *enabled* only when an admin password is configured
(CLOUD_ADMIN_PASSWORD_HASH, or plaintext CLOUD_ADMIN_PASSWORD for local dev).
With neither configured (and no API token) the Cloud is open — the old
local-dev behaviour. Passwords are verified with PBKDF2-HMAC-SHA256
(stdlib); generate a hash with security.hash_password().
"""
import hashlib
import hmac
import os
import secrets
import threading
import time

from fastapi import Header, HTTPException, Request

from config import settings

SESSION_COOKIE = "swarmsense_session"
_HASH_PREFIX = "pbkdf2_sha256"
_PBKDF2_ITERATIONS = 600_000


def hash_password(password: str) -> str:
    """Hash a password for CLOUD_ADMIN_PASSWORD_HASH: pbkdf2_sha256$iters$salt$hex."""
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, _PBKDF2_ITERATIONS)
    return f"{_HASH_PREFIX}${_PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    """Verify against a pbkdf2 hash (preferred) or a plaintext env value."""
    if stored.startswith(_HASH_PREFIX + "$"):
        try:
            _, iterations, salt_hex, digest_hex = stored.split("$", 3)
            digest = hashlib.pbkdf2_hmac("sha256", password.encode(),
                                         bytes.fromhex(salt_hex), int(iterations))
        except (ValueError, TypeError):
            return False
        return hmac.compare_digest(digest.hex(), digest_hex)
    return hmac.compare_digest(password, stored)


class SessionStore:
    """In-memory login sessions: token -> (username, expiry). Restart clears them."""

    def __init__(self):
        self._lock = threading.Lock()
        self._sessions: dict[str, tuple[str, float]] = {}

    def create(self, username: str) -> str:
        token = secrets.token_urlsafe(32)
        with self._lock:
            self._sessions[token] = (username, time.time() + settings.session_ttl_s)
        return token

    def get(self, token: str | None) -> str | None:
        if not token:
            return None
        with self._lock:
            entry = self._sessions.get(token)
            if entry is None:
                return None
            user, expiry = entry
            if expiry < time.time():
                del self._sessions[token]
                return None
            return user

    def destroy(self, token: str | None) -> None:
        with self._lock:
            self._sessions.pop(token or "", None)


SESSIONS = SessionStore()


class LoginThrottle:
    """Per-IP failed-login throttle: after N failures, reject for a lockout
    window (even with the right password). In-memory, like the sessions."""

    def __init__(self):
        self._lock = threading.Lock()
        self._state: dict[str, tuple[int, float]] = {}   # ip -> (failures, locked_until)

    def locked(self, ip: str) -> bool:
        with self._lock:
            failures, until = self._state.get(ip, (0, 0.0))
            return failures >= settings.login_max_attempts and time.time() < until

    def record_failure(self, ip: str) -> None:
        with self._lock:
            failures, until = self._state.get(ip, (0, 0.0))
            failures += 1
            if failures >= settings.login_max_attempts:
                until = time.time() + settings.login_lockout_s
            self._state[ip] = (failures, until)

    def record_success(self, ip: str) -> None:
        with self._lock:
            self._state.pop(ip, None)


LOGIN_THROTTLE = LoginThrottle()


def client_ip(request: Request) -> str:
    """First X-Forwarded-For hop when behind the port forwarder, else the peer."""
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def current_user(request: Request) -> str | None:
    """Username of the logged-in session cookie, if any."""
    if not settings.auth_enabled:
        return None
    return SESSIONS.get(request.cookies.get(SESSION_COOKIE))


def check_credentials(username: str, password: str) -> bool:
    stored = settings.admin_password_hash or settings.admin_password
    return (hmac.compare_digest(username or "", settings.admin_user)
            and verify_password(password or "", stored))


def require_auth(request: Request, x_api_key: str | None = Header(default=None)):
    """Gate for write endpoints: API token (machines) or login session (humans).

    Open only when neither an API token nor an admin password is configured
    (local development, as before)."""
    if not settings.auth_enabled and not settings.api_token:
        return
    if settings.api_token and hmac.compare_digest(x_api_key or "", settings.api_token):
        return
    if current_user(request):
        return
    raise HTTPException(status_code=401, detail="unauthorized")


def require_read_auth(request: Request, x_api_key: str | None = Header(default=None)):
    """Gate for read endpoints: login/token required only when login is enabled.

    With login disabled (no admin password) reads stay public, exactly as
    before this gate existed — machines and scripts that only have the API
    token keep working in both modes."""
    if not settings.auth_enabled:
        return
    if settings.api_token and hmac.compare_digest(x_api_key or "", settings.api_token):
        return
    if current_user(request):
        return
    raise HTTPException(status_code=401, detail="unauthorized")


# Backwards-compatible name: the write endpoints used to require the token only.
require_token = require_auth
