"""One place to build the SparkSession, so every script is configured the same."""
from pyspark.sql import SparkSession


def get_spark(app_name: str = "road-accident-detection", memory: str = "4g") -> SparkSession:
    return (
        SparkSession.builder
        .appName(app_name)
        .master("local[*]")
        .config("spark.driver.memory", memory)
        .config("spark.sql.shuffle.partitions", "32")
        .config("spark.sql.parquet.compression.codec", "snappy")
        # STATS19 times are local clock times. Without this, Spark shifts them when
        # it stores the Parquet in UTC, and accident_ts ends up 1-2 hours early.
        .config("spark.sql.session.timeZone", "UTC")
        # keeps Spark from choking when a CSV row is malformed
        .config("spark.sql.csv.parser.columnPruning.enabled", "false")
        .getOrCreate()
    )
