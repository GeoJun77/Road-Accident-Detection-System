"""Database access for the dashboard.

Connection settings, first match wins (so the same code runs locally, in Docker and on a host):
  1. DATABASE_URL environment variable    e.g. postgresql://user:pass@host:5432/roadsafety
  2. Streamlit secrets [database] url      (Streamlit Community Cloud), if a secrets.toml exists
  3. POSTGRES_* environment variables, read from the repo's .env when there is one, with the same
     defaults as docker-compose.yml (so a fresh local checkout works without any configuration)
"""
import os
from pathlib import Path
from urllib.parse import quote_plus

import pandas as pd
import streamlit as st
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")


def _url() -> str:
    if os.getenv("DATABASE_URL"):
        return os.environ["DATABASE_URL"]
    secrets = [ROOT / ".streamlit" / "secrets.toml", Path.home() / ".streamlit" / "secrets.toml"]
    if any(p.exists() for p in secrets) and "database" in st.secrets:
        return st.secrets["database"]["url"]
    user = quote_plus(os.getenv("POSTGRES_USER", "roaduser"))
    password = quote_plus(os.getenv("POSTGRES_PASSWORD", "changeme"))
    return (f"postgresql+psycopg2://{user}:{password}@{os.getenv('POSTGRES_HOST', 'localhost')}"
            f":{os.getenv('POSTGRES_PORT', '5432')}/{os.getenv('POSTGRES_DB', 'roadsafety')}")


@st.cache_resource
def engine():
    url = _url().replace("postgresql://", "postgresql+psycopg2://", 1)
    return create_engine(url, pool_pre_ping=True, pool_size=5)


@st.cache_data(ttl=3600, show_spinner=False)
def query(sql: str, **params) -> pd.DataFrame:
    """Run a read-only query. Values always go through bound parameters, never string formatting."""
    with engine().connect() as conn:
        return pd.read_sql(text(sql), conn, params=params)


def hotspot_counts() -> dict:
    """Headline counts shown in captions, read from the database so they follow every pipeline rerun."""
    r = query("""SELECT count(*) AS hotspots,
                        count(*) FILTER (WHERE risk_level = 'Critical') AS critical,
                        count(forecast_rank) AS with_forecast,
                        count(*) FILTER (WHERE risk_level = 'Critical' AND forecast_rank IS NOT NULL)
                            AS critical_with_forecast
                 FROM hotspot""").iloc[0]
    return {k: int(v) for k, v in r.items()}


def check_connection() -> str | None:
    """Return None when the database answers, else a short error message."""
    try:
        query("SELECT 1 AS ok")
        return None
    except Exception as e:      # shown to the user, so keep it short
        return f"{type(e).__name__}: {str(e).splitlines()[0][:200]}"
