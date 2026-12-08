"""STATS19 code -> text label tables, for the dashboard and for charts.

features.parquet stores the categorical columns as numeric STATS19 codes. This module turns them into text.

Where each table comes from
  * junction_detail, road_type, light_conditions, weather_conditions, road_surface_conditions, accident_severity:
    DfT "STATS20: instructions for the completion of road collision reports", 2024 edition (last updated
    27 Nov 2025), items 1.16a, 1.14, 1.21, 1.22, 1.23 and 1.4a. Wording follows the document.
  * day_of_week: 1 = Sunday ... 7 = Saturday (checked against `date` in features.parquet: matches in 100% of rows).
  * urban_or_rural_area: a field DfT derives, so it is not in STATS20. The labels are the DfT open-data guide
    convention (1 urban, 2 rural, 3 unallocated, -1 missing). Not re-checked against the guide when this was written.

Things the dashboard must know
  * junction_detail is in the 2024 FORMAT for every year. The 2024 specification removed 'roundabout' and
    'slip road' from this field, and DfT converts older data to it. DfT warns that the switch caused a step change:
    in this data the share of missing junction_detail rises from 2.3% (2023) to 6.9% (2024) and 8.0% (2025), and
    'Other junction' from 2.2% (2015) to 6.7% (2025). Do not read trends in junction type as real changes.
  * Codes 99 ('Unknown, self-reported only') and 9 (road_type, weather, surface) do not occur in this data;
    they are listed so the tables stay complete if the source changes.
  * A missing value (NaN) in junction_detail means 'no data' or 'not applicable' (roundabout / slip road).

Usage
    from labels import add_labels, label
    df = add_labels(df)                          # adds road_type_label, light_conditions_label, ...
    label("junction_detail", 13)                 # 'T or staggered junction'
Command line (repo root)
    python pipeline/labels.py --check            # find codes in features.parquet that have no label
    python pipeline/labels.py --json labels.json # export all tables for the dashboard
"""
import json
import sys

ACCIDENT_SEVERITY = {1: "Fatal", 2: "Serious", 3: "Slight"}

DAY_OF_WEEK = {1: "Sunday", 2: "Monday", 3: "Tuesday", 4: "Wednesday", 5: "Thursday", 6: "Friday", 7: "Saturday"}

ROAD_TYPE = {
    1: "Roundabout",
    2: "One way street",
    3: "Dual carriageway",
    6: "Single carriageway",
    7: "Slip road",
    9: "Unknown (self-reported only)",
}

JUNCTION_DETAIL = {
    0: "Not at or within 20 metres of junction",
    13: "T or staggered junction",
    16: "Crossroads",
    17: "Junction - more than 4 arms (not a roundabout)",
    18: "Using private drive or entrance",
    19: "Other junction",
    99: "Unknown (self-reported only)",
}

LIGHT_CONDITIONS = {
    1: "Daylight",
    4: "Darkness: street lights present and lit",
    5: "Darkness: street lights present but unlit",
    6: "Darkness: no street lighting",
    7: "Darkness: street lighting unknown",
}

WEATHER_CONDITIONS = {
    1: "Fine without high winds",
    2: "Raining without high winds",
    3: "Snowing without high winds",
    4: "Fine with high winds",
    5: "Raining with high winds",
    6: "Snowing with high winds",
    7: "Fog or mist",
    8: "Other",
    9: "Unknown (self-reported only)",
}

ROAD_SURFACE_CONDITIONS = {
    1: "Dry",
    2: "Wet or damp",
    3: "Snow",
    4: "Frost or ice",
    5: "Flood (surface water over 3mm deep)",
    9: "Unknown (self-reported only)",
}

URBAN_OR_RURAL_AREA = {1: "Urban", 2: "Rural", 3: "Unallocated", -1: "Data missing or out of range"}

LABELS = {
    "accident_severity": ACCIDENT_SEVERITY,
    "day_of_week": DAY_OF_WEEK,
    "road_type": ROAD_TYPE,
    "junction_detail": JUNCTION_DETAIL,
    "light_conditions": LIGHT_CONDITIONS,
    "weather_conditions": WEATHER_CONDITIONS,
    "road_surface_conditions": ROAD_SURFACE_CONDITIONS,
    "urban_or_rural_area": URBAN_OR_RURAL_AREA,
}

NO_DATA = "No data"


def label(column, code):
    """Text for one code. Missing -> 'No data'. A code that is not in the table -> 'Unknown code N' (never hidden)."""
    if code is None or code != code:          # None or NaN
        return NO_DATA
    table = LABELS[column]
    key = int(code) if float(code).is_integer() else code
    return table.get(key, f"Unknown code {key}")


def add_labels(df, columns=None, suffix="_label"):
    """Return a copy of df with a text column next to each code column (default: every column in LABELS)."""
    out = df.copy()
    for col in (columns or [c for c in LABELS if c in df.columns]):
        out[col + suffix] = [label(col, v) for v in out[col]]
    return out


def find_unlabelled(df):
    """{column: [codes present in df but missing from the table]}"""
    found = {}
    for col, table in LABELS.items():
        if col in df.columns:
            codes = {int(v) for v in df[col].dropna().unique() if float(v).is_integer()}
            extra = sorted(codes - set(table))
            if extra:
                found[col] = extra
    return found


def export_json(path):
    """Write all tables to a JSON file: {column: {code: label}}."""
    payload = {col: {str(k): v for k, v in table.items()} for col, table in LABELS.items()}
    payload["_no_data_label"] = NO_DATA
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)
    return path


def main(argv):
    if "--json" in argv:
        path = argv[argv.index("--json") + 1]
        print("written", export_json(path))
    if "--check" in argv:
        import pandas as pd
        from config import parquet_path
        df = pd.read_parquet(parquet_path("features"), columns=[c for c in LABELS if c != "season"])
        extra = find_unlabelled(df)
        print("codes without a label:", extra if extra else "none")
        for col in LABELS:
            if col in df.columns:
                shares = df[col].map(lambda v: label(col, v)).value_counts(normalize=True).mul(100).round(1)
                print(f"\n{col}\n{shares.to_string()}")
    if not argv:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
