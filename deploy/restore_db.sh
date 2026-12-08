#!/usr/bin/env bash
# Run on the SERVER (repo root) once the db container is healthy: loads deploy/dump/roadsafety.dump.
set -euo pipefail
set -a; source .env; set +a
C="docker compose -f docker-compose.prod.yml"
$C exec -T db pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --no-owner --clean --if-exists \
  /dump/roadsafety.dump || echo "(pg_restore warnings above are expected for the postgis extension)"
$C exec -T db psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "ANALYZE;" \
  -c "SELECT (SELECT count(*) FROM collision) AS collisions, (SELECT count(*) FROM hotspot) AS hotspots;"
