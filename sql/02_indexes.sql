-- Built AFTER the bulk load by 05_load_db.py (much faster than updating indexes row by row).
-- Without the GIST indexes, "collisions within 500 m" scans 1.25 M rows; with them it takes milliseconds.
CREATE INDEX IF NOT EXISTS idx_collision_geom     ON collision USING GIST (geom);
CREATE INDEX IF NOT EXISTS idx_hotspot_geom       ON hotspot   USING GIST (geom);
CREATE INDEX IF NOT EXISTS idx_collision_cluster  ON collision (cluster_id);
CREATE INDEX IF NOT EXISTS idx_collision_year     ON collision (accident_year);
CREATE INDEX IF NOT EXISTS idx_collision_sev      ON collision (accident_severity);
CREATE INDEX IF NOT EXISTS idx_collision_hour     ON collision (hour);
CREATE INDEX IF NOT EXISTS idx_hotspot_risk       ON hotspot (risk_level);
