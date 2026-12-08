"""Step 3 - joins and feature engineering.

The three STATS19 tables do not share the same grain:
    collision : one row per collision   (1.25 M for 2015+)
    vehicle   : one row per vehicle     (16.3 M for all years)
    casualty  : one row per casualty    (12.1 M for all years)

Joining them directly would multiply rows: a collision with 3 vehicles and
2 casualties would become 6 rows, and every per-collision statistic would be
wrong. So we aggregate each table down to one row per accident_index FIRST,
then left-join onto the collisions. The row count must stay unchanged, and
the check at the end of this script enforces that.

NOTE ON TARGET LEAKAGE
    casualty_severity is deliberately NOT used as a feature. In STATS19 the
    severity of a collision is defined as the severity of its most severely
    injured casualty, so feeding casualty_severity into a model that predicts
    accident_severity hands it the answer. The model would score near 100%
    and be worthless in practice.

Encoding and scaling are deliberately NOT done here either: the categorical
columns stay readable for the EDA, and the encoder must be fitted on the
training split only, inside the model pipeline, to avoid leaking information
from the test set.

Run:  python 03_features.py
"""
import sys

from pyspark.sql import functions as F

from config import parquet_path, MIN_YEAR, DISTRICT
from district_codes import DISTRICT_SUCCESSOR
from utils.spark_session import get_spark

# DfT vehicle_type codes (see the STATS19 data guide)
MOTORCYCLE = [2, 3, 4, 5, 23, 97]      # all engine sizes, incl. electric
BICYCLE = [1]
HGV = [20, 21, 98]                     # goods vehicles over 3.5 t
BUS = [10, 11]                         # minibus and bus / coach

# DfT uses -1 for "not recorded"; ages also use -1
MISSING = -1


def flag(condition_col, values):
    """1 if any row in the group matches, else 0."""
    return F.max(F.when(condition_col.isin(values), 1).otherwise(0))


