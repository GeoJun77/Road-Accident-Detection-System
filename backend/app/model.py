"""Severity model and saved pipeline results.

The model file is not in git under data/ (ignored). It is looked up, first match wins:
  1. SEVERITY_MODEL_PATH environment variable
  2. data/processed/severity_model.joblib   (written by pipeline/06_severity_model.py)
  3. models/severity_model.joblib           (copy shipped with a deployment)
"""
import json
import os
from functools import lru_cache

import joblib
import numpy as np
import pandas as pd

from .db import ROOT

RUSH_HOURS = {7, 8, 9, 16, 17, 18}
SEASON = {12: "winter", 1: "winter", 2: "winter", 3: "spring", 4: "spring", 5: "spring",
          6: "summer", 7: "summer", 8: "summer", 9: "autumn", 10: "autumn", 11: "autumn"}


def model_path():
    candidates = [os.getenv("SEVERITY_MODEL_PATH"), ROOT / "data" / "processed" / "severity_model.joblib",
                  ROOT / "models" / "severity_model.joblib"]
    for p in candidates:
        if p and os.path.exists(p):
            return p
    return None


@lru_cache(maxsize=1)
def load_model():
    path = model_path()
    if path is None:
        return None
    model = joblib.load(path)
    return model if "reference" in model else None


@lru_cache(maxsize=None)
def results(name: str) -> dict:
    """A JSON file from reports/ (written by the pipeline), or {} if it is missing."""
    p = ROOT / "reports" / f"{name}.json"
    return json.loads(p.read_text()) if p.exists() else {}


def scenario_frame(model: dict, s: dict) -> pd.DataFrame:
    """Turn a scenario into the 23 model features, derived exactly as in pipeline/03_features.py."""
    hour, month = s["hour"], s["month"]
    row = {
        "road_type": s["road_type"], "light_conditions": s["light_conditions"],
        "weather_conditions": s["weather_conditions"], "road_surface_conditions": s["road_surface_conditions"],
        "urban_or_rural_area": s["urban_or_rural_area"], "junction_detail": s["junction_detail"],
        "speed_limit": float(s["speed_limit"]), "day_of_week": s["day_of_week"], "season": SEASON[month],
        "number_of_vehicles": s["number_of_vehicles"], "hour": hour, "month": month,
        "is_weekend": int(s["day_of_week"] in (1, 7)), "is_night": int(hour >= 22 or hour < 6),
        "is_rush_hour": int(hour in RUSH_HOURS),
        "has_motorcycle": int(s["motorcycle"]), "has_bicycle": int(s["bicycle"]), "has_hgv": int(s["hgv"]),
        "has_bus": int(s["bus"]), "pedestrian_involved": int(s["pedestrian"]),
        "min_driver_age": s["driver_age"], "avg_vehicle_age": np.nan,     # unknown: the model handles NaN
        "young_driver": int(s["driver_age"] <= 24),
    }
    X = pd.DataFrame([row])[model["features"]]
    # match the dtypes the encoder saw in training (e.g. speed_limit is float there: 30.0, not 30)
    enc = model["pipeline"].named_steps["prep"].named_transformers_["cat"]
    for col, cats in zip(enc.feature_names_in_, enc.categories_):
        X[col] = X[col].astype(cats.dtype) if not pd.isna(X[col].iloc[0]) else np.nan
    return X


def score(model: dict, X: pd.DataFrame) -> dict:
    """Model scores turned into percentiles of real collisions from the test years.

    The model was trained with class weights, so its raw probabilities are inflated: we report where a
    scenario ranks among real collisions (percentile) and how it compares with the median collision.
    """
    p = model["pipeline"].predict_proba(X)[0]           # classes 1 fatal, 2 serious, 3 slight
    ref = model["reference"]
    levels = np.array(ref["quantile_levels"])
    ksi, fatal = p[0] + p[1], p[0]
    return {
        "ksi_pct": 100 * float(np.interp(ksi, ref["ksi_score_quantiles"], levels)),
        "fatal_pct": 100 * float(np.interp(fatal, ref["fatal_score_quantiles"], levels)),
        "ksi_ratio": float(ksi / np.median(ref["ksi_score_quantiles"][90:111])),
        "fatal_ratio": float(fatal / np.median(ref["fatal_score_quantiles"][90:111])),
    }
