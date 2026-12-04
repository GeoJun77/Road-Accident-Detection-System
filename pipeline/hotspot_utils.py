"""Helpers for hotspot detection. All distances are in METRES (OSGR easting/northing).

Idea: cluster each local-authority district separately with HDBSCAN ('leaf' selection,
which prefers many small clusters over a few huge ones), then split any cluster that
is wider than HOTSPOT_MAX_DIAMETER_M.  This removes the "all of London is one cluster" problem.
"""
import warnings

import numpy as np
from sklearn.cluster import HDBSCAN

from config import HOTSPOT_MIN_COLLISIONS, HOTSPOT_MIN_SAMPLES, HOTSPOT_MAX_DIAMETER_M


def diameter(P: np.ndarray) -> float:
    """Bounding-box diagonal of a set of (easting, northing) points, in metres."""
    return float(np.hypot(np.ptp(P[:, 0]), np.ptp(P[:, 1])))


def split_wide(X, labels, max_d=HOTSPOT_MAX_DIAMETER_M, min_n=HOTSPOT_MIN_COLLISIONS):
    """Recursively halve (median cut along the longer side) every cluster wider than max_d.
    Pieces with fewer than min_n collisions become noise (-1)."""
    out = -np.ones(len(labels), dtype=int)
    nxt = 0
    stack = [np.where(labels == c)[0] for c in np.unique(labels[labels >= 0])]
    while stack:
        idx = stack.pop()
        if len(idx) < min_n:
            continue
        P = X[idx]
        if diameter(P) <= max_d:
            out[idx] = nxt
            nxt += 1
            continue
        axis = 0 if np.ptp(P[:, 0]) >= np.ptp(P[:, 1]) else 1
        left = P[:, axis] <= np.median(P[:, axis])
        if left.all():      # over half the points share the largest value: cut just below it
            left = P[:, axis] < np.median(P[:, axis])
        stack += [idx[left], idx[~left]]
    return out


def fail_if(problems) -> int:
    """Print the failed checks and return the exit code (0 = all good, 1 = something is wrong)."""
    if problems:
        print("  CHECKS FAILED:")
        for p in problems:
            print(f"    - {p}")
        return 1
    print("  checks passed")
    return 0


def cluster_points(X, min_cluster=HOTSPOT_MIN_COLLISIONS, min_samples=HOTSPOT_MIN_SAMPLES,
                   max_d=HOTSPOT_MAX_DIAMETER_M):
    """Cluster one set of (easting, northing) points. Returns labels (-1 = not in a hotspot)."""
    if len(X) < min_cluster:
        return -np.ones(len(X), dtype=int)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        labels = HDBSCAN(min_cluster_size=min_cluster, min_samples=min_samples,
                         cluster_selection_method="leaf", copy=True).fit_predict(X)
    return split_wide(X, labels, max_d, min_cluster) if max_d else labels


def cluster_all(XY, districts, **kw):
    """Cluster each district separately. XY = (n, 2) array, districts = array of n district codes.
    Returns one integer label per row (globally unique ids, -1 = not in a hotspot)."""
    out = -np.ones(len(XY), dtype=np.int64)
    offset = 0
    order = np.argsort(districts, kind="stable")
    sorted_d = districts[order]
    bounds = np.flatnonzero(np.r_[True, sorted_d[1:] != sorted_d[:-1], True])
    for a, b in zip(bounds[:-1], bounds[1:]):
        idx = order[a:b]
        lab = cluster_points(XY[idx], **kw)
        m = lab >= 0
        out[idx[m]] = lab[m] + offset
        if m.any():
            offset += lab.max() + 1
    return out