def main() -> int:
    spark = get_spark("03_features")

    collisions = spark.read.parquet(str(parquet_path("collision_clean")))
    n_before = collisions.count()
    print(f"  collisions: {n_before:,}")

    # Districts merged or recoded between 2015 and 2025 -> the 2025 district (see district_codes.py),
    # so that hotspots are not split at the date of a local government reorganisation.
    collisions = (collisions
                  .withColumn(f"{DISTRICT}_recorded", F.col(DISTRICT))
                  .replace(DISTRICT_SUCCESSOR, subset=[DISTRICT]))

    # ---------------------------------------------------------------- vehicle
    veh = spark.read.parquet(str(parquet_path("vehicle")))
    if MIN_YEAR is not None:
        veh = veh.filter(F.col("accident_year").cast("int") >= MIN_YEAR)
    for c in ("vehicle_type", "age_of_driver", "age_of_vehicle"):
        veh = veh.withColumn(c, F.col(c).cast("int"))

    veh_agg = veh.groupBy("accident_index").agg(
        flag(F.col("vehicle_type"), MOTORCYCLE).alias("has_motorcycle"),
        flag(F.col("vehicle_type"), BICYCLE).alias("has_bicycle"),
        flag(F.col("vehicle_type"), HGV).alias("has_hgv"),
        flag(F.col("vehicle_type"), BUS).alias("has_bus"),
        # youngest driver involved; -1 means not recorded, so exclude it
        F.min(F.when(F.col("age_of_driver") > MISSING,
                     F.col("age_of_driver"))).alias("min_driver_age"),
        F.avg(F.when(F.col("age_of_vehicle") > MISSING,
                     F.col("age_of_vehicle"))).alias("avg_vehicle_age"),
    )
    print(f"  vehicle rows after year filter: {veh.count():,}")

    # --------------------------------------------------------------- casualty
    cas = spark.read.parquet(str(parquet_path("casualty")))
    if MIN_YEAR is not None:
        cas = cas.filter(F.col("accident_year").cast("int") >= MIN_YEAR)
    for c in ("casualty_class", "age_of_casualty"):
        cas = cas.withColumn(c, F.col(c).cast("int"))

    cas_agg = cas.groupBy("accident_index").agg(
        # casualty_class: 1 driver/rider, 2 passenger, 3 pedestrian
        F.sum(F.when(F.col("casualty_class") == 3, 1)
               .otherwise(0)).alias("n_pedestrian_casualties"),
        F.min(F.when(F.col("age_of_casualty") > MISSING,
                     F.col("age_of_casualty"))).alias("min_casualty_age"),
        F.max(F.when(F.col("age_of_casualty") > MISSING,
                     F.col("age_of_casualty"))).alias("max_casualty_age"),
    )
    print(f"  casualty rows after year filter: {cas.count():,}")

    # ------------------------------------------------------------------- join
    # Left join: a collision with no matching vehicle or casualty row must
    # survive, with nulls, rather than disappear.
    df = (collisions
          .join(veh_agg, on="accident_index", how="left")
          .join(cas_agg, on="accident_index", how="left"))

    # ------------------------------------------------- derived features
    df = (df
          .withColumn("pedestrian_involved",
                      (F.coalesce(F.col("n_pedestrian_casualties"),
                                  F.lit(0)) > 0).cast("int"))
          .withColumn("child_casualty",
                      (F.col("min_casualty_age") < 16).cast("int"))
          .withColumn("elderly_casualty",
                      (F.col("max_casualty_age") >= 70).cast("int"))
          .withColumn("young_driver",
                      (F.col("min_driver_age") <= 24).cast("int"))
          # day_of_week in STATS19: 1 = Sunday ... 7 = Saturday
          .withColumn("is_weekend",
                      F.col("day_of_week").isin([1, 7]).cast("int"))
          .withColumn("is_night",
                      ((F.col("hour") >= 22) | (F.col("hour") < 6)).cast("int"))
          .withColumn("is_rush_hour",
                      F.col("hour").isin([7, 8, 9, 16, 17, 18]).cast("int"))
          .withColumn("season",
                      F.when(F.col("month").isin([12, 1, 2]), "winter")
                       .when(F.col("month").isin([3, 4, 5]), "spring")
                       .when(F.col("month").isin([6, 7, 8]), "summer")
                       .otherwise("autumn")))

    # flags are 0/1, so a missing vehicle row means "no, there wasn't one"
    df = df.fillna(0, subset=["has_motorcycle", "has_bicycle", "has_hgv",
                              "has_bus", "n_pedestrian_casualties"])

    out = parquet_path("features")
    df.write.mode("overwrite").parquet(str(out))

    # ----------------------------------------------------------------- checks
    written = spark.read.parquet(str(out))
    n_after = written.count()
    print(f"  {n_before:,} -> {n_after:,} rows")

    problems = []
    if n_after != n_before:
        problems.append(
            f"row count changed ({n_before:,} -> {n_after:,}). The grain "
            f"exploded: an aggregation is returning more than one row per "
            f"accident_index.")

    dup = (written.groupBy("accident_index").count()
                  .filter(F.col("count") > 1).count())
    if dup:
        problems.append(f"{dup:,} duplicated accident_index")

    matched = written.filter(F.col("min_driver_age").isNotNull()).count()
    if matched < n_after * 0.5:
        problems.append(
            f"only {100 * matched / n_after:.1f}% of collisions matched a "
            f"vehicle row - check the join key")

    old_codes = written.filter(F.col(DISTRICT).isin(list(DISTRICT_SUCCESSOR))).count()
    if old_codes:
        problems.append(f"{old_codes:,} collisions still carry a pre-reorganisation district code")
    # A district that starts or stops during the period means a code change that district_codes.py
    # does not know about yet (districts with very few collisions can legitimately miss a year).
    first, last = written.agg(F.min("accident_year"), F.max("accident_year")).first()
    partial = (written.groupBy(DISTRICT)
                      .agg(F.min("accident_year").alias("y0"), F.max("accident_year").alias("y1"),
                           F.count("*").alias("n"))
                      .filter((F.col("n") >= 100) & ((F.col("y0") > first) | (F.col("y1") < last)))
                      .collect())
    if partial:
        problems.append("districts that do not cover the whole period (add them to district_codes.py): "
                        + ", ".join(f"{r[DISTRICT]} {r.y0}-{r.y1}" for r in partial))
    n_districts = written.select(DISTRICT).distinct().count()
    print(f"  {n_districts} districts after mapping {len(DISTRICT_SUCCESSOR)} old codes")

    if problems:
        print("  CHECKS FAILED:")
        for x in problems:
            print(f"    - {x}")
        spark.stop()
        return 1

    print("  checks passed")
    print(f"  written to {out.name}  ({len(written.columns)} columns)")
    spark.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
