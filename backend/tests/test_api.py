"""API tests against the local database (docker compose up -d, then 05_load_db.py).

Run from the repo root:   python -m pytest backend/tests -q
They check the API contract and a few facts the report relies on, so a broken load fails loudly.
Tests marked needs_db are skipped when no loaded database is reachable (GitHub Actions has none: the
data is not in git); the others (labels, model, input validation) run everywhere.
"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from backend.app.db import engine
from backend.app.main import app

client = TestClient(app)


def _db_loaded() -> bool:
    try:
        with engine.connect() as conn:
            return conn.execute(text("SELECT count(*) FROM collision")).scalar() > 0
    except Exception:
        return False


needs_db = pytest.mark.skipif(not _db_loaded(), reason="no loaded database (run locally after 05_load_db.py)")
TRAFALGAR = {"lat": 51.5080, "lon": -0.1281}


@needs_db
def test_health():
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


@needs_db
def test_meta_counts_and_labels():
    m = client.get("/api/meta").json()
    assert m["counts"]["hotspots"] > 10_000
    assert m["counts"]["critical"] > 0
    assert len(m["districts"]) > 300
    assert all(not d["name"].startswith(("E0", "W0", "S1")) for d in m["districts"]), "district without a name"
    assert m["labels"]["severity"]["1"] == "Fatal"


@needs_db
def test_hotspots_default_is_critical():
    rows = client.get("/api/hotspots").json()
    assert rows and {r["risk_level"] for r in rows} == {"Critical"}
    assert all(r["n_period"] >= r["fatal"] + r["serious"] for r in rows)


@needs_db
def test_hotspot_detail_and_404():
    first = client.get("/api/hotspots").json()[0]["cluster_id"]
    d = client.get(f"/api/hotspots/{first}").json()
    assert d["hotspot"]["cluster_id"] == first
    assert len(d["per_year"]) == 11
    assert sum(y["fatal"] + y["serious"] + y["slight"] for y in d["per_year"]) == d["hotspot"]["n_accidents"]
    assert client.get("/api/hotspots/-5").status_code == 404


@needs_db
def test_filters_are_validated():
    assert client.get("/api/hotspots", params={"road_user": "x; DROP TABLE collision"}).status_code == 422
    assert client.get("/api/hotspots", params={"y0": 2024, "y1": 2016}).status_code == 422
    assert client.get("/api/stats", params={"district": "1 OR 1=1"}).status_code == 422
    assert client.get("/api/search", params={**TRAFALGAR, "severity": [4]}).status_code == 422


@needs_db
def test_search_is_ranked_severity_then_distance():
    r = client.get("/api/search", params={**TRAFALGAR, "radius": 500}).json()
    res = r["results"]
    assert r["total"] == len(res) > 100
    keys = [(x["accident_severity"], x["distance_m"]) for x in res]
    assert keys == sorted(keys, key=lambda k: (k[0], k[1]))     # ties on distance are broken by date
    assert all(x["distance_m"] <= 500 for x in res)


@needs_db
def test_search_filters():
    fatal = client.get("/api/search", params={**TRAFALGAR, "radius": 1000, "severity": [1]}).json()
    assert fatal["total"] == fatal["fatal"] and fatal["total"] > 0
    peds = client.get("/api/search", params={**TRAFALGAR, "road_user": "pedestrian"}).json()
    allc = client.get("/api/search", params=TRAFALGAR).json()
    assert 0 < peds["total"] < allc["total"]


@needs_db
def test_stats_gb_and_district():
    gb = client.get("/api/stats").json()
    assert gb["totals"]["collisions"] == 1_251_627
    assert len(gb["per_year"]) == 11 and "districts" in gb
    code = gb["districts"][0]["district"]
    one = client.get("/api/stats", params={"district": code}).json()
    assert one["totals"]["collisions"] < gb["totals"]["collisions"] and "districts" not in one


def test_predict_ranks_risky_scenario_higher():
    calm = {"speed_limit": 30, "light_conditions": 1, "junction_detail": 13, "hour": 17, "driver_age": 40}
    risky = {"speed_limit": 60, "urban_or_rural_area": 2, "light_conditions": 6, "road_surface_conditions": 2,
             "number_of_vehicles": 1, "day_of_week": 7, "hour": 23, "month": 11, "motorcycle": True,
             "driver_age": 22}
    a = client.post("/api/predict", json=calm).json()
    b = client.post("/api/predict", json=risky).json()
    assert 0 <= a["ksi_pct"] <= 100 and b["fatal_ratio"] > 3 * a["fatal_ratio"]
    # calibrated probabilities: real chances, so a calm urban scenario is far below the 25% KSI base rate x 2
    assert 0 < a["fatal_prob"] < b["fatal_prob"] < 1 and 0 < a["ksi_prob"] < 0.5
    assert client.post("/api/predict", json={"road_type": 4}).status_code == 422


@needs_db
def test_area_and_forecast():
    a = client.get("/api/area", params=TRAFALGAR).json()
    assert a["n"] > 0 and a["suggest"]["speed_limit"] in (20, 30)
    fc = client.get("/api/forecast", params={"n": 20}).json()
    ranks = [h["forecast_rank"] for h in fc["hotspots"]]
    assert len(ranks) == 20 and ranks == sorted(ranks)
    assert [h["rank"] for h in fc["hotspots"]] == list(range(1, 21))      # no gaps on the map's hotspots


def test_labels_match_the_official_tables():
    """Every code the API offers exists in the official STATS20 tables (pipeline/labels.py)."""
    import importlib.util
    import sys
    from pathlib import Path

    from backend.app import labels as L

    pipeline = Path(__file__).resolve().parents[2] / "pipeline"
    sys.path.insert(0, str(pipeline))
    spec = importlib.util.spec_from_file_location("official_labels", pipeline / "labels.py")
    off = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(off)
    pairs = [(L.SEVERITY, off.ACCIDENT_SEVERITY), (L.DAY_OF_WEEK, off.DAY_OF_WEEK), (L.ROAD_TYPE, off.ROAD_TYPE),
             (L.JUNCTION, off.JUNCTION_DETAIL), (L.LIGHT, off.LIGHT_CONDITIONS), (L.WEATHER, off.WEATHER_CONDITIONS),
             (L.SURFACE, off.ROAD_SURFACE_CONDITIONS), (L.URBAN_RURAL, off.URBAN_OR_RURAL_AREA)]
    for ours, official in pairs:
        assert set(ours) <= set(official), set(ours) - set(official)


def test_geocode_rejects_bad_input():
    """Validation happens before any call to postcodes.io."""
    assert client.get("/api/geocode", params={"q": "a;drop table"}).status_code == 422
    assert client.get("/api/geocode", params={"q": "x"}).status_code == 422


@needs_db
def test_expected_vs_actual_for_hotspots():
    rows = client.get("/api/hotspots").json()
    assert rows and all({"expected_2023_25", "actual_2023_25", "recent_2021_25"} <= r.keys() for r in rows)
    one = rows[0]
    d = client.get(f"/api/hotspots/{one['cluster_id']}").json()
    assert d["backtest"]["actual_2023_25"] == one["actual_2023_25"]
    # the 2023-2025 harm per year is the weighted per-year counts of the detail, divided by 3
    w = {"fatal": 10, "serious": 3, "slight": 1}
    harm = sum(w[k] * y[k] for y in d["per_year"] if y["year"] >= 2023 for k in w) / 3
    assert abs(harm - d["backtest"]["actual_2023_25"]) < 0.01


@needs_db
def test_predict_check_against_real_collisions():
    risky = {"speed_limit": 60, "urban_or_rural_area": 2, "light_conditions": 6, "motorcycle": True}
    a = client.post("/api/predict/check", json={}).json()
    b = client.post("/api/predict/check", json=risky).json()
    for r in (a, b):
        assert r["actual"]["n"] >= 300 and r["years"] == "2023-2025"
        assert 0 <= r["actual"]["ksi"] <= 1 and 0 < r["predicted"]["ksi"] < 1
    assert b["actual"]["ksi"] > a["actual"]["ksi"] and b["predicted"]["ksi"] > a["predicted"]["ksi"]
    assert client.post("/api/predict/check", json={"speed_limit": 55}).status_code == 422
