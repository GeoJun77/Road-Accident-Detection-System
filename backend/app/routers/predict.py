"""Prediction: severity risk of a collision scenario, the local profile of a place, the hotspot forecast."""
from fastapi import APIRouter, HTTPException, Query

from ..db import fetch, fetch_one, hotspot_counts
from ..labels import JUNCTION, ROAD_TYPE, SPEED_LIMITS, district_name
from ..model import load_calibration, load_model, results, scenario_frame, score
from ..schemas import Scenario

router = APIRouter(tags=["prediction"])


def _model():
    model = load_model()
    if model is None:
        raise HTTPException(503, "The severity model is not available on this server. "
                                 "Run pipeline/06_severity_model.py or set SEVERITY_MODEL_PATH.")
    return model


@router.get("/model")
def model_info():
    """What the front end shows next to a prediction: reference years, test results, top inputs."""
    model = _model()
    sev = results("severity_model_results")
    return {
        "reference": {k: model["reference"][k] for k in ("years", "n", "actual_ksi_rate")},
        "test_results": sev.get("test_results", {}).get("Gradient boosting", {}),
        "top_features": sev.get("top_features", {}),
        "calibration": (load_calibration() or {}).get("years"),
    }


@router.post("/predict")
def predict(s: Scenario):
    """Severity risk of one scenario, as percentiles of the real collisions of the test years."""
    model = _model()
    return score(model, scenario_frame(model, s.model_dump()))


@router.get("/area")
def area(lat: float = Query(..., ge=49.0, le=61.0), lon: float = Query(..., ge=-8.7, le=2.0),
         radius: int = Query(300, ge=50, le=1000)):
    """What really happened around a point, and the road fields most often recorded there.

    Used to place a scenario on a real road: the suggestions fill in the form, they are not model inputs
    by themselves (the place is not a feature of the model).
    """
    r = fetch_one("""
        SELECT count(*) AS n, avg((accident_severity <= 2)::int)::float AS ksi_share,
               count(*) FILTER (WHERE accident_severity = 1) AS fatal,
               mode() WITHIN GROUP (ORDER BY speed_limit) AS speed_limit,
               mode() WITHIN GROUP (ORDER BY road_type) AS road_type,
               mode() WITHIN GROUP (ORDER BY urban_or_rural_area) AS urban_or_rural_area,
               mode() WITHIN GROUP (ORDER BY junction_detail) AS junction_detail
        FROM collision
        WHERE ST_DWithin(geom, ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography, :r)""",
        {"lon": lon, "lat": lat, "r": float(radius)})
    suggest = {}
    if r["n"]:
        if r["speed_limit"] is not None:
            suggest["speed_limit"] = min(SPEED_LIMITS, key=lambda s: abs(s - r["speed_limit"]))
        if r["road_type"] in ROAD_TYPE:
            suggest["road_type"] = r["road_type"]
        if r["urban_or_rural_area"] in (1, 2):
            suggest["urban_or_rural_area"] = r["urban_or_rural_area"]
        if r["junction_detail"] in JUNCTION:
            suggest["junction_detail"] = r["junction_detail"]
    return {"lat": lat, "lon": lon, "radius": radius, "n": r["n"], "fatal": r["fatal"],
            "ksi_share": r["ksi_share"], "suggest": suggest}


@router.get("/forecast")
def forecast(n: int = Query(50, ge=10, le=200)):
    """Top hotspots by forecast severity-weighted collisions per year in 2026-2028, with the test metrics."""
    fr = results("hotspot_forecast_results")
    # forecast_rank counts all forecast places, some of which match no hotspot of the map (they gave
    # gaps: 1, 4, 5...). `rank` re-numbers the hotspots of the map without gaps; both are returned.
    rows = fetch("""
        SELECT row_number() OVER (ORDER BY forecast_rank) AS rank, forecast_rank, cluster_id, district,
               risk_level, forecast_score_per_year, n_accidents, n_fatal, n_serious,
               ST_Y(geom::geometry) AS lat, ST_X(geom::geometry) AS lon
        FROM hotspot WHERE forecast_rank IS NOT NULL ORDER BY forecast_rank LIMIT :n""", {"n": n})
    return {
        "metrics": {"ranking": fr.get("ranking_metrics", {}), "mae": fr.get("mae", {}),
                    "forecast_hotspots": fr.get("forecast_hotspots"),
                    "matched_hotspots": fr.get("matched_hotspots")},
        "counts": hotspot_counts(),
        "hotspots": [{**r, "district_name": district_name(r["district"])} for r in rows],
    }
