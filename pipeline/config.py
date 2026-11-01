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
