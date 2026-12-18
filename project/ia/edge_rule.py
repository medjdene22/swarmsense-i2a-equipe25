"""The Edge decision rule, shared by every script that reasons about the Edge model.

The firmware (edge/wokwi/swarmsense_edge.ino) runs exactly this rule on the
votes of the 8 exported trees:
    abnormal = number of trees that did NOT vote "normal"
    abnormal >= ALERT_VOTES    -> local alert
    ESCALATE_VOTES <= abnormal -> the window is handed to the Fog model
"""
import os
import re

import numpy as np

ALERT_VOTES = 5             # of 8 trees: a majority sees something abnormal


def thresholds_in(model_h_path):
    """(alert votes, escalate votes) written at the end of model.h by
    make_edge_artifacts.py; ALERT_VOTES for both if the file has none."""
    alert, escalate = ALERT_VOTES, ALERT_VOTES
    try:
        with open(model_h_path) as f:
            code = f.read()
        alert = int(re.search(r"#define EDGE_ALERT_VOTES (\d+)", code).group(1))
        escalate = int(re.search(r"#define EDGE_ESCALATE_VOTES (\d+)", code).group(1))
    except (OSError, AttributeError):
        pass
    return alert, escalate


def hard_votes(clf, X):
    """Per-tree class votes, shape (n_trees, n_windows): what model.h returns."""
    return np.stack([t.predict(X) for t in clf.estimators_]).astype(int)


def vote_rule(votes, alert_votes=ALERT_VOTES, escalate_votes=ALERT_VOTES):
    """(local alert, hand to the Fog) for each window, from the per-tree votes."""
    abnormal = votes.shape[0] - (votes == 0).sum(axis=0)
    alerted = abnormal >= alert_votes
    return alerted, (abnormal >= escalate_votes) & ~alerted


def named_class(votes):
    """The swarm class the Edge names when it alerts: most-voted abnormal class."""
    return np.apply_along_axis(
        lambda c: np.bincount(c, minlength=4)[1:].argmax() + 1, 0, votes)


def quantize_tree_thresholds(tree_model, grid=256):
    """Round every split threshold of one tree to k/grid (the Edge compression step)."""
    tree = tree_model.tree_
    state = tree.__getstate__()
    nodes = state["nodes"].copy()
    t = nodes["threshold"].copy()
    finite = np.isfinite(t)
    t[finite] = np.round(t[finite] * grid) / grid
    nodes["threshold"] = t
    state["nodes"] = nodes
    tree.__setstate__(state)
    return tree_model
