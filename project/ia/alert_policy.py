"""Where the alert sits on the detection / false-alarm trade-off.

One number, shared by training, export and the benchmark, so that the deployed
rule (firmware vote threshold, Fog score threshold) and the reported study
always agree. False alarms are counted per calendar month of observation, the
same way metrics_events.py reports them.

Why 30: on the held-out hives the alert precision stays near 5 % at every
budget, so a higher budget buys more messages, not better alerts (the table
is 04_Donnees/ia/alert_budget.json, built by ia/alert_budget.py).
"""
import numpy as np

from metrics_events import observed_hive_months

FALSE_ALARMS_PER_HIVE_MONTH = 30        # deployed budget: about one false alert per hive per day
N_CALIBRATION_NORMAL_HIVES = 10         # hives without swarm events added to the calibration set


def false_alarms_allowed(df, budget=FALSE_ALARMS_PER_HIVE_MONTH):
    """How many false alarms the budget permits over the windows of `df`
    (windows of the calibration hives)."""
    return budget * observed_hive_months(df)


def calibration_hives(win):
    """Non-test hives used to set thresholds: every hive that carries a swarm
    event, plus the hives without any swarm window that have the most
    windows. Test hives are never used here."""
    non_test = win["split"] != "test"
    swarm = sorted(int(h) for h in win.loc[non_test & (win["label"] != 0), "hive_key"].unique())
    calm = (win[non_test & ~win["hive_key"].isin(swarm)]
            .groupby("hive_key").size().sort_values(ascending=False))
    return swarm + [int(h) for h in calm.index[:N_CALIBRATION_NORMAL_HIVES]]


def fog_threshold(p_normal, allowed):
    """Smallest P(swarm) that leaves at most `allowed` normal windows at or
    above it (conservative when many windows share a score)."""
    p = np.sort(np.asarray(p_normal, float))
    values = np.unique(p)
    counts = len(p) - np.searchsorted(p, values, side="left")     # windows >= value (decreasing)
    ok = counts <= allowed
    return float(values[ok][0]) if ok.any() else float(values[-1])


def edge_alert_votes(abnormal, y, allowed):
    """Smallest abnormal-vote count (2..8) that leaves at most `allowed` false
    alarms; 9 = none does (make_edge_artifacts.py then keeps the strictest
    rule, 8 of 8)."""
    abnormal, normal = np.asarray(abnormal), np.asarray(y) == 0
    for a in range(2, 9):
        if (abnormal[normal] >= a).sum() <= allowed:
            return a
    return 9
