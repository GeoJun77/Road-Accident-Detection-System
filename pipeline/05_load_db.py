"""Step 5 - load the pipeline outputs into PostgreSQL + PostGIS (the serving database).

Reads
    data/processed/features.parquet            -> collision   (one row per collision, 2015+)
    data/processed/collision_clusters.parquet  -> collision.cluster_id   (-1 = not in a hotspot)
    data/processed/hotspots_detail.csv         -> hotspot
    data/processed/hotspot_forecast.csv        -> hotspot.forecast_score_per_year / forecast_rank
                                                  (NULL when the hotspot has no forecast)
Runs
    sql/01_schema.sql   drop + create the tables, so the load can be repeated
    sql/02_indexes.sql  after the load: building indexes once is much faster than row by row
    sql/03_search.sql   collisions_near(lon, lat, radius_m): the retrieval query used by the dashboard

Why COPY and not INSERT: 1.25 M rows inserted one by one take hours; COPY streams them in a few
minutes. Points are sent as EWKT text ('SRID=4326;POINT(lon lat)'), which PostGIS parses on the way in.

Run (repo root, database started with `docker compose up -d`):  python pipeline/05_load_db.py
Connection settings come from .env (see .env.example).
"""
import io
import os
import sys
import time

import pandas as pd
import psycopg2
from dotenv import load_dotenv

from config import ROOT, PROCESSED, MIN_YEAR, parquet_path
from hotspot_utils import fail_if

SQL = ROOT / "sql"
CHUNK = 200_000

COLLISION_COLUMNS = [   # database column <- features.parquet column
    ("accident_index", "accident_index"), ("accident_year", "accident_year"), ("accident_ts", "accident_ts"),
    ("hour", "hour"), ("day_of_week", "day_of_week"), ("month", "month"),
    ("accident_severity", "accident_severity"), ("number_of_vehicles", "number_of_vehicles"),
    ("number_of_casualties", "number_of_casualties"), ("road_type", "road_type"), ("speed_limit", "speed_limit"),
    ("light_conditions", "light_conditions"), ("weather_conditions", "weather_conditions"),
    ("road_surface_conditions", "road_surface_conditions"), ("urban_or_rural_area", "urban_or_rural_area"),
    ("junction_detail", "junction_detail"), ("district", "local_authority_ons_district"),
    ("has_motorcycle", "has_motorcycle"), ("has_bicycle", "has_bicycle"), ("has_hgv", "has_hgv"),
    ("has_bus", "has_bus"), ("pedestrian_involved", "pedestrian_involved"), ("is_night", "is_night"),
    ("is_weekend", "is_weekend"), ("min_driver_age", "min_driver_age"),
]
HOTSPOT_COLUMNS = ["cluster_id", "district", "n_accidents", "n_fatal", "n_serious", "mean_severity",
                   "weighted_score", "n_cells", "diameter_m", "risk_score", "risk_level",
                   "forecast_score_per_year", "forecast_rank"]


def connect(retries: int = 30):
    load_dotenv(ROOT / ".env")
    params = dict(host=os.getenv("POSTGRES_HOST", "localhost"), port=os.getenv("POSTGRES_PORT", "5432"),
                  user=os.getenv("POSTGRES_USER", "roaduser"), password=os.getenv("POSTGRES_PASSWORD", "changeme"),
                  dbname=os.getenv("POSTGRES_DB", "roadsafety"))
    for i in range(retries):          # the container may still be starting
        try:
            return psycopg2.connect(**params)
        except psycopg2.OperationalError as e:
            if i == retries - 1:
                raise SystemExit(f"cannot reach PostgreSQL at {params['host']}:{params['port']} - "
                                 f"is `docker compose up -d` running?\n{e}")
            time.sleep(2)


def ewkt(lon, lat) -> pd.Series:
    return "SRID=4326;POINT(" + lon.map("{:.7f}".format) + " " + lat.map("{:.7f}".format) + ")"


def copy_frame(cur, table: str, df: pd.DataFrame) -> None:
    """COPY a DataFrame in chunks. Empty unquoted fields become NULL (CSV mode)."""
    cols = ", ".join(df.columns)
    for start in range(0, len(df), CHUNK):
        buf = io.StringIO()
        df.iloc[start:start + CHUNK].to_csv(buf, index=False, header=False)
        buf.seek(0)
        cur.copy_expert(f"COPY {table} ({cols}) FROM STDIN WITH (FORMAT csv)", buf)


def load_collisions(cur) -> int:
    src = [s for _, s in COLLISION_COLUMNS] + ["longitude", "latitude"]
    f = pd.read_parquet(parquet_path("features"), columns=src)
    if MIN_YEAR:
        f = f[f.accident_year >= MIN_YEAR]
    cc = pd.read_parquet(PROCESSED / "collision_clusters.parquet")
    f = f.merge(cc, on="accident_index", how="left", validate="1:1")
    f["cluster_id"] = f.cluster_id.fillna(-1).astype(int)

    out = f[src[:-2]].rename(columns={s: d for d, s in COLLISION_COLUMNS})
    for c in out.columns:                          # nullable ints, so NULL stays NULL and not 1.0 / NaN
        if pd.api.types.is_float_dtype(out[c]) or pd.api.types.is_integer_dtype(out[c]):
            out[c] = out[c].astype("Int64")
    out["accident_ts"] = f.accident_ts.dt.strftime("%Y-%m-%d %H:%M:%S")
    out["cluster_id"] = f.cluster_id
    out["geom"] = ewkt(f.longitude, f.latitude)
    copy_frame(cur, "collision", out)
    return len(out)


