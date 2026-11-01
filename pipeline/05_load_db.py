"""Step 5 - Parquet -> PostgreSQL/PostGIS.  TODO (Geoffroy)

- read collision_clean.parquet and hotspots.parquet
- write with pandas.to_sql / psycopg2 COPY (much faster than row by row)
- then run sql/02_indexes.sql to build the GIST index
"""
