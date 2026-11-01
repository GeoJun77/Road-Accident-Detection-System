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
        # keeps Spark from choking when a CSV row is malformed
        .config("spark.sql.csv.parser.columnPruning.enabled", "false")
        .getOrCreate()
    )
