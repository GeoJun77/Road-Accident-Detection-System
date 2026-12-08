#!/usr/bin/env bash
# Run on YOUR machine (repo root, local database running): writes deploy/dump/roadsafety.dump.
set -euo pipefail
mkdir -p deploy/dump
docker exec roadsafety-db pg_dump -U "${POSTGRES_USER:-roaduser}" -d "${POSTGRES_DB:-roadsafety}" \
  -Fc --no-owner --no-privileges -f /tmp/roadsafety.dump
docker cp roadsafety-db:/tmp/roadsafety.dump deploy/dump/roadsafety.dump
docker exec roadsafety-db rm /tmp/roadsafety.dump
ls -lh deploy/dump/roadsafety.dump
