"""Step 2 - cleaning and typing.

- casts the columns we actually use to real types
- drops rows with no usable coordinates (the DfT uses NULL and also 0/-1)
- drops duplicate accident_index
- builds a proper timestamp from the separate date and time columns
- replaces the DfT "unknown" codes (-1, 9, 99) with NULL

Run:  python 02_clean.py
"""
import sys

from pyspark.sql import functions as F

from config import parquet_path, MIN_YEAR
from utils.spark_session import get_spark

# DfT codes meaning "unknown / not recorded"
UNKNOWN = [-1, 9, 99]

KEEP = [
    "accident_index", "accident_year", "longitude", "latitude",
    "accident_severity", "number_of_vehicles", "number_of_casualties",
    "date", "time", "day_of_week", "road_type", "speed_limit",
    "light_conditions", "weather_conditions", "road_surface_conditions",
    "urban_or_rural_area", "junction_detail", "local_authority_ons_district",
]


def main() -> None:
    spark = get_spark("02_clean")
    df = spark.read.parquet(str(parquet_path("collision")))
    before = df.count()

    # keep only the columns that exist in this file version
    cols = [c for c in KEEP if c in df.columns]
    missing = set(KEEP) - set(cols)
    if missing:
        print(f"  note: columns not in this file: {sorted(missing)}")
    df = df.select(*cols)

    # numeric casts
    for c in ("longitude", "latitude"):
        df = df.withColumn(c, F.col(c).cast("double"))
    for c in ("accident_year", "accident_severity", "number_of_vehicles",
              "number_of_casualties", "day_of_week", "road_type", "speed_limit",
              "light_conditions", "weather_conditions", "road_surface_conditions",
              "urban_or_rural_area", "junction_detail"):
        if c in df.columns:
            df = df.withColumn(c, F.col(c).cast("int"))

    # unknown codes -> NULL (but not for severity, which is 1-3 and always valid)
    for c in ("road_type", "weather_conditions", "road_surface_conditions",
              "light_conditions", "junction_detail"):
        if c in df.columns:
            df = df.withColumn(c, F.when(F.col(c).isin(UNKNOWN), None).otherwise(F.col(c)))

    # real timestamp: date is dd/mm/yyyy, time is HH:mm
    if "date" in df.columns and "time" in df.columns:
        df = df.withColumn(
            "accident_ts",
            F.to_timestamp(F.concat_ws(" ", F.col("date"), F.col("time")), "dd/MM/yyyy HH:mm"),
        )
        df = df.withColumn("hour", F.hour("accident_ts"))
        df = df.withColumn("month", F.month("accident_ts"))

    # geography: the UK sits roughly in this box; anything outside is bad data
    df = df.filter(
        F.col("latitude").isNotNull() & F.col("longitude").isNotNull()
        & F.col("latitude").between(49.0, 61.0)
        & F.col("longitude").between(-8.5, 2.0)
    )

    if MIN_YEAR is not None and "accident_year" in df.columns:
        df = df.filter(F.col("accident_year") >= MIN_YEAR)
        print(f"  keeping years >= {MIN_YEAR}")

    df = df.dropDuplicates(["accident_index"])

    out = parquet_path("collision_clean")
    df.write.mode("overwrite").parquet(str(out))
    after = spark.read.parquet(str(out)).count()

    print(f"  {before:,} -> {after:,} rows ({before - after:,} dropped)")
    print(f"  written to {out.name}")
    spark.stop()


if __name__ == "__main__":
    sys.exit(main())
