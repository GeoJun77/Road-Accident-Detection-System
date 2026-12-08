#!/usr/bin/env bash
# Run on the SERVER (repo root) once the db container is healthy: loads deploy/dump/roadsafety.dump.
set -euo pipefail
set -a; source .env; set +a
C="docker compose -f docker-compose.prod.yml"
# The postgis image already installs the extension (with topology/tiger depending on it), so the
# restore skips it; everything else is dropped and recreated.
$C exec -T db sh -c 'pg_restore -l /dump/roadsafety.dump | grep -v "EXTENSION - postgis" > /tmp/restore.list'
$C exec -T db pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --no-owner --clean --if-exists \
  -L /tmp/restore.list /dump/roadsafety.dump
$C exec -T db psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "ANALYZE;" \
  -c "SELECT (SELECT count(*) FROM collision) AS collisions, (SELECT count(*) FROM hotspot) AS hotspots;"
