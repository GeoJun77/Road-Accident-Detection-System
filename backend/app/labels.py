"""Readable labels for the numeric STATS19 codes, and the fixed SQL filters the API accepts.

Codes from the DfT STATS19 data guide. Unknown codes (-1, 9, 99) were already turned into NULL by
pipeline/02_clean.py. The front end receives these tables from /api/meta, so labels live in one place.
"""
import json
from pathlib import Path

SEVERITY = {1: "Fatal", 2: "Serious", 3: "Slight"}
RISK_LEVELS = ["Critical", "High", "Medium", "Low"]

DAY_OF_WEEK = {1: "Sun", 2: "Mon", 3: "Tue", 4: "Wed", 5: "Thu", 6: "Fri", 7: "Sat"}
LIGHT = {1: "Daylight", 4: "Dark, lit", 5: "Dark, lights unlit", 6: "Dark, no lighting", 7: "Dark, lighting unknown"}
WEATHER = {1: "Fine", 2: "Rain", 3: "Snow", 4: "Fine, high wind", 5: "Rain, high wind", 6: "Snow, high wind",
           7: "Fog or mist", 8: "Other"}
# Short forms of the official STATS20 wording in pipeline/labels.py (tested to stay a subset of it).
# Codes 6 "oil or diesel" and 7 "mud" belong to the old guide and never occur in 2015-2025.
SURFACE = {1: "Dry", 2: "Wet or damp", 3: "Snow", 4: "Frost or ice", 5: "Flood"}
ROAD_TYPE = {1: "Roundabout", 2: "One-way street", 3: "Dual carriageway", 6: "Single carriageway", 7: "Slip road"}
URBAN_RURAL = {1: "Urban", 2: "Rural"}
# The 1979-latest file uses a re-coded junction_detail: only 0, 13 and 16-19 occur in 2015-2025.
JUNCTION = {0: "Not at a junction", 13: "T or staggered junction", 16: "Crossroads",
            17: "More than four arms (not roundabout)", 18: "Private drive or entrance", 19: "Other junction"}
SPEED_LIMITS = [20, 30, 40, 50, 60, 70]

# Filters on the collision table (alias c). Keys are what the API accepts; values are (label, fixed SQL).
ROAD_USER = {
    "all": ("All collisions", "TRUE"),
    "pedestrian": ("Pedestrian involved", "c.pedestrian_involved = 1"),
    "bicycle": ("Bicycle involved", "c.has_bicycle = 1"),
    "motorcycle": ("Motorcycle involved", "c.has_motorcycle = 1"),
    "hgv": ("HGV involved", "c.has_hgv = 1"),
}
LIGHT_SCOPE = {
    "all": ("Day and night", "TRUE"),
    "daylight": ("Daylight only", "c.light_conditions = 1"),
    "dark": ("Darkness only", "c.light_conditions IN (4, 5, 6, 7)"),
}
# Condition breakdowns on the Statistics page: key -> (label, column, code labels). Columns are fixed.
CONDITIONS = {
    "light": ("Light", "light_conditions", LIGHT),
    "weather": ("Weather", "weather_conditions", WEATHER),
    "surface": ("Road surface", "road_surface_conditions", SURFACE),
    "road_type": ("Road type", "road_type", ROAD_TYPE),
}

# Local authority districts (ONS codes), names from the DfT data guide 2025. The pipeline maps every
# district to its 2025 code (pipeline/district_codes.py). Barnsley and Sheffield got new ONS codes in
# 2025 that the guide does not list yet: added by hand.
_DISTRICTS = json.loads((Path(__file__).parent / "data" / "districts.json").read_text(encoding="utf-8"))
_DISTRICTS.update({"E08000038": "Barnsley", "E08000039": "Sheffield"})


def district_name(code: str | None) -> str:
    if code is None:
        return "Unknown"
    return _DISTRICTS.get(code, code)


SEVERITY_TREND_NOTE = (
    "Serious and fatal shares are not comparable across years: police forces moved to new reporting "
    "systems (CRASH / COPA), which record more injuries as serious. Compare places, not years.")
TRAFFIC_NOTE = (
    "Hotspots show where collisions concentrate, not the risk per vehicle: STATS19 has no traffic volumes, "
    "so busy roads naturally record more collisions.")
