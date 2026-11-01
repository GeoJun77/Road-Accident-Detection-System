"""Step 1 - CSV -> Parquet.

Reads the three raw DfT CSV files as plain strings (no schema guessing, which
is slow and unreliable across 46 years of changing column names), normalises
the column names to lower case, and writes Parquet.

After this step the pipeline never touches the CSV files again:
4.3 GB of CSV becomes roughly 500 MB of Parquet, and reading 3 columns
only reads those 3 columns.

Run:  python 01_ingest.py
"""
import sys
import time

from config import raw_path, parquet_path, DATASET, PROCESSED
from utils.spark_session import get_spark

# The DfT renamed these columns from accident_* to collision_* in its recent
# releases. We normalise them here, at the edge of the pipeline, so every step
# downstream only ever sees one set of names.
RENAME = {
    "collision_index": "accident_index",
    "collision_year": "accident_year",
    "collision_severity": "accident_severity",
}


def ingest(spark, table: str) -> None:
    src = raw_path(table)
    if not src.exists():
        print(f"  MISSING: {src}\n  -> see data/README.md for the download links")
        return

    t0 = time.time()
    df = (
        spark.read
        .option("header", True)
        .option("inferSchema", False)   # everything as string, cast in step 2
        .option("mode", "PERMISSIVE")
        .csv(str(src))
    )
    # normalise: "Accident_Index" and "accident_index" both become accident_index
    df = df.toDF(*[c.strip().lower().replace(" ", "_") for c in df.columns])

    for old_name, new_name in RENAME.items():
        if old_name in df.columns:
            df = df.withColumnRenamed(old_name, new_name)

    out = parquet_path(table)
    # No partitionBy: with 46 years it opens too many output files at once and
    # the JVM gets OOM-killed on a small machine. Parquet row-group statistics
    # still let Spark skip blocks when we filter on accident_year later.
    df.write.mode("overwrite").parquet(str(out))

    # count on the Parquet, not on the CSV: columnar, so it is far cheaper
    n = spark.read.parquet(str(out)).count()
    print(f"  {table:<10} {n:>12,} rows, {len(df.columns):>2} cols "
          f"-> {out.name}  ({time.time() - t0:.1f}s)")


def main() -> None:
    PROCESSED.mkdir(parents=True, exist_ok=True)
    spark = get_spark("01_ingest")
    print(f"Ingesting dataset = '{DATASET}'")
    tables = sys.argv[1:] or ["collision", "vehicle", "casualty"]
    for table in tables:
        if table not in ("collision", "vehicle", "casualty"):
            print(f"  unknown table: {table}")
            continue
        ingest(spark, table)
    spark.stop()
    print("Done.")


if __name__ == "__main__":
    sys.exit(main())
