"""Step 4b - risk score per hotspot.

Old score: n_accidents * (4 - mean_severity), min-max scaled. One huge cluster set the maximum,
so almost every other hotspot scored ~0.

New score:
  weighted_score = sum of severity weights of the hotspot's collisions
                   (fatal = 10, serious = 3, slight = 1, see SEVERITY_WEIGHT in config.py)
  risk_score     = percentile rank of weighted_score, 0-100  (robust to outliers)
  risk_level     = Critical (top 5%), High (next 15%), Medium (next 30%), Low (rest)

Note: this ranks places by how many / how severe collisions happened there. We have no traffic-volume
data, so busy roads naturally rank higher; it is NOT a per-vehicle risk.

Output: data/processed/hotspots.csv  (same columns as before, so the DB loader keeps working)
        data/processed/hotspots_detail.csv  (extra columns for the report / dashboard)
Run:    python pipeline/04b_risk_score.py   (after 04_clustering.py)
"""
import sys

import pandas as pd

from config import PROCESSED

CORE_COLUMNS = ["cluster_id", "center_lat", "center_lon", "n_accidents", "n_fatal",
                "mean_severity", "n_cells", "risk_score"]


def main() -> None:
    h = pd.read_csv(PROCESSED / "hotspots_stats.csv")
    h["risk_score"] = (100 * h.weighted_score.rank(pct=True)).round(1)
    h["risk_level"] = pd.cut(h.risk_score, [0, 50, 80, 95, 100],
                             labels=["Low", "Medium", "High", "Critical"], include_lowest=True)
    h = h.sort_values(["weighted_score", "n_fatal"], ascending=False)

    h[CORE_COLUMNS].to_csv(PROCESSED / "hotspots.csv", index=False)
    h.to_csv(PROCESSED / "hotspots_detail.csv", index=False)
    print(f"  {len(h):,} hotspots written to hotspots.csv")
    print(h.risk_level.value_counts().to_string())
    print("\nTop 10 hotspots:")
    print(h[["cluster_id", "district", "n_accidents", "n_fatal", "n_serious", "diameter_m",
             "weighted_score", "risk_score"]].head(10).to_string(index=False))


if __name__ == "__main__":
    sys.exit(main())
