"""Fog model: loading, hot-swap and scoring on the Edge feature vector.

Contract with the Edge (ia/prep_dataset.py:FEATURES): the node sends the 8
window features it computed, in that order, as `f`. The Fog uses them verbatim
and adds the peer-relative deviations of train_fog_model.add_peer_features:
own value minus the median of the other hives seen in the last 30 minutes.
The Fog never derives features itself, so the live path sees the same inputs
the model was trained on.
"""
import hashlib
import io
import logging
import os
import threading

import joblib
import numpy as np
import requests

log = logging.getLogger("fog")

FEATURES = ["w_step_kg", "w_slope_kgh", "grad_cm_mean", "grad_cm_var",
            "t_center_mean", "t_out_mean", "h_mean", "hour_frac"]
CLASS_NAME = ["normal", "pre-swarm", "imminent", "post-swarm"]
PEER_SOURCES = {"peer_dev_w": "w_step_kg", "peer_dev_grad": "grad_cm_mean",
                "peer_dev_slope": "w_slope_kgh"}
PEER_TTL_S = 1800.0


class ModelBundle:
    """A trained Fog model plus what it needs to score: feature order and imputer."""

    def __init__(self, model, features, imputer, sha, source, version=None, threshold=None):
        self.model = model
        self.features = list(features)
        self.imputer = imputer
        self.sha = sha
        self.source = source            # "bundled" (shipped file) or "cloud" (pulled)
        self.version = version          # registry version, for pulled models
        self.threshold = threshold      # alert rule: P(swarm window) >= threshold


def load_bytes(data, source, version=None):
    """Unpickle a joblib bundle. Only call with data from a trusted Cloud."""
    bundle = joblib.load(io.BytesIO(data))
    if not isinstance(bundle, dict) or bundle.get("model") is None or not bundle.get("features"):
        raise ValueError("not a Fog model bundle (needs 'model' and 'features')")
    return ModelBundle(bundle["model"], bundle["features"], bundle.get("imputer"),
                       hashlib.sha256(data).hexdigest(), source, version,
                       bundle.get("threshold"))


def load_file(path):
    if not os.path.exists(path):
        return None
    with open(path, "rb") as f:
        return load_bytes(f.read(), "bundled")


def fetch_latest(cloud_url, token, timeout=10):
    """(artifact bytes, registry version) of the newest Cloud model, or None if none is published."""
    headers = {"X-API-Key": token} if token else {}
    r = requests.get(f"{cloud_url}/api/model/latest", headers=headers, timeout=timeout)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    return r.content, r.headers.get("X-Model-Version")


def features_of(payload):
    """The 8 edge features of a message, or None if it carries none.

    Accepts the firmware form `f` (array, FEATURES order) and the named form
    `features` ({name: value}) used by scripts and tests. A missing value is
    null on the wire and stays NaN here, so the bundle imputer handles it as
    in training.
    """
    try:
        raw = payload.get("f")
        if isinstance(raw, (list, tuple)) and len(raw) == len(FEATURES):
            return [float("nan") if v is None else float(v) for v in raw]
        named = payload.get("features")
        if isinstance(named, dict) and all(k in named for k in FEATURES):
            return [float("nan") if named[k] is None else float(named[k]) for k in FEATURES]
    except (TypeError, ValueError):
        pass
    return None


class Scorer:
    """Thread-safe holder of the current model: one attribute swap = one hot reload."""

    def __init__(self, bundle):
        self._lock = threading.Lock()
        self._bundle = bundle
        self._recent = {}              # hive key -> (ts ms, features)

    @property
    def bundle(self):
        return self._bundle

    def replace(self, bundle):
        self._bundle = bundle

    def peer_values(self, key, ts_ms, f):
        """Remember this hive's window and return its peer deviations."""
        with self._lock:
            self._recent[key] = (ts_ms, f)
            cutoff = ts_ms - PEER_TTL_S * 1000
            for h in [h for h, (t, _) in self._recent.items() if t < cutoff]:
                del self._recent[h]
            peers = [g for h, (_, g) in self._recent.items() if h != key]
        out = {}
        for name, src in PEER_SOURCES.items():
            vals = [g[FEATURES.index(src)] for g in peers]
            out[name] = f[FEATURES.index(src)] - float(np.median(vals)) if vals else 0.0
        return out

    def score(self, key, ts_ms, f):
        """Fog decision for one Edge window."""
        bundle = self._bundle
        if bundle is None:
            return {"fog_cls": None, "fog_score": None, "fog_class": None, "model": "fallback"}
        x = dict(zip(FEATURES, f))
        x.update(self.peer_values(key, ts_ms, f))
        row = np.array([[x.get(n, np.nan) for n in bundle.features]], dtype=float)
        if bundle.imputer is not None:
            row = bundle.imputer.transform(row)
        proba = bundle.model.predict_proba(row)[0]
        k = int(proba.argmax())
        p_swarm = float(1.0 - proba[0])
        return {"fog_cls": k, "fog_class": CLASS_NAME[k],
                "fog_score": round(p_swarm, 4),              # P(window is a swarm window)
                "fog_alert": p_swarm >= (bundle.threshold or 1.0),   # calibrated false-alarm budget
                "model": "fog"}