def load_hotspots(cur) -> tuple:
    h = pd.read_csv(PROCESSED / "hotspots_detail.csv")
    fc = pd.read_csv(PROCESSED / "hotspot_forecast.csv")[["cluster_id", "forecast_score_per_year", "forecast_rank"]]
    h = h.merge(fc, on="cluster_id", how="left", validate="1:1")
    out = h[HOTSPOT_COLUMNS].copy()
    for c in ("cluster_id", "n_accidents", "n_fatal", "n_serious", "n_cells", "forecast_rank"):
        out[c] = out[c].astype("Int64")
    out["geom"] = ewkt(h.center_lon, h.center_lat)
    copy_frame(cur, "hotspot", out)
    return h, len(fc)


def main() -> int:
    t0 = time.time()
    conn = connect()
    try:
        with conn, conn.cursor() as cur:          # one transaction: a failed load leaves the old tables intact
            cur.execute((SQL / "01_schema.sql").read_text())
            h, n_forecast = load_hotspots(cur)
            print(f"  hotspot: {len(h):,} rows ({time.time() - t0:.0f}s)", flush=True)
            n_coll = load_collisions(cur)
            print(f"  collision: {n_coll:,} rows ({time.time() - t0:.0f}s)", flush=True)
            cur.execute((SQL / "02_indexes.sql").read_text())
            cur.execute((SQL / "03_search.sql").read_text())
            print(f"  indexes and search function built ({time.time() - t0:.0f}s)", flush=True)
        conn.autocommit = True
        with conn.cursor() as cur:
            cur.execute("ANALYZE collision; ANALYZE hotspot;")
            problems = checks(cur, h, n_coll, n_forecast)
    finally:
        conn.close()
    print(f"  done in {time.time() - t0:.0f}s")
    return fail_if(problems)


def checks(cur, h: pd.DataFrame, n_coll: int, n_forecast: int) -> list:
    def one(sql, *args):
        cur.execute(sql, args)
        return cur.fetchone()[0]

    problems = []
    if one("SELECT count(*) FROM collision") != n_coll:
        problems.append("collision row count differs from features.parquet")
    if one("SELECT count(*) FROM hotspot") != len(h):
        problems.append("hotspot row count differs from hotspots_detail.csv")
    in_hot = one("SELECT count(*) FROM collision WHERE cluster_id >= 0")
    if in_hot != int(h.n_accidents.sum()):
        problems.append(f"{in_hot:,} collisions have a cluster_id but hotspots hold {int(h.n_accidents.sum()):,}")
    orphans = one("SELECT count(*) FROM collision c LEFT JOIN hotspot h USING (cluster_id) "
                  "WHERE c.cluster_id >= 0 AND h.cluster_id IS NULL")
    if orphans:
        problems.append(f"{orphans:,} collisions point to a hotspot that does not exist")
    if one("SELECT count(*) FROM hotspot WHERE forecast_rank IS NOT NULL") != n_forecast:
        problems.append("some forecasts did not match a hotspot")
    outside = one("SELECT count(*) FROM collision WHERE NOT ST_Intersects(geom::geometry, "
                  "ST_MakeEnvelope(-8.5, 49, 2, 61, 4326))")
    if outside:
        problems.append(f"{outside:,} collisions outside the Great Britain box")
    if one("SELECT count(*) FROM hotspot WHERE risk_level = 'Critical'") != int((h.risk_level == "Critical").sum()):
        problems.append("Critical count differs from hotspots_detail.csv")

    # the retrieval query: the top hotspot's centre must return collisions, using the spatial index
    top = h.sort_values("weighted_score", ascending=False).iloc[0]
    lon, lat = float(top.center_lon), float(top.center_lat)
    n_near = one("SELECT count(*) FROM collisions_near(%s, %s, 500)", lon, lat)
    first = one("SELECT accident_severity FROM collisions_near(%s, %s, 500) LIMIT 1", lon, lat)
    cur.execute("EXPLAIN SELECT * FROM collision WHERE ST_DWithin(geom, "
                "ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography, 500)", (lon, lat))
    plan = " ".join(r[0] for r in cur.fetchall())
    t = time.time()
    one("SELECT count(*) FROM collisions_near(%s, %s, 500)", lon, lat)
    ms = 1000 * (time.time() - t)
    print(f"  search test: {n_near:,} collisions within 500 m of hotspot {int(top.cluster_id)} "
          f"({lat:.5f}, {lon:.5f}) in {ms:.0f} ms, most severe first = {first}")
    if n_near < top.n_accidents:
        problems.append(f"search found {n_near} collisions, fewer than the hotspot's own {top.n_accidents}")
    if "idx_collision_geom" not in plan:
        problems.append("the spatial search does not use the GIST index")
    if first != one("SELECT min(accident_severity) FROM collisions_near(%s, %s, 500)", lon, lat):
        problems.append("search results are not ranked most severe first")
    return problems


if __name__ == "__main__":
    sys.exit(main())
