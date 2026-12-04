"""Readable labels for the numeric STATS19 codes, and the filters shared by several pages.

Codes from the DfT STATS19 data guide (light, weather, surface, road type and urban/rural from the EDA
notebook). Unknown codes (-1, 9, 99) were already turned into NULL by 02_clean.py.
"""
import json
from pathlib import Path

SEVERITY = {1: "Fatal", 2: "Serious", 3: "Slight"}
SEVERITY_COLOR = {1: [127, 29, 29], 2: [225, 87, 89], 3: [242, 142, 43]}   # RGB, dark red -> orange
RISK_LEVELS = ["Critical", "High", "Medium", "Low"]
RISK_COLOR = {"Critical": [127, 29, 29], "High": [225, 87, 89], "Medium": [242, 142, 43], "Low": [237, 201, 72]}

DAY_OF_WEEK = {1: "Sun", 2: "Mon", 3: "Tue", 4: "Wed", 5: "Thu", 6: "Fri", 7: "Sat"}
DAY_ORDER = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

LIGHT = {1: "Daylight", 4: "Dark, lit", 5: "Dark, lights unlit", 6: "Dark, no lighting", 7: "Dark, lighting unknown"}
WEATHER = {1: "Fine", 2: "Rain", 3: "Snow", 4: "Fine, high wind", 5: "Rain, high wind", 6: "Snow, high wind",
           7: "Fog or mist", 8: "Other"}
SURFACE = {1: "Dry", 2: "Wet or damp", 3: "Snow", 4: "Frost or ice", 5: "Flood", 6: "Oil or diesel", 7: "Mud"}
ROAD_TYPE = {1: "Roundabout", 2: "One-way street", 3: "Dual carriageway", 6: "Single carriageway", 7: "Slip road"}
URBAN_RURAL = {1: "Urban", 2: "Rural"}
# The 1979-latest file uses a re-coded junction_detail: only 0, 13 and 16-19 occur in 2015-2025.
# 0 = not at a junction (or within 20 m). The other codes still need the official guide: any code
# other than 0 is treated as "at a junction".
JUNCTION = {0: "Not at a junction", 13: "T or staggered junction", 16: "Crossroads",
            17: "More than four arms (not roundabout)", 18: "Private drive or entrance", 19: "Other junction"}
SPEED_LIMITS = [20, 30, 40, 50, 60, 70]

# Filters on the collision table. Keys are what the user sees; values are fixed SQL fragments
# (never built from user input), so they are safe to paste into a query.
ROAD_USER_FILTER = {
    "All collisions": "TRUE",
    "Pedestrian involved": "c.pedestrian_involved = 1",
    "Bicycle involved": "c.has_bicycle = 1",
    "Motorcycle involved": "c.has_motorcycle = 1",
    "HGV involved": "c.has_hgv = 1",
}
LIGHT_FILTER = {
    "Day and night": "TRUE",
    "Daylight only": "c.light_conditions = 1",
    "Darkness only": "c.light_conditions IN (4, 5, 6, 7)",
}


# Local authority districts (ONS codes), names from the DfT data guide 2025 (dashboard/lib/districts.json).
# Three codes used in the data are missing from the guide: added by hand. Barnsley and Sheffield got new ONS
# codes in 2025, so their 2025 collisions carry a different code from 2015-2024.
_DISTRICTS = json.loads((Path(__file__).with_name("districts.json")).read_text(encoding="utf-8"))
_DISTRICTS.update({"E07000246": "Somerset West and Taunton", "E08000038": "Barnsley (2025 code)",
                   "E08000039": "Sheffield (2025 code)"})


def district_name(code) -> str:
    if code is None or code != code:
        return "Unknown"
    return _DISTRICTS.get(code, code)


def label(mapping: dict, code) -> str:
    if code is None or code != code:          # None or NaN
        return "Unknown"
    return mapping.get(int(code), f"Code {int(code)}")


SEVERITY_TREND_NOTE = (
    "Serious and fatal shares are not comparable across years: police forces moved to new reporting "
    "systems (CRASH / COPA), which record more injuries as serious. Compare places, not years.")
TRAFFIC_NOTE = (
    "Hotspots show where collisions concentrate, not the risk per vehicle: STATS19 has no traffic volumes, "
    "so busy roads naturally record more collisions.")
