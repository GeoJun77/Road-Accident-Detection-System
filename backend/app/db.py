"""Database access for the API.

Connection settings, first match wins (the same code runs locally, in Docker and on a server):
  1. DATABASE_URL environment variable    e.g. postgresql://user:pass@host:5432/roadsafety
  2. POSTGRES_* environment variables, read from the repo's .env when there is one, with the same
     defaults as docker-compose.yml (so a fresh local checkout works without any configuration)

Every query goes through bound parameters, never string formatting of user input. The only SQL
fragments pasted into a query are fixed strings from labels.py, chosen by a validated key.
"""
import os
import threading
import time
from pathlib import Path
from urllib.parse import quote_plus

from dotenv import load_dotenv
from sqlalchemy import create_engine, text

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")


def database_url() -> str:
    url = os.getenv("DATABASE_URL")
    if not url:
        user = quote_plus(os.getenv("POSTGRES_USER", "roaduser"))
        password = quote_plus(os.getenv("POSTGRES_PASSWORD", "changeme"))
        url = (f"postgresql://{user}:{password}@{os.getenv('POSTGRES_HOST', 'localhost')}"
               f":{os.getenv('POSTGRES_PORT', '5432')}/{os.getenv('POSTGRES_DB', 'roadsafety')}")
    return url.replace("postgresql://", "postgresql+psycopg2://", 1)


engine = create_engine(database_url(), pool_pre_ping=True, pool_size=5, max_overflow=5)

# The data only changes when the pipeline is re-run, so answers are cached for an hour.
CACHE_TTL_S = 3600
CACHE_MAX_ENTRIES = 1000
_cache: dict = {}
_lock = threading.Lock()


def _key(sql: str, params: dict):
    return sql, tuple(sorted((k, tuple(v) if isinstance(v, (list, tuple)) else v) for k, v in params.items()))


def fetch(sql: str, params: dict | None = None, cache: bool = True) -> list[dict]:
    """Run a read-only query and return its rows as dicts. Treat the result as read-only: it may be shared."""
    params = params or {}
    key = _key(sql, params)
    now = time.monotonic()
    if cache:
        with _lock:
            hit = _cache.get(key)
        if hit and now - hit[0] < CACHE_TTL_S:
            return hit[1]
    with engine.connect() as conn:
        rows = [dict(r) for r in conn.execute(text(sql), params).mappings()]
    if cache:
        with _lock:
            if len(_cache) >= CACHE_MAX_ENTRIES:
                _cache.clear()
            _cache[key] = (now, rows)
    return rows


def fetch_one(sql: str, params: dict | None = None, cache: bool = True) -> dict | None:
    rows = fetch(sql, params, cache)
    return rows[0] if rows else None


def hotspot_counts() -> dict:
    """Headline counts, read from the database so they follow every pipeline rerun."""
    r = fetch_one("""SELECT count(*) AS hotspots,
                            count(*) FILTER (WHERE risk_level = 'Critical') AS critical,
                            count(forecast_rank) AS with_forecast,
                            count(*) FILTER (WHERE risk_level = 'Critical' AND forecast_rank IS NOT NULL)
                                AS critical_with_forecast
                     FROM hotspot""")
    return {k: int(v) for k, v in r.items()}
