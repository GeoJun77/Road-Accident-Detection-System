-- The retrieval component: given a point, find the collisions within a radius and rank them.
--
-- Ranking: most severe first (fatal, then serious, then slight); within the same severity, the
-- closest first; then the most recent. ST_DWithin on GEOGRAPHY works in metres and uses the GIST
-- index on collision.geom, so the search stays fast on 1.25 M rows.
--
-- Example: SELECT * FROM collisions_near(-0.1276, 51.5072, 500) LIMIT 20;   -- central London
CREATE OR REPLACE FUNCTION collisions_near(
    lon        DOUBLE PRECISION,
    lat        DOUBLE PRECISION,
    radius_m   DOUBLE PRECISION DEFAULT 500,
    year_from  INT DEFAULT 2015,
    year_to    INT DEFAULT 2100
)
RETURNS TABLE (
    rank_no            BIGINT,
    accident_index     TEXT,
    accident_ts        TIMESTAMP,
    accident_severity  INT,
    distance_m         DOUBLE PRECISION,
    speed_limit        INT,
    number_of_vehicles INT,
    number_of_casualties INT,
    cluster_id         INT,
    longitude          DOUBLE PRECISION,
    latitude           DOUBLE PRECISION
)
LANGUAGE sql STABLE AS $$
    WITH p AS (SELECT ST_SetSRID(ST_MakePoint(lon, lat), 4326)::geography AS g)
    SELECT row_number() OVER (ORDER BY c.accident_severity, ST_Distance(c.geom, p.g), c.accident_ts DESC),
           c.accident_index, c.accident_ts, c.accident_severity,
           round(ST_Distance(c.geom, p.g)::numeric, 1)::double precision,
           c.speed_limit, c.number_of_vehicles, c.number_of_casualties, c.cluster_id,
           ST_X(c.geom::geometry), ST_Y(c.geom::geometry)
    FROM collision c, p
    WHERE ST_DWithin(c.geom, p.g, radius_m)
      AND c.accident_year BETWEEN year_from AND year_to
    ORDER BY 1
$$;
