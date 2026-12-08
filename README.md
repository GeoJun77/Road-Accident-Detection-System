# Road-Accident-Detection-System

## Modelling notes

### Target leakage: do not use `casualty_severity` as a feature

In STATS19 the severity of a collision is *defined* as the severity of its
most severely injured casualty. Feeding `casualty_severity` (or
`casualty_adjusted_severity_*`, or `enhanced_casualty_severity`) into a model
that predicts `accident_severity` therefore hands the model the answer. It
would score close to perfect on paper and be useless in practice, because at
prediction time the casualty outcome is exactly what we do not know yet.

`03_features.py` deliberately leaves these columns out. Keep it that way.

### Encoding is not done in `03_features.py`

Two reasons:

1. The categorical columns stay human-readable, so the EDA notebooks can group
   and plot them directly.
2. An encoder (and any scaler) must be fitted on the training split only.
   Fitting it on the whole dataset leaks information from the test set into
   training. Encoding therefore belongs inside the model pipeline, in
   `06_severity_model.py`.

### Severity is not comparable across decades

The DfT also publishes `collision_adjusted_severity_serious` and
`collision_adjusted_severity_slight`. They exist because police reporting
systems (CRASH, COPA) changed over the years, which makes raw severity
comparisons between, say, 1995 and 2024 unreliable. Any long-term severity
trend in the EDA must mention this.

### Coordinates: use easting / northing, not latitude / longitude

`02_clean.py` keeps `location_easting_osgr` and `location_northing_osgr`,
the British National Grid coordinates, in **metres**. At UK latitude, 0.001
degrees of latitude is about 111 m but 0.001 degrees of longitude is only
about 65 m, so a grid built on degrees produces rectangles rather than
squares, and a DBSCAN `eps` expressed in degrees is an ellipse rather than a
circle. Clustering on easting/northing removes that distortion and makes
every parameter directly readable in metres.

### Known issue: DBSCAN chains the whole of London into one cluster

With the current parameters, cluster 0 covers 3,574 grid cells and 70k
collisions, which is central London rather than a hotspot. In dense urban
areas every dense cell has another dense cell within `eps`, so they chain
together. This also breaks the risk score, whose min-max scaling is dominated
by that single outlier. Candidate fixes: HDBSCAN (handles varying density),
clustering per local authority district, or a percentile-based risk score.


## How to run the pipeline

Run from the repo root, in this order. Settings (hotspot size, severity weights, test years) are in `pipeline/config.py`.

| Step | Script | Main output |
|---|---|---|
| 1-3 | `01_ingest.py`, `02_clean.py`, `03_features.py` | `data/processed/features.parquet` |
| 4 | `04_clustering.py` | `collision_clusters.parquet`, `hotspots_stats.csv` |
| 4b | `04b_risk_score.py` | `hotspots.csv`, `hotspots_detail.csv` |
| 6 | `06_severity_model.py` | `severity_model.joblib`, `reports/severity_model_results.json` |
| 7 | `07_hotspot_forecast.py` | `hotspot_forecast.csv`, `reports/hotspot_forecast_results.json` |

EDA: `notebooks/01_eda.ipynb`. Extra packages: `pyproj`, `scipy` (in `requirements.txt`).

## Results (STATS19, Great Britain, 2015-2025, 1,251,627 collisions)

### Hotspot clustering (replaces the degree-based DBSCAN)
The old clustering put 70,157 collisions into one cluster (central London). The new one clusters each local-authority district separately with HDBSCAN on OSGR easting/northing (metres) and splits any cluster wider than about 500 m.

| | Old (DBSCAN, degrees) | New (HDBSCAN per district, metres) |
|---|---|---|
| Hotspots | 1,336 | 10,700 |
| Largest hotspot | 70,157 collisions | 156 collisions |
| Median hotspot | - | 28 collisions, 313 m wide |
| Collisions inside a hotspot | 199,532 | 27.6% of all (345k) |

Stability check (fit on 2015-2022 only, test on 2023-2025): the top-100 hotspots had 3.3 times the average hotspot's collision rate in the later years and kept 90% of their earlier rate; 28.5% of 2023-2025 collisions fell inside a hotspot found from the earlier years; Spearman correlation of hotspot rates between the periods is 0.47.

Risk score: the old min-max score was dominated by the giant cluster. The new `risk_score` is the percentile rank (0-100) of a severity-weighted count (fatal 10, serious 3, slight 1); `risk_level` = Critical (top 5%), High, Medium, Low.

### Severity model (`06_severity_model.py`)
Predicts fatal / serious / slight from 23 scene-only features (road, speed limit, light, weather, time, vehicle types, driver age). Trained on 2015-2022, tested on 2023-2025; encoders fitted on the training years only.

| Test 2023-2025 | Always "slight" | Gradient boosting |
|---|---|---|
| Macro-F1 | 0.286 | 0.380 |
| Recall fatal / serious | 0 / 0 | 0.61 / 0.41 |
| AUC fatal vs rest | 0.50 | 0.81 |
| AUC serious-or-fatal vs slight | 0.50 | 0.68 |

Most important inputs: speed limit, number of vehicles, motorcycle involvement, pedestrian involvement, youngest driver's age.
Limitation: the model ranks risk but cannot predict an individual collision: only 4.9% of collisions it flags as fatal are fatal. Accuracy is not reported because the model deliberately over-flags severe cases (about 48% flagged serious-or-fatal vs 24-26% actual).

### Hotspot risk forecast (`07_hotspot_forecast.py`)
Predicts the severity-weighted collisions of each hotspot in the next 3 years from its previous 5 years (train: 2015-2019 -> 2020-2022; test: 2018-2022 -> 2023-2025; hotspots re-detected from the history window only).
Result: the model ranks hotspots no better than the simple baseline "past collision count" (Spearman 0.52 for both), so hotspots are persistent places and the road/vehicle mix adds almost nothing beyond past counts. The model's level forecast is better (mean absolute error 1.43 vs 1.70 for "same as past"), but it underestimates the average (2.73 predicted vs 3.26 actual).
`hotspot_forecast.csv` holds the forecast for the current hotspots (history 2021-2025, forecast 2026-2028).

## Assumptions made (change in `pipeline/config.py`)
- Hotspot = at least 20 collisions over 2015-2025 within about 500 m (a junction or short road stretch).
- Severity weights fatal 10 / serious 3 / slight 1 (an assumption, not an official cost figure).
- "Scene-only" severity model: excludes casualty-table columns (known only after the crash), `accident_year`, and hotspot statistics (they use the test years). `pedestrian_involved` is kept because a pedestrian is visible at the scene.

## Known data problems
- **Severity is not comparable across years.** The serious-or-fatal share rises from 15.4% (2015) to 26.2% (2025) while the fatal share stays about 1.2-1.5%: a reporting-system change (CRASH/COPA), not proof that roads got more dangerous. The DfT adjusted-severity columns are not in `features.parquet`.
- **`accident_ts` is 1-2 hours earlier than `date` + `time`** in every row (timezone bug in the Spark step). Do not use it; `hour`, `month`, `day_of_week`, `is_weekend` and `season` are correct. The database column `collision.accident_ts` has the same error and should be rebuilt.
- **Categorical columns are numeric STATS19 codes, not text.** Text labels for all of them are in `pipeline/labels.py` (junction_detail codes 0, 13, 16-19 are from the DfT STATS20 2024 specification, item 1.16a).
- No traffic-volume data: hotspots rank places by number and severity of collisions, not by risk per vehicle.
