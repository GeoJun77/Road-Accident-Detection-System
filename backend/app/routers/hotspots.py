"""Hotspot map: the hotspots matching the filters, one hotspot in detail, and a heatmap of all collisions."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query

from ..db import fetch, fetch_one
from ..filters import CollisionFilter, collision_filter
from ..labels import district_name

router = APIRouter(tags=["hotspots"])
RiskLevel = Literal["Critical", "High", "Medium", "Low"]

# Same weights as pipeline/config.py SEVERITY_WEIGHT (fatal 10, serious 3, slight 1).
HARM = "CASE accident_severity WHEN 1 THEN 10 WHEN 2 THEN 3 ELSE 1 END"
# Expected vs actual: the 2015-2022 harm per year is what one would expect for 2023-2025 if the place
# stayed the same; the 2021-2025 rate is the recent level the 2026-2028 forecast starts from.
# Computed on all collisions, whatever the filters: these are properties of the place.
BACKTEST_SQL = f"""
    SELECT cluster_id,
           coalesce(sum({HARM}) FILTER (WHERE accident_year BETWEEN 2015 AND 2022), 0) / 8.0 AS expected_2023_25,
           coalesce(sum({HARM}) FILTER (WHERE accident_year BETWEEN 2023 AND 2025), 0) / 3.0 AS actual_2023_25,
           coalesce(sum({HARM}) FILTER (WHERE accident_year BETWEEN 2021 AND 2025), 0) / 5.0 AS recent_2021_25
    FROM collision WHERE cluster_id >= 0"""


def backtest(cluster_id: int | None = None) -> dict[int, dict]:
    """Harm per year (fatal 10, serious 3, slight 1) of each hotspot: 2015-2022, 2023-2025 and 2021-2025."""
    if cluster_id is None:
        rows = fetch(BACKTEST_SQL + " GROUP BY 1")
    else:
        rows = fetch(BACKTEST_SQL + " AND cluster_id = :id GROUP BY 1", {"id": cluster_id})
    return {r["cluster_id"]: {k: round(float(v), 2) for k, v in r.items() if k != "cluster_id"} for r in rows}

PROFILE_SQL = """
    SELECT avg((light_conditions IN (4,5,6,7))::int)::float AS dark,
           avg((road_surface_conditions = 2)::int)::float AS wet,
           avg(pedestrian_involved)::float AS pedestrian, avg(has_bicycle)::float AS bicycle,
           avg(has_motorcycle)::float AS motorcycle, avg(has_hgv)::float AS hgv,
           avg((junction_detail <> 0)::int)::float AS junction
    FROM collision"""


@router.get("/hotspots")
def hotspots(levels: list[RiskLevel] = Query(["Critical"]), f: CollisionFilter = Depends(collision_filter)):
    """Hotspots of the chosen risk levels, with their collisions counted under the filters."""
    rows = fetch(f"""
        SELECT h.cluster_id, h.district, h.risk_level, h.risk_score, h.n_accidents, h.diameter_m,
               h.forecast_rank, h.forecast_score_per_year,
               ST_X(h.geom::geometry) AS lon, ST_Y(h.geom::geometry) AS lat,
               count(*) AS n_period,
               count(*) FILTER (WHERE c.accident_severity = 1) AS fatal,
               count(*) FILTER (WHERE c.accident_severity = 2) AS serious
        FROM hotspot h JOIN collision c USING (cluster_id)
        WHERE h.risk_level = ANY(:levels) AND {f.sql}
        GROUP BY h.cluster_id""", {**f.params, "levels": list(levels)})
    bt = backtest()
    return [{**r, **bt.get(r["cluster_id"], {}), "district_name": district_name(r["district"])} for r in rows]


@router.get("/hotspots/{cluster_id}")
def hotspot_detail(cluster_id: int, f: CollisionFilter = Depends(collision_filter)):
    """One hotspot: its numbers, collisions per year, when they happen, and its profile against GB."""
    h = fetch_one("""SELECT cluster_id, district, n_accidents, n_fatal, n_serious, weighted_score, diameter_m,
                            risk_score, risk_level, forecast_score_per_year, forecast_rank,
                            ST_X(geom::geometry) AS lon, ST_Y(geom::geometry) AS lat
                     FROM hotspot WHERE cluster_id = :id""", {"id": cluster_id})
    if h is None:
        raise HTTPException(404, f"No hotspot {cluster_id}")
    p = {"id": cluster_id}
    per_year = {r["year"]: r for r in fetch("""
        SELECT accident_year AS year,
               count(*) FILTER (WHERE accident_severity = 1) AS fatal,
               count(*) FILTER (WHERE accident_severity = 2) AS serious,
               count(*) FILTER (WHERE accident_severity = 3) AS slight
        FROM collision WHERE cluster_id = :id GROUP BY 1""", p)}
    profile = fetch_one(PROFILE_SQL + " WHERE cluster_id = :id", p)
    speed = fetch_one("SELECT mode() WITHIN GROUP (ORDER BY speed_limit) AS speed FROM collision "
                      "WHERE cluster_id = :id", p)["speed"]
    return {
        "hotspot": {**h, "district_name": district_name(h["district"])},
        "backtest": backtest(cluster_id).get(cluster_id),
        "per_year": [per_year.get(y, {"year": y, "fatal": 0, "serious": 0, "slight": 0})
                     for y in range(2015, 2026)],
        "when": fetch("""SELECT day_of_week, hour, count(*) AS n FROM collision
                         WHERE cluster_id = :id AND hour IS NOT NULL GROUP BY 1, 2""", p),
        "profile": {"hotspot": profile, "great_britain": fetch_one(PROFILE_SQL), "usual_speed_limit": speed},
        "collisions": fetch(f"""
            SELECT c.accident_index, c.accident_ts, c.accident_severity,
                   ST_Y(c.geom::geometry) AS lat, ST_X(c.geom::geometry) AS lon
            FROM collision c WHERE c.cluster_id = :id AND {f.sql}""", {**p, **f.params}),
    }


@router.get("/heatmap")
def heatmap(f: CollisionFilter = Depends(collision_filter)):
    """All collisions counted on a ~1 km grid (0.01 degree), for a heatmap layer."""
    return fetch(f"""
        SELECT round(ST_Y(c.geom::geometry)::numeric, 2)::float AS lat,
               round(ST_X(c.geom::geometry)::numeric, 2)::float AS lon, count(*) AS n
        FROM collision c WHERE {f.sql} GROUP BY 1, 2""", f.params)
