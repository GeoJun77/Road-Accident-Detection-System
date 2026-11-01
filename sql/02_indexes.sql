-- Without these, "accidents within 1 km" takes seconds. With them, milliseconds.
CREATE INDEX IF NOT EXISTS idx_collision_geom    ON collision USING GIST (geom);
CREATE INDEX IF NOT EXISTS idx_hotspot_geom      ON hotspot   USING GIST (geom);
CREATE INDEX IF NOT EXISTS idx_collision_year    ON collision (accident_year);
CREATE INDEX IF NOT EXISTS idx_collision_sev     ON collision (accident_severity);
CREATE INDEX IF NOT EXISTS idx_collision_hour    ON collision (hour);
