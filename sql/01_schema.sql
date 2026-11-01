CREATE EXTENSION IF NOT EXISTS postgis;

CREATE TABLE IF NOT EXISTS collision (
    accident_index            TEXT PRIMARY KEY,
    accident_year             INT,
    accident_ts               TIMESTAMP,
    hour                      INT,
    day_of_week               INT,
    month                     INT,
    accident_severity         INT,       -- 1 fatal, 2 serious, 3 slight
    number_of_vehicles        INT,
    number_of_casualties      INT,
    road_type                 INT,
    speed_limit               INT,
    light_conditions          INT,
    weather_conditions        INT,
    road_surface_conditions   INT,
    urban_or_rural_area       INT,
    junction_detail           INT,
    cluster_id                INT,
    geom                      GEOGRAPHY(POINT, 4326)
);

CREATE TABLE IF NOT EXISTS hotspot (
    cluster_id     INT PRIMARY KEY,
    n_accidents    INT,
    n_fatal        INT,
    n_cells        INT,
    mean_severity  DOUBLE PRECISION,
    risk_score     DOUBLE PRECISION,
    geom           GEOGRAPHY(POINT, 4326)
);
