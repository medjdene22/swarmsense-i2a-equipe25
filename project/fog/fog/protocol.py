"""Wire translation: device payloads <-> Cloud ingest envelope / InfluxDB lines.

Pure functions (no I/O): given one decoded device message, produce what the
Fog stores/forwards/charts. Keeping this separate from the transport code
makes the message contract readable in one place.
"""
import math
import time

from model import FEATURES, features_of

FEATURE_NAMES = tuple(FEATURES)
EPOCH_MS_MIN = 946_684_800_000          # 2000-01-01: below this a ts is millis() uptime, not epoch


def hive_key_of(payload):
    """Device identity of a message (`key` on the wire, `hive` in scripts)."""
    return str(payload.get("key") or payload.get("hive") or "?")


def ts_ms_of(payload):
    """Epoch-ms timestamp of a message; a device still on millis() uptime gets receipt time."""
    try:
        ts = int(payload.get("ts", 0))
    except (TypeError, ValueError):
        ts = 0
    return ts if ts >= EPOCH_MS_MIN else int(time.time() * 1000)


def cloud_body(payload, topic):
    """Cloud ingest envelope: {hive_key, observed_at_ms, topic, fields, fog_verdict}."""
    return {
        "hive_key": str(payload.get("key") or payload.get("hive")
                        or payload.get("team") or "?"),
        "observed_at_ms": ts_ms_of(payload),
        "topic": topic,
        "fields": {k: v for k, v in payload.items() if k != "fog_verdict"},
        "fog_verdict": payload.get("fog_verdict"),
    }


def escape_tag_value(s):
    """Escape an InfluxDB tag value (space, comma, equals)."""
    return "".join("\\" + c if c in " ,=" else c for c in str(s))


def _is_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def influx_lines(payload):
    """InfluxDB line protocol for one message (Grafana dashboard). Empty list if nothing to chart."""
    hive = escape_tag_value(hive_key_of(payload))
    ts = ts_ms_of(payload) * 1_000_000
    lines = []

    if _is_number(payload.get("w")):                    # sensor heartbeat
        ti = payload.get("t_i") or []
        fields = [f'w={payload["w"]}']
        if len(ti) > 2 and _is_number(ti[2]):
            fields.append(f"t_center={ti[2]}")
        for name, v in (("t_out", payload.get("t_o")), ("h", payload.get("h"))):
            if _is_number(v):
                fields.append(f"{name}={v}")
        lines.append(f"measurements,hive={hive} {','.join(fields)} {ts}")

    f = features_of(payload)                            # an Edge window
    if f is not None:
        vals = [f"{n}={v}" for n, v in zip(FEATURE_NAMES, f) if math.isfinite(v)]
        if vals:
            lines.append(f"features,hive={hive} {','.join(vals)} {ts}")
        v = payload.get("fog_verdict") or {}
        if v.get("fog_cls") is not None:
            lines.append(f'verdicts,hive={hive} edge_cls={payload.get("cls")},'
                         f'fog_cls={v["fog_cls"]},fog_score={v["fog_score"]},'
                         f'fog_alert={int(bool(v.get("fog_alert")))},'
                         f'escalated={int(bool(payload.get("escalate")))} {ts}')

    cls = payload.get("class") or payload.get("cls")
    if cls not in (None, "", "0", 0):
        lines.append(f'alerts,hive={hive} class="{escape_tag_value(cls)}" {ts}')
    return lines
