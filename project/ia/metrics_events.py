#!/usr/bin/env python3
"""
Event-level metrics for the swarm alarm (spec 4.2).

Window-level accuracy says little when 99 % of the windows are normal. These
functions answer what a beekeeper asks instead: was THIS swarm event flagged,
how early, and how often does the system cry wolf?

Definitions
  * event       : the swarm timestamp of a hive, recovered from `dist_swarm_s`.
                  Records less than EVENT_MERGE_H apart are one episode (the
                  dataset logs one swarm at two consecutive hours).
  * detected    : at least one alert inside [event - 7 days, event + 24 h]
                  (`detected_24h`: inside [event - 24 h, event + 24 h];
                   `detected_before`: the first of those alerts precedes the event)
  * lead time   : event - first alert, in hours (positive = before the swarm)
  * false alarm : an alert farther than 7 days before and 24 h after every event
  * hive-month  : 30 days of observation for one hive (first to last window)

A detection only means something next to chance: with F false alarms per
hive-month, alerts placed at random would still fall inside the 8-day window
of `random_event_recall` of the events. Compare the two numbers.
"""
import numpy as np
import pandas as pd

CLASS_NAME = ["normal", "pre-swarm", "imminent", "post-swarm"]
PRE_DAYS = 7
POST_HOURS = 24
EVENT_MERGE_H = 48


def window_metrics(y, flagged):
    """Precision / recall of the binary decision "this is a swarm window"."""
    swarm = np.asarray(y) != 0
    flagged = np.asarray(flagged, bool)
    tp = int((swarm & flagged).sum())
    fp = int((~swarm & flagged).sum())
    fn = int((swarm & ~flagged).sum())
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    return {"flagged": int(flagged.sum()), "flag_rate": float(flagged.mean()),
            "tp": tp, "fp": fp, "fn": fn, "precision": precision, "recall": recall,
            "f1": 2 * precision * recall / (precision + recall) if precision + recall else 0.0}


def observed_hive_months(df):
    """Calendar months of observation: for each hive, last window minus first
    window, summed. A gap inside that span counts as observed time: the hive
    stayed deployed, and so would its false alarms."""
    t = pd.to_datetime(df["t_center"]).to_numpy().astype("datetime64[s]").astype(float)
    spans = [(t[np.asarray(idx)].max() - t[np.asarray(idx)].min())
             for idx in df.groupby("hive_key").indices.values()]
    return sum(spans) / 86400 / 30


def event_metrics(df, flagged):
    """df: windows of one split with a default index; flagged: bool array aligned with df."""
    t = pd.to_datetime(df["t_center"]).to_numpy().astype("datetime64[s]").astype(float)
    dist = pd.to_numeric(df["dist_swarm_s"], errors="coerce").to_numpy(float)
    f = np.asarray(flagged, bool)
    events, false_alarms = [], 0

    for hive, idx in df.groupby("hive_key").indices.items():
        idx = np.asarray(idx)
        th, fh, d = t[idx], f[idx], dist[idx]
        has = np.isfinite(d)
        recorded = np.unique(np.round((th[has] - d[has]) / 3600) * 3600) if has.any() else np.array([])
        times = []
        for e in recorded:                      # one episode, not one per logged hour
            if not times or e - times[-1] > EVENT_MERGE_H * 3600:
                times.append(e)
        if not times:
            false_alarms += int(fh.sum())
            continue
        near_event = np.zeros(len(th), bool)
        for e in times:
            inside = (th >= e - PRE_DAYS * 86400) & (th <= e + POST_HOURS * 3600)
            near_event |= inside
            hits = th[inside & fh]
            first_24h = hits[(hits >= e - 86400) & (hits <= e + POST_HOURS * 3600)] if len(hits) else hits
            lead = round(float((e - hits.min()) / 3600), 1) if len(hits) else None
            events.append({"hive": int(hive), "event": str(pd.Timestamp(int(e), unit="s")),
                           "detected_7d": bool(len(hits)), "detected_24h": bool(len(first_24h)),
                           "detected_before": lead is not None and lead > 0, "lead_hours": lead})
        false_alarms += int((fh & ~near_event).sum())

    hive_months = observed_hive_months(df)
    n7 = sum(e["detected_7d"] for e in events)
    n24 = sum(e["detected_24h"] for e in events)
    n_before = sum(e["detected_before"] for e in events)
    leads = [e["lead_hours"] for e in events if e["lead_hours"] is not None]
    per_day = false_alarms / (hive_months * 30) if hive_months else None
    return {"events": len(events), "detected_7d": n7, "detected_24h": n24, "detected_before": n_before,
            "event_recall_7d": n7 / len(events) if events else None,
            "event_recall_24h": n24 / len(events) if events else None,
            # share of events that random alerts at the measured rate would "detect"
            "random_event_recall": 1.0 - np.exp(-per_day * (PRE_DAYS + POST_HOURS / 24)) if per_day else 0.0,
            "median_lead_hours": float(np.median(leads)) if leads else None,
            "false_alarms": false_alarms, "hive_months": round(hive_months, 1),
            "false_alarms_per_hive_month": false_alarms / hive_months if hive_months else None,
            "per_event": events}


def alert_report(df, y, score, flagged, y_named=None, rule=""):
    """Everything reported for one decision rule on one split.

    score   : model score used for average precision (P(swarm window), vote share, ...)
    flagged : the rule's boolean decision for each window
    y_named : optional, the swarm class named when the rule alerts (per-class recall)
    rule    : one line describing the rule, stored with the numbers
    """
    from sklearn.metrics import average_precision_score

    y = np.asarray(y)
    p = np.asarray(score, float)
    flagged = np.asarray(flagged, bool)
    swarm = y != 0
    out = {"rule": rule,
           "average_precision_swarm": float(average_precision_score(swarm, p)) if swarm.any() else None,
           "window": window_metrics(y, flagged),
           # share of each swarm class's windows that raise an alert
           "recall_per_class": {CLASS_NAME[c]: (float(flagged[y == c].mean()) if (y == c).any() else None)
                                for c in (1, 2, 3)},
           "events": event_metrics(df, flagged)}
    if y_named is not None:
        named = np.asarray(y_named)
        out["named_class_recall"] = {
            CLASS_NAME[c]: (float((flagged & (named == c))[y == c].mean()) if (y == c).any() else None)
            for c in (1, 2, 3)}
    return out
