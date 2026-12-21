"""Process state of the Cloud: the Fog heartbeat store and the drift monitor.

Both live only in memory (a restart clears them): the heartbeat is a
30-second pulse, and drift streaks rebuild from live traffic.
"""
import json
import os
import threading
import time

from config import settings
from drift import DriftMonitor


class FogStatusStore:
    """The last Fog heartbeat (POST /api/fog/status), with its receipt time."""

    def __init__(self):
        self._lock = threading.Lock()
        self._status: dict = {}

    def update(self, body: dict) -> None:
        with self._lock:
            self._status = {"status": body, "_received_at": time.time()}

    def snapshot(self) -> dict:
        with self._lock:
            return dict(self._status)

    def online(self) -> bool:
        snap = self.snapshot()
        return bool(snap) and (time.time() - snap.get("_received_at", 0)) < settings.fog_stale_s


def _load_reference() -> dict:
    """Per-feature training statistics (drift) and the alert budget, written by
    ia/train_fog_model.py next to the bundled model."""
    try:
        with open(os.path.join(settings.model_dir, "reference_stats.json")) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


FOG_STATUS = FogStatusStore()
REFERENCE = _load_reference()
DRIFT = DriftMonitor(REFERENCE.get("features"))
