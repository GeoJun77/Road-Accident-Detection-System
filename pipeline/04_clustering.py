"""Step 4 - hotspot detection (v2: HDBSCAN on metric coordinates).

Why the old version was replaced: DBSCAN on a degree grid chained all of central London
into one 'cluster 0' (70k collisions, 3,574 cells), and degrees are not equal distances
(0.001 deg = 111 m north-south but only 65 m east-west).

What this does:
  1. read features.parquet (2015+), coordinates in metres (OSGR easting/northing)
  2. out-of-time check: fit hotspots on 2015-2022, test on 2023-latest   (is a hotspot stable?)
  3. final fit on all years, per local-authority district, HDBSCAN + max-width rule
  4. write
       data/processed/collision_clusters.parquet   accident_index -> cluster_id (-1 = none)
       data/processed/hotspots_stats.csv           one row per hotspot (risk score comes from 04b)
       reports/tables/clustering_stability.csv

Run (from the repo root):  python pipeline/04_clustering.py
"""
import sys
import time

import numpy as np
import pandas as pd
from pyproj import Transformer
from scipy.spatial import cKDTree
from scipy.stats import spearmanr

from config import (ROOT, PROCESSED, MIN_YEAR, TEST_FROM_YEAR, EASTING, NORTHING, DISTRICT,
                    HOTSPOT_MIN_COLLISIONS, SEVERITY_WEIGHT, parquet_path)
from hotspot_utils import cluster_all


def stability_check(df: pd.DataFrame) -> None:
    """Fit on the early years, then see whether the same places stay dangerous later."""
    tr = df[df.accident_year < TEST_FROM_YEAR].reset_index(drop=True)
    te = df[df.accident_year >= TEST_FROM_YEAR].reset_index(drop=True)
    n_tr, n_te = tr.accident_year.nunique(), te.accident_year.nunique()
    n_all = df.accident_year.nunique()
    min_n = round(HOTSPOT_MIN_COLLISIONS * n_tr / n_all)     # same collisions-per-year threshold

    tr["cl"] = cluster_all(tr[[EASTING, NORTHING]].to_numpy(), tr[DISTRICT].to_numpy(), min_cluster=min_n)
    core = tr[tr.cl >= 0]
    tree = cKDTree(core[[EASTING, NORTHING]].to_numpy())
    dist, nn = tree.query(te[[EASTING, NORTHING]].to_numpy(), distance_upper_bound=50)  # within 50 m
    te["cl"] = np.where(np.isfinite(dist), core.cl.to_numpy()[np.minimum(nn, len(core) - 1)], -1)

    rate_tr = tr[tr.cl >= 0].groupby("cl").w.sum() / n_tr
    rate_te = te[te.cl >= 0].groupby("cl").w.sum() / n_te
    h = pd.DataFrame({"train_rate": rate_tr}).join(rate_te.rename("test_rate")).fillna({"test_rate": 0})
    top = h.sort_values("train_rate", ascending=False).head(100)
    res = pd.Series({
        "hotspots_found_in_training_years": len(h),
        "share_of_training_collisions_in_hotspots_%": round(100 * (tr.cl >= 0).mean(), 1),
        "share_of_test_collisions_inside_those_hotspots_%": round(100 * (te.cl >= 0).mean(), 1),
        "spearman_train_rate_vs_test_rate": round(spearmanr(h.train_rate, h.test_rate).statistic, 3),
        "top100_test_rate_vs_average_hotspot (lift)": round(top.test_rate.mean() / h.test_rate.mean(), 2),
        "top100_test_rate_vs_own_train_rate (persistence)": round(top.test_rate.sum() / top.train_rate.sum(), 2),
        "hotspots_with_zero_test_collisions_%": round(100 * (h.test_rate == 0).mean(), 1),
    })
    out = ROOT / "reports" / "tables"
    out.mkdir(parents=True, exist_ok=True)
    res.to_csv(out / "clustering_stability.csv", header=["value"])
    print("\nOut-of-time stability (fit <%d, test >=%d):" % (TEST_FROM_YEAR, TEST_FROM_YEAR))
    print(res.to_string())


def main() -> None:
    t0 = time.time()
    cols = ["accident_index", "accident_year", "accident_severity", DISTRICT, EASTING, NORTHING]
    df = pd.read_parquet(parquet_path("features"), columns=cols)
    if MIN_YEAR:
        df = df[df.accident_year >= MIN_YEAR].reset_index(drop=True)
    df["w"] = df.accident_severity.map(SEVERITY_WEIGHT).astype("float32")
    print(f"  {len(df):,} collisions, {df[DISTRICT].nunique()} districts")

    stability_check(df)

    df["cluster_id"] = cluster_all(df[[EASTING, NORTHING]].to_numpy(), df[DISTRICT].to_numpy())
    n_hot = df.cluster_id.max() + 1
    print(f"\n  final: {n_hot:,} hotspots, {(df.cluster_id >= 0).mean():.1%} of collisions inside one")
    df[["accident_index", "cluster_id"]].to_parquet(PROCESSED / "collision_clusters.parquet", index=False)

    c = df[df.cluster_id >= 0].copy()
    c["fatal"] = (c.accident_severity == 1).astype(int)
    c["serious"] = (c.accident_severity == 2).astype(int)
    c["cell"] = (c[EASTING] // 100).astype(int).astype(str) + "_" + (c[NORTHING] // 100).astype(int).astype(str)
    g = c.groupby("cluster_id")
    h = pd.DataFrame({
        "district": g[DISTRICT].agg(lambda s: s.mode().iat[0]),
        "n_accidents": g.size(),
        "n_fatal": g.fatal.sum(),
        "n_serious": g.serious.sum(),
        "mean_severity": g.accident_severity.mean(),
        "weighted_score": g.w.sum(),
        "n_cells": g.cell.nunique(),            # distinct 100 m grid cells, kept for schema compatibility
        "centre_e": g[EASTING].mean(),
        "centre_n": g[NORTHING].mean(),
        "diameter_m": np.hypot(g[EASTING].agg(np.ptp), g[NORTHING].agg(np.ptp)).round(0),
    })
    lon, lat = Transformer.from_crs("EPSG:27700", "EPSG:4326", always_xy=True).transform(
        h.centre_e.to_numpy(), h.centre_n.to_numpy())          # metres -> lat/lon for the map
    h["center_lat"], h["center_lon"] = lat, lon
    h.index.name = "cluster_id"
    h.reset_index().to_csv(PROCESSED / "hotspots_stats.csv", index=False)
    print(h[["n_accidents", "diameter_m"]].describe().round(0).to_string())
    print(f"  done in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    sys.exit(main())
