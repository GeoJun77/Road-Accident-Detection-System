# Streamlit dashboard image. Runs anywhere Docker runs (a VPS, Render, Railway, Fly.io, Cloud Run).
# The database is NOT inside the image: point the app at PostgreSQL + PostGIS with DATABASE_URL.
#
#   docker build -t road-accident-dashboard .
#   docker run -p 8501:8501 -e DATABASE_URL=postgresql://user:pass@host:5432/roadsafety road-accident-dashboard
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY requirements-dashboard.txt .
RUN pip install -r requirements-dashboard.txt

# Only what the dashboard needs: no raw data, no Spark pipeline.
COPY .streamlit/config.toml .streamlit/config.toml
COPY dashboard/ dashboard/
COPY reports/*.json reports/
COPY models/ models/

RUN useradd --create-home app && chown -R app /app
USER app

# Hosts such as Render, Railway or Cloud Run pass the port in $PORT.
ENV PORT=8501
EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://localhost:{os.environ[\"PORT\"]}/_stcore/health')"

CMD ["sh", "-c", "streamlit run dashboard/app.py --server.port=${PORT} --server.address=0.0.0.0"]
