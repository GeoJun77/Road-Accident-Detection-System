"""Everything the front end needs once at start-up: labels, filter options, headline counts, results."""
from fastapi import APIRouter

from .. import labels as L
from ..db import fetch, hotspot_counts
from ..filters import FIRST_YEAR, LAST_YEAR
from ..model import load_model, results

router = APIRouter(tags=["meta"])


@router.get("/meta")
def meta():
    districts = fetch("SELECT district, count(*) AS n FROM collision WHERE district IS NOT NULL GROUP BY 1")
    return {
        "years": {"first": FIRST_YEAR, "last": LAST_YEAR},
        "counts": hotspot_counts(),
        "districts": sorted(({"code": d["district"], "name": L.district_name(d["district"]), "n": d["n"]}
                             for d in districts), key=lambda d: d["name"]),
        "labels": {
            "severity": L.SEVERITY, "day_of_week": L.DAY_OF_WEEK, "light": L.LIGHT, "weather": L.WEATHER,
            "surface": L.SURFACE, "road_type": L.ROAD_TYPE, "urban_rural": L.URBAN_RURAL,
            "junction": L.JUNCTION,
        },
        "risk_levels": L.RISK_LEVELS,
        "speed_limits": L.SPEED_LIMITS,
        "road_users": [{"key": k, "label": v[0]} for k, v in L.ROAD_USER.items()],
        "light_scopes": [{"key": k, "label": v[0]} for k, v in L.LIGHT_SCOPE.items()],
        "conditions": [{"key": k, "label": v[0]} for k, v in L.CONDITIONS.items()],
        "notes": {"severity_trend": L.SEVERITY_TREND_NOTE, "traffic": L.TRAFFIC_NOTE},
    }


@router.get("/results")
def pipeline_results():
    """Validation results written by the pipeline (Method page)."""
    model = load_model()
    return {
        "clustering_stability": results("clustering_stability"),
        "severity_model": results("severity_model_results"),
        "hotspot_forecast": results("hotspot_forecast_results"),
        "ranking_evaluation": results("ranking_evaluation"),
        "severity_calibration": results("severity_calibration"),
        "model_reference": None if model is None else {
            k: model["reference"][k] for k in ("years", "n", "actual_ksi_rate")},
    }
