# Data

These files are NOT in git (4.3 GB). Everyone downloads them locally.

Source: UK STATS19, Department for Transport
Page: https://www.gov.uk/government/statistics/road-safety-data
Licence: Open Government Licence v3.0

The three tables are linked by `accident_index`.

## Download into data/raw/

### Full dataset 1979-2025 (4.3 GB) - this is what the project uses

```bash
cd data/raw
curl -O https://data.dft.gov.uk/road-accidents-safety-data/dft-road-casualty-statistics-collision-1979-latest-published-year.csv
curl -O https://data.dft.gov.uk/road-accidents-safety-data/dft-road-casualty-statistics-vehicle-1979-latest-published-year.csv
curl -O https://data.dft.gov.uk/road-accidents-safety-data/dft-road-casualty-statistics-casualty-1979-latest-published-year.csv
```

Allow ~20 GB free disk: 4.3 GB of CSV, plus Parquet, plus PostgreSQL,
plus Spark temporary files.

### Small files (~170 MB) - optional, handy to debug a failing step fast

```bash
curl -O https://data.dft.gov.uk/road-accidents-safety-data/dft-road-casualty-statistics-collision-last-5-years.csv
curl -O https://data.dft.gov.uk/road-accidents-safety-data/dft-road-casualty-statistics-vehicle-last-5-years.csv
curl -O https://data.dft.gov.uk/road-accidents-safety-data/dft-road-casualty-statistics-casualty-last-5-years.csv
```

Switch between them with `DATASET` in `pipeline/config.py`.
