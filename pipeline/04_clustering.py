"""Step 4 - hotspot detection.

Why not run DBSCAN directly on every accident?
scikit-learn's DBSCAN builds neighbour lists in memory. On millions of points
it runs out of RAM. So we aggregate first:

  1. snap every accident to a ~110 m grid cell          (Spark, scales fine)
  2. count accidents and mean severity per cell          (Spark)
  3. keep only cells with >= MIN_ACCIDENTS_PER_CELL      (cuts 90%+ of cells)
  4. run DBSCAN on those cells, not on raw points        (now only ~10k points)
  5. a cluster of dense cells = a hotspot

This is also a good answer when the professor asks about scalability.

Run:  python 04_clustering.py
"""
import sys

import numpy as np
import pandas as pd
from pyspark.sql import functions as F
from sklearn.cluster import DBSCAN

from config import (parquet_path, GRID_SIZE, DBSCAN_EPS, DBSCAN_MIN_SAMPLES,
                    MIN_ACCIDENTS_PER_CELL)
from utils.spark_session import get_spark


def main() -> None:
    spark = get_spark("04_clustering")
    df = spark.read.parquet(str(parquet_path("collision_clean")))

    # 1 + 2: snap to grid and aggregate
    cells = (
        df.withColumn("cell_lat", F.round(F.col("latitude") / GRID_SIZE) * GRID_SIZE)
          .withColumn("cell_lon", F.round(F.col("longitude") / GRID_SIZE) * GRID_SIZE)
          .groupBy("cell_lat", "cell_lon")
          .agg(
              F.count("*").alias("n_accidents"),
              # severity is 1=fatal .. 3=slight, so lower mean = more severe
              F.avg("accident_severity").alias("mean_severity"),
              F.sum(F.when(F.col("accident_severity") == 1, 1).otherwise(0)).alias("n_fatal"),
          )
    )

    # 3: keep dense cells only
    dense = cells.filter(F.col("n_accidents") >= MIN_ACCIDENTS_PER_CELL)
    pdf = dense.toPandas()
    print(f"  {cells.count():,} cells -> {len(pdf):,} dense cells")

    if pdf.empty:
        print("  nothing to cluster, lower MIN_ACCIDENTS_PER_CELL in config.py")
        spark.stop()
        return

    # 4: DBSCAN on the dense cells
    coords = pdf[["cell_lat", "cell_lon"]].to_numpy()
    labels = DBSCAN(eps=DBSCAN_EPS, min_samples=DBSCAN_MIN_SAMPLES).fit_predict(coords)
    pdf["cluster_id"] = labels

    n_clusters = len(set(labels)) - (1 if -1 in labels else 0)
    print(f"  {n_clusters:,} hotspots, {(labels == -1).sum():,} cells left as noise")

    # 5: one row per hotspot
    hotspots = (
        pdf[pdf.cluster_id != -1]
        .groupby("cluster_id")
        .apply(lambda g: pd.Series({
            "center_lat": np.average(g.cell_lat, weights=g.n_accidents),
            "center_lon": np.average(g.cell_lon, weights=g.n_accidents),
            "n_accidents": int(g.n_accidents.sum()),
            "n_fatal": int(g.n_fatal.sum()),
            "mean_severity": float(np.average(g.mean_severity, weights=g.n_accidents)),
            "n_cells": len(g),
        }), include_groups=False)
        .reset_index()
    )

    # risk score: more accidents and more severe = higher risk, scaled 0-100
    raw = hotspots.n_accidents * (4 - hotspots.mean_severity)
    hotspots["risk_score"] = (100 * (raw - raw.min()) / (raw.max() - raw.min() or 1)).round(1)
    hotspots = hotspots.sort_values("risk_score", ascending=False)

    # CSV, not Parquet: this is a small result file (~1k rows), it needs no
    # columnar format, and staying dependency-free keeps setup simple.
    out = parquet_path("hotspots").with_suffix(".csv")
    hotspots.to_csv(out, index=False)
    print(f"  written to {out.name}")
    print(hotspots.head(10).to_string(index=False))
    spark.stop()


if __name__ == "__main__":
    sys.exit(main())
