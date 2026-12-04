-- Schema for the serving database. 05_load_db.py drops and re-creates these tables on every run,
-- so the load can be repeated safely. Docker also runs this file once, when the volume is created.
CREATE EXTENSION IF NOT EXISTS postgis;

DROP TABLE IF EXISTS collision;
DROP TABLE IF EXISTS hotspot;

-- One row per collision (2015+). Categorical columns keep the numeric STATS19 codes.
CREATE TABLE collision (
    accident_index            TEXT PRIMARY KEY,
    accident_year             INT NOT NULL,
    accident_ts               TIMESTAMP,          -- local clock time, as reported
    hour                      INT,
    day_of_week               INT,                -- 1 = Sunday ... 7 = Saturday
    month                     INT,
    accident_severity         INT NOT NULL CHECK (accident_severity IN (1, 2, 3)),  -- 1 fatal, 2 serious, 3 slight
    number_of_vehicles        INT,
    number_of_casualties      INT,
    road_type                 INT,
    speed_limit               INT,
    light_conditions          INT,
    weather_conditions        INT,
    road_surface_conditions   INT,
    urban_or_rural_area       INT,
    junction_detail           INT,
    district                  TEXT,               -- local_authority_ons_district
    has_motorcycle            SMALLINT,
    has_bicycle               SMALLINT,
    has_hgv                   SMALLINT,
    has_bus                   SMALLINT,
    pedestrian_involved       SMALLINT,
    is_night                  SMALLINT,
    is_weekend                SMALLINT,
    min_driver_age            INT,
    cluster_id                INT NOT NULL DEFAULT -1,   -- hotspot id, -1 = not in a hotspot
    geom                      GEOGRAPHY(POINT, 4326) NOT NULL
);

-- One row per hotspot (04_clustering + 04b_risk_score), with the 2026-2028 forecast when there is one.
CREATE TABLE hotspot (
    cluster_id               INT PRIMARY KEY,
    district                 TEXT,
    n_accidents              INT NOT NULL,
    n_fatal                  INT NOT NULL,
    n_serious                INT NOT NULL,
    mean_severity            DOUBLE PRECISION,
    weighted_score           DOUBLE PRECISION,   -- fatal 10, serious 3, slight 1
    n_cells                  INT,                -- distinct 100 m grid cells covered
    diameter_m               DOUBLE PRECISION,   -- bounding-box diagonal, metres
    risk_score               DOUBLE PRECISION,   -- percentile rank of weighted_score, 0-100
    risk_level               TEXT CHECK (risk_level IN ('Low', 'Medium', 'High', 'Critical')),
    forecast_score_per_year  DOUBLE PRECISION,   -- NULL = no forecast (not active as a hotspot in 2021-2025)
    forecast_rank            INT,                -- 1 = highest forecast
    geom                     GEOGRAPHY(POINT, 4326) NOT NULL   -- centre
);
