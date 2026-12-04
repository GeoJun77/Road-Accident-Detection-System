"""Statistics: when, where and to whom collisions happen, for Great Britain or one district."""
from fastapi import APIRouter, Depends, HTTPException, Query

from ..db import fetch, fetch_one
from ..filters import years
from ..labels import CONDITIONS, district_name

router = APIRouter(tags=["statistics"])
KSI = "100.0 * avg((accident_severity <= 2)::int)"
FATAL = "100.0 * avg((accident_severity = 1)::int)"


@router.get("/stats")
def stats(yr: tuple[int, int] = Depends(years),
          district: str | None = Query(None, pattern=r"^[ENSW]\d{8}$")):
    scope = "c.accident_year BETWEEN :y0 AND :y1" + (" AND c.district = :d" if district else "")
    p = {"y0": yr[0], "y1": yr[1], "d": district}
    totals = fetch_one(f"""
        SELECT count(*) AS collisions, count(*) FILTER (WHERE accident_severity = 1) AS fatal,
               count(*) FILTER (WHERE accident_severity = 2) AS serious,
               count(DISTINCT cluster_id) FILTER (WHERE cluster_id >= 0) AS hotspots
        FROM collision c WHERE {scope}""", p)
    if district and not totals["collisions"]:
        raise HTTPException(404, f"No collision in district {district} for these years")

    out = {
        "scope": {"y0": yr[0], "y1": yr[1], "district": district,
                  "name": district_name(district) if district else "Great Britain"},
        "totals": totals,
        "per_year": fetch(f"""SELECT accident_year AS year, count(*) AS collisions, {KSI}::float AS ksi_pct
                              FROM collision c WHERE {scope} GROUP BY 1 ORDER BY 1""", p),
        "hour_day": fetch(f"""SELECT day_of_week, hour, count(*) AS n, {KSI}::float AS ksi_pct
                              FROM collision c WHERE {scope} AND hour IS NOT NULL GROUP BY 1, 2""", p),
        "road_users": fetch(f"""
            SELECT u.name, count(*) AS n, {KSI}::float AS ksi_pct, {FATAL}::float AS fatal_pct
            FROM collision c, LATERAL (VALUES ('Pedestrian', c.pedestrian_involved), ('Bicycle', c.has_bicycle),
                                             ('Motorcycle', c.has_motorcycle), ('HGV', c.has_hgv),
                                             ('Bus or coach', c.has_bus), ('All collisions', 1)) AS u(name, flag)
            WHERE {scope} AND u.flag = 1 GROUP BY 1 ORDER BY 3 DESC""", p),
        "speed_limits": fetch(f"""
            SELECT speed_limit, count(*) AS n, {KSI}::float AS ksi_pct, {FATAL}::float AS fatal_pct
            FROM collision c WHERE {scope} AND speed_limit IN (20, 30, 40, 50, 60, 70)
            GROUP BY 1 ORDER BY 1""", p),
        "conditions": {},
    }
    for key, (_, col, mapping) in CONDITIONS.items():          # col is a fixed column name
        rows = fetch(f"""SELECT {col} AS code, count(*) AS n, {KSI}::float AS ksi_pct
                         FROM collision c WHERE {scope} AND {col} IS NOT NULL
                         GROUP BY 1 HAVING count(*) >= 50 ORDER BY 3 DESC""", p)
        out["conditions"][key] = [{**r, "label": mapping.get(r["code"], f"Code {r['code']}")} for r in rows]

    if not district:
        rows = fetch("""
            SELECT c.district, count(*) AS collisions, count(*) FILTER (WHERE accident_severity = 1) AS fatal,
                   round(100.0 * avg((accident_severity <= 2)::int), 1)::float AS ksi_pct,
                   (SELECT count(*) FROM hotspot h
                    WHERE h.district = c.district AND h.risk_level = 'Critical') AS critical
            FROM collision c WHERE c.accident_year BETWEEN :y0 AND :y1 AND c.district IS NOT NULL
            GROUP BY 1""", p)
        out["districts"] = [{**r, "name": district_name(r["district"])} for r in rows]
    return out
