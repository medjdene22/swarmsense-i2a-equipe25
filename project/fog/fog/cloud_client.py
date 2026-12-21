"""HTTP client for the SwarmSense Cloud (Fog -> Cloud direction only).

Owns the base URL, the X-API-Key header and the timeouts, so the forwarder
and the model poller just say what they want. Result conventions are taken
from the old Fog._post: ("ok", "") / ("retry", detail) / ("drop", detail).
"""
import requests

from model import fetch_latest
from protocol import cloud_body

MEASUREMENT_TIMEOUT_S = 5
HEALTH_TIMEOUT_S = 2
STATUS_TIMEOUT_S = 2


class CloudClient:
    def __init__(self, cfg):
        self._cfg = cfg
        self._headers = {"X-API-Key": cfg.cloud_api_token} if cfg.cloud_api_token else {}

    def post_measurement(self, payload, topic):
        """Push one spooled message. Returns (state, detail) with state in
        {"ok", "retry", "drop"}: a 4xx other than 401/408/429 will never be
        accepted, so the row is dropped instead of blocking the queue."""
        try:
            r = requests.post(f"{self._cfg.cloud_url}/api/measurements",
                              json=cloud_body(payload, topic), headers=self._headers,
                              timeout=MEASUREMENT_TIMEOUT_S)
        except requests.RequestException as e:
            return "retry", str(e)
        if r.ok:
            return "ok", ""
        if 400 <= r.status_code < 500 and r.status_code not in (401, 408, 429):
            return "drop", f"HTTP {r.status_code} {r.text[:120]}"
        return "retry", f"HTTP {r.status_code}"

    def health_ok(self) -> bool:
        try:
            return requests.get(f"{self._cfg.cloud_url}/health",
                                timeout=HEALTH_TIMEOUT_S).ok
        except requests.RequestException:
            return False

    def push_fog_status(self, status: dict) -> None:
        """Best-effort: the retained MQTT heartbeat is the other copy."""
        try:
            requests.post(f"{self._cfg.cloud_url}/api/fog/status", json=status,
                          headers=self._headers, timeout=STATUS_TIMEOUT_S)
        except requests.RequestException:
            pass

    def fetch_latest_model(self):
        """(artifact bytes, registry version) or None; raises on transport/HTTP errors."""
        return fetch_latest(self._cfg.cloud_url, self._cfg.cloud_api_token)
