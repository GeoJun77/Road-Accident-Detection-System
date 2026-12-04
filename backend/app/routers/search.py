"""Search: the retrieval component. A point and a radius in, the collisions around it out, ranked.

Ranking (SQL function collisions_near in sql/03_search.sql): most severe first, then closest, then most
recent. The spatial filter uses the GIST index on collision.geom, so a search over 1.25 M collisions
answers in milliseconds. Not cached, so the reported time is the real database time.
"""
import time

from fastapi import APIRouter, Depends, HTTPException, Query

from ..db import fetch
from ..filters import RoadUser, years
from ..labels import ROAD_USER

router = APIRouter(tags=["search"])
MAX_RESULTS = 5000


@router.get("/search")
def search(lat: float = Query(..., ge=49.0, le=61.0), lon: float = Query(..., ge=-8.7, le=2.0),
           radius: int = Query(500, ge=50, le=2000), yr: tuple[int, int] = Depends(years),
           severity: list[int] = Query([1, 2, 3], description="1 fatal, 2 serious, 3 slight"),
           road_user: RoadUser = "all", limit: int = Query(MAX_RESULTS, ge=1, le=MAX_RESULTS)):
    # Literal[1, 2, 3] rejects query strings ("1"), so the codes are checked here after int conversion.
    if not severity or not set(severity) <= {1, 2, 3}:
        raise HTTPException(422, "severity must be one or more of 1, 2, 3")
    t = time.perf_counter()
    rows = fetch(f"""
        SELECT n.accident_index, n.accident_ts, n.accident_severity, n.distance_m, n.speed_limit,
               n.number_of_vehicles, n.number_of_casualties, n.cluster_id, n.longitude AS lon,
               n.latitude AS lat, c.road_type, c.light_conditions, c.weather_conditions,
               c.road_surface_conditions, c.pedestrian_involved, c.has_bicycle, c.has_motorcycle
        FROM collisions_near(:lon, :lat, :r, :y0, :y1) n JOIN collision c USING (accident_index)
        WHERE n.accident_severity = ANY(:sev) AND {ROAD_USER[road_user][1]}
        ORDER BY n.rank_no""",
        {"lon": lon, "lat": lat, "r": float(radius), "y0": yr[0], "y1": yr[1], "sev": list(severity)},
        cache=False)
    elapsed_ms = 1000 * (time.perf_counter() - t)
    return {
        "query": {"lat": lat, "lon": lon, "radius": radius, "y0": yr[0], "y1": yr[1],
                  "severity": list(severity), "road_user": road_user},
        "elapsed_ms": round(elapsed_ms, 1),
        "total": len(rows),
        "fatal": sum(r["accident_severity"] == 1 for r in rows),
        "serious": sum(r["accident_severity"] == 2 for r in rows),
        "in_hotspot": sum(r["cluster_id"] >= 0 for r in rows),
        "results": [{"rank": i, **r} for i, r in enumerate(rows[:limit], start=1)],
    }
