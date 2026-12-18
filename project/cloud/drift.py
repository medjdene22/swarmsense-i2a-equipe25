"""Drift monitor (spec 4.3, "Monitoring").

Compares the window features the Edge reports with the distribution the models
were trained on (cloud/models/reference_stats.json, written by
ia/train_fog_model.py). A hive is flagged when the mean |z-score| of its
features stays above `z_limit` for `window` consecutive windows.

Retraining criterion: a flagged hive means the live data no longer looks like
the training data for that colony; retrain and publish a new model
(POST /api/model), which the Fog pulls and hot-reloads.
"""
import math
import threading

FEATURE_NAMES = ["w_step_kg", "w_slope_kgh", "grad_cm_mean", "grad_cm_var",
                 "t_center_mean", "t_out_mean", "h_mean", "hour_frac"]   # order of the wire vector `f`


class DriftMonitor:
    def __init__(self, reference, window=24, z_limit=2.0):
        self.reference = {k: v for k, v in (reference or {}).items()
                          if v.get("std") and math.isfinite(v["std"]) and v["std"] > 0}
        self.window = window
        self.z_limit = z_limit
        self._lock = threading.Lock()
        self._streak = {}          # hive key -> consecutive drifting windows
        self._worst = {}           # hive key -> (feature, z) of the last window

    @property
    def enabled(self):
        return bool(self.reference)

    def observe(self, hive_key, features):
        """Record one window for a hive. Returns True once the hive is flagged."""
        if not self.enabled or not isinstance(features, dict):
            return False
        with self._lock:
            return self._observe(hive_key, features)

    def status(self):
        with self._lock:
            return self._status()

    def _observe(self, hive_key, features):
        worst_feature, worst_z = None, 0.0
        for name, ref in self.reference.items():
            value = features.get(name)
            if not isinstance(value, (int, float)) or not math.isfinite(value):
                continue                      # a missing sensor is not drift
            z = abs(value - ref["mean"]) / ref["std"]
            if z > worst_z:
                worst_feature, worst_z = name, z
        if worst_feature is None:
            return False
        if worst_z >= self.z_limit:
            self._streak[hive_key] = self._streak.get(hive_key, 0) + 1
        else:
            self._streak[hive_key] = 0
        self._worst[hive_key] = (worst_feature, round(worst_z, 2))
        return self._streak[hive_key] >= self.window

    def _status(self):
        return {"enabled": self.enabled, "window": self.window, "z_limit": self.z_limit,
                "hives": [{"hive_key": k, "flagged": s >= self.window, "consecutive_windows": s,
                           "worst_feature": self._worst.get(k, ("", 0))[0],
                           "worst_z": self._worst.get(k, ("", 0))[1]}
                          for k, s in self._streak.items() if s or k in self._worst]}
