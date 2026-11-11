"""Central configuration. Change DATASET to switch dev <-> full."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"

# "dev" = last-5-years files (fast) | "full" = 1979-latest (4.3 GB)
DATASET = "full"

FILES = {
    "dev": {
        "collision": "dft-road-casualty-statistics-collision-last-5-years.csv",
        "vehicle":   "dft-road-casualty-statistics-vehicle-last-5-years.csv",
        "casualty":  "dft-road-casualty-statistics-casualty-last-5-years.csv",
    },
    "full": {
        "collision": "dft-road-casualty-statistics-collision-1979-latest-published-year.csv",
        "vehicle":   "dft-road-casualty-statistics-vehicle-1979-latest-published-year.csv",
        "casualty":  "dft-road-casualty-statistics-casualty-1979-latest-published-year.csv",
    },
}

def raw_path(table: str) -> Path:
    return RAW / FILES[DATASET][table]

def parquet_path(name: str) -> Path:
    return PROCESSED / f"{name}.parquet"

# Only cluster accidents from this year onwards. The full file starts in 1979,
# but a hotspot built from 1980s data says nothing about today's roads.
# Set to None to use every year.
MIN_YEAR = 2015

# Clustering grid cell size, in degrees.
# 0.001 deg = ~111 m north-south, ~65 m east-west at UK latitude.
GRID_SIZE = 0.001
# DBSCAN: neighbourhood radius in degrees, and min cells to form a hotspot
DBSCAN_EPS = 0.003
DBSCAN_MIN_SAMPLES = 3
# A grid cell is only considered if it has at least this many accidents.
# Raise this if you get too many hotspots, lower it if you get none.
MIN_ACCIDENTS_PER_CELL = 8


# ---------------------------------------------------------------------------
# Hotspot detection v2 (HDBSCAN on OSGR metres) - used by 04_clustering.py.
# The GRID_SIZE / DBSCAN_* / MIN_ACCIDENTS_PER_CELL settings above belong to
# the old degree-based DBSCAN version and are no longer used.
# ---------------------------------------------------------------------------
EASTING, NORTHING = "location_easting_osgr", "location_northing_osgr"   # metres
DISTRICT = "local_authority_ons_district"

# A hotspot = at least HOTSPOT_MIN_COLLISIONS collisions (over all years) that fit
# inside a box of about HOTSPOT_MAX_DIAMETER_M metres (a junction or short road stretch).
HOTSPOT_MIN_COLLISIONS = 20
HOTSPOT_MIN_SAMPLES = 10          # HDBSCAN: higher = stricter density requirement
HOTSPOT_MAX_DIAMETER_M = 500      # wider clusters are split into smaller pieces

# Out-of-time check: fit on MIN_YEAR..TEST_FROM_YEAR-1, test on TEST_FROM_YEAR..latest
TEST_FROM_YEAR = 2023

# How much worse is a fatal / serious collision than a slight one (1=fatal, 2=serious, 3=slight)
SEVERITY_WEIGHT = {1: 10.0, 2: 3.0, 3: 1.0}
