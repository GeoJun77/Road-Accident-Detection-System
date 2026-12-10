# Road Accident Hotspot Detection — Great Britain

Finds the places in Great Britain where road collisions concentrate, ranks them by harm,
estimates how severe a collision is likely to be, and serves it all through an interactive map.

**Live site:** https://roadsafety-rtu.austriaeast.cloudapp.azure.com
(example: [a Critical hotspot](https://roadsafety-rtu.austriaeast.cloudapp.azure.com/?hotspot=8943))

Course project for **Information Retrieval** at Riga Technical University (RTU),
taught by Asst. Prof. Padmaraj Nidagundi.

| Who | Did |
|---|---|
| Geoffroy-Junior Gankoue-Dzon | ingestion, cleaning, feature joins, the severity and forecast models, database, API, front end, deployment |
| Meganath Nandhakumar | EDA, clustering, STATS20 label tables |

![Hotspot map: 10,915 hotspots coloured by risk level over a heatmap of all collisions](docs/map.webp)

## What the site does

| Page | What you can do |
|---|---|
| **Hotspot map** | 10,915 hotspots coloured by risk level, by 2026-28 forecast, or by expected vs actual harm in 2023-2025; filter by risk level, road user and light; click one for its history, conditions, prediction vs reality, and a shareable link |
| **Search** | Pick a point (click, city, postcode or place name) and retrieve every collision within a radius, ranked by severity then distance |
| **Statistics** | Trends by year, hour, day, road and weather, with the caveats on severity reporting |
| **Prediction** | Describe a road scene and get a calibrated chance that a collision there is serious or fatal, checked against real collisions of the same kind in 2023-2025 |
| **Method & limits** | The pipeline, every evaluation figure, and what each model cannot say |

Night mode and a mobile layout are included.

![Search page: the 1,151 collisions within 500 m of Trafalgar Square, ranked by severity](docs/search.webp)

## Data

**UK STATS19**, Department for Transport —
https://www.gov.uk/government/statistics/road-safety-data — Open Government Licence v3.0.

Three tables linked by `accident_index`, 1979–2025, 4.3 GB of CSV:

| Table | Rows | Grain |
|---|---|---|
| collision | 9,116,625 | one row per collision |
| vehicle | 16,283,094 | one row per vehicle involved |
| casualty | 12,102,133 | one row per casualty |

The project uses **2015–2025: 1,251,627 collisions in 395 districts**
(79.1% slight, 19.6% serious, 1.4% fatal).
The data is **not in git**; download links are in [`data/README.md`](data/README.md).

## Architecture

```
CSV ──► Parquet (PySpark) ──► clean ──► features ──► hotspots (HDBSCAN) ──► risk score
                                             │                                   │
                                             └──► severity model + calibration   │
                                                                                 ▼
                         PostgreSQL 16 + PostGIS ◄──────────────────────── load_db
                                     │
                              FastAPI (/api) ──► Next.js 16 front end ──► Caddy (HTTPS)
```

| Layer | Tools |
|---|---|
| Processing | PySpark (local mode), pandas |
| Machine learning | scikit-learn 1.5.2 (HDBSCAN, gradient boosting, Platt calibration), scipy |
| Storage | Parquet for intermediate files, PostgreSQL 16 + PostGIS 3.4 for serving |
| API | FastAPI — `meta`, `results`, `hotspots`, `heatmap`, `search`, `geocode`, `stats`, `model`, `predict`, `area`, `forecast` |
| Front end | Next.js 16, React 19, Tailwind v4, Leaflet, Recharts |
| Deployment | Docker Compose on an Azure VM (PostGIS + API + web + Caddy) |
| CI | GitHub Actions: pytest, compileall, tsc, eslint, next build |

## Pipeline

Each stage reads a Parquet file and writes the next, and ends with sanity checks that stop the
pipeline rather than pass wrong data on. All parameters are in
[`pipeline/config.py`](pipeline/config.py).

| Script | Does |
|---|---|
| `01_ingest.py` | CSV → Parquet, renames the new DfT column names (`collision_*`) to `accident_*` |
| `02_clean.py` | types, invalid coordinates, duplicates, unknown codes (-1, 9, 99) → NULL, sanity checks |
| `03_features.py` | aggregates the vehicle and casualty tables per collision, joins, derived features; fails if the row count changes |
| `04_clustering.py` | HDBSCAN per district on metric coordinates → hotspots; out-of-time stability check |
| `04b_risk_score.py` | percentile risk score and risk levels |
| `05_load_db.py` | loads everything into PostgreSQL/PostGIS with COPY |
| `06_severity_model.py` | severity classifier (class-weighted gradient boosting) |
| `06b_calibrate.py` | calibrated version of the severity model |
| `07_hotspot_forecast.py` | 3-year harm forecast per hotspot |
| `08_ranking_eval.py` | evaluates the hotspot ranking with IR measures |
| `labels.py` | official STATS20 code tables (`--check` lists unlabelled codes) |
| `run_all.py` | runs the stages in order and stops at the first failure |

Results are written to `reports/*.json`, which the Method page reads. EDA: `notebooks/01_eda.ipynb`.

## Results

### 1. Hotspots

The first version ran DBSCAN on latitude/longitude and chained all of central London into a
single "hotspot" of 70,157 collisions. It was replaced by HDBSCAN run **per local-authority
district** on British National Grid coordinates (metres), with any cluster wider than ~500 m split.

| | DBSCAN (degrees) | HDBSCAN per district (metres) |
|---|---|---|
| Hotspots | 1,336 | **10,915** (545 Critical = top 5%) |
| Largest | 70,157 collisions | 156 collisions |
| Median | — | 28 collisions, 313 m wide |

**Out-of-time check** (hotspots found on 2015–2022, tested on 2023–2025): the top 100 had
**3.4×** the average hotspot's later collision rate and kept **92%** of their earlier rate;
only 1.3% of hotspots had no collision afterwards. Hotspots are real, persistent places.

Risk score = percentile rank of a severity-weighted count (fatal 10, serious 3, slight 1).
Levels: Critical (top 5%), High, Medium, Low.

### 2. Retrieval evaluation — the hotspot ranking as an IR problem

The map's ranking is treated as a ranked list of "documents". 11,483 hotspots are re-found on
2015–2022 and judged against what happened in 2023–2025: a hotspot is **relevant** if its later
harm is in the top 5% (574 hotspots); nDCG uses that harm as graded relevance.

| Ranking | P@10 | P@100 | nDCG@10 | nDCG@100 | R@500 |
|---|---|---|---|---|---|
| Severity-weighted score (the map) | 1.00 | **0.78** | 0.818 | 0.812 | 0.41 |
| Plain collision count | 1.00 | 0.80 | **0.905** | 0.827 | 0.42 |
| Last 3 years only | 1.00 | 0.60 | 0.686 | 0.688 | — |
| Random order (200 shuffles) | 0.06 | 0.05 | 0.161 | 0.219 | — |

The ranking is far better than chance. Plain collision count ranks slightly better than the
severity-weighted score: fatal collisions are rare and scattered, so weighting them adds noise
to the order. We report this rather than hide it.

The **Search** page is the second retrieval component: a PostGIS `ST_DWithin` query on a GiST
spatial index returns all collisions within R metres of a point, ranked by severity, then
distance, then date. Postcodes and place names are resolved through postcodes.io.

![Method page: the ranking scored with precision@k and nDCG@k](docs/method.png)

### 3. Severity model

Predicts fatal / serious / slight from **23 scene-only features** (road, speed limit, light,
weather, time, vehicle types, driver age). Trained on 2015–2022, tested on 2023–2025;
encoders are fitted on training years only.

| Test 2023–2025 | Always "slight" | Logistic regression | Gradient boosting |
|---|---|---|---|
| Macro-F1 | 0.286 | 0.351 | **0.380** |
| Recall fatal | 0 | 0.63 | 0.62 |
| Recall serious | 0 | 0.37 | 0.41 |
| AUC fatal vs rest | 0.50 | 0.78 | **0.81** |
| AUC serious-or-fatal | 0.50 | 0.65 | 0.68 |

Strongest inputs: speed limit, number of vehicles, pedestrian involved, motorcycle, youngest
driver's age.

**The model ranks risk; it does not predict an individual collision.** Only 4.9% of the
collisions it flags as fatal are fatal. Accuracy is never reported: always answering "slight"
would score 79%.

**Calibration.** The class weights inflate the raw scores (mean "fatal" score 20.7% against a
real 1.46%). A calibrated version (train 2015–2021, Platt scaling on 2022, test 2023–2025)
gives 1.45%. Expected calibration error drops from 0.193 to 0.001 for fatal and from 0.302 to
0.018 for serious-or-fatal. The site shows these calibrated probabilities.

### 4. Hotspot forecast — a negative result

Predicts each hotspot's severity-weighted collisions over the next 3 years from its previous 5.

| | Spearman (ranking) | Mean absolute error |
|---|---|---|
| Gradient boosting | 0.523 | **1.42** |
| Past collision count | 0.521 | — |
| Same as past | — | 1.70 |

The model ranks hotspots **no better** than "most collisions in the past". It is better at
estimating the level of harm: 69% of hotspots are forecast close to reality, against 56% for
"same as the past" (close = within 50%, or within 1 point per year for small hotspots). Conclusion: hotspots are persistent places, and road or vehicle
details add almost nothing beyond past counts.

## Design decisions

- **No target leakage.** In STATS19 a collision's severity *is* the severity of its worst
  casualty, so `casualty_severity` and its variants are never model inputs.
- **Metric coordinates.** Clustering uses OSGR easting/northing (metres). In degrees, 0.001° of
  latitude is ~111 m but 0.001° of longitude only ~65 m in the UK, which distorts every distance.
- **Aggregate before clustering.** Collisions are snapped to a 100 m grid and only dense cells
  are clustered; HDBSCAN cannot hold 1.25 M raw points in a laptop's memory.
- **Aggregate before joining.** The three tables have different grains; each is reduced to one
  row per `accident_index` first.
- **Encoding inside the model pipeline**, fitted on the training split only.
- **Time-based splits everywhere** (train on earlier years, test on later ones), never random splits.

## Limits

- **Hotspots measure where collisions concentrate, not risk per vehicle.** STATS19 has no traffic
  volumes, so a busy junction records more collisions without being more dangerous per car.
- **Severity is not comparable across years.** The serious-or-fatal share rises from 15.4% (2015)
  to 26.2% (2025) while collisions fall from 140k to 101k. This is a police reporting change
  (CRASH/COPA), not more dangerous roads. The DfT adjusted-severity columns are not yet used.
- **`junction_detail` changed format in 2024** (missing values: 0% in 2015, 8.0% in 2025).
- **`accident_ts` is 1–2 hours off** (timezone issue in the Spark step). It is not used; `hour`,
  `day_of_week` and `month` are correct.
- Severity weights 10 / 3 / 1 are an assumption, not an official cost figure.

## Run it locally

Requirements: Python 3.12, Node 22, Docker, ~20 GB of free disk. On Windows, run everything in
**WSL** (PySpark needs Hadoop binaries on Windows) and give WSL at least 5 GB of memory.

```bash
# 1. Python environment
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 2. Data: download the three CSV files into data/raw/ (see data/README.md)

# 3. Database
cp .env.example .env          # then change the password
docker compose up -d          # PostgreSQL + PostGIS, schema created automatically

# 4. Pipeline (set DATASET = "dev" in pipeline/config.py for a quick run on 5 years)
python pipeline/run_all.py              # every stage; stops at the first failure
python pipeline/run_all.py --from 04    # resume from a stage
python pipeline/run_all.py --list       # show the stages

# 5. API (docs at http://localhost:8000/docs)
uvicorn backend.app.main:app --reload --reload-dir backend

# 6. Front end (http://localhost:3000), in another terminal
cd frontend && npm install && npm run dev
```

Tests: `python -m pytest backend/tests -q` (database tests are skipped when no data is loaded).

## Deployment

The live site runs on an Azure for Students VM (Austria East, 2 vCPU / 4 GB) with
`docker-compose.prod.yml`: PostGIS, the API, the Next.js server and Caddy for HTTPS.
The step-by-step guide is [`deploy/DEPLOY_AZURE.md`](deploy/DEPLOY_AZURE.md).
After a commit, `./deploy/update.sh` rebuilds the site without touching the database.

## Repository layout

```
pipeline/   data processing and models (01 → 08), config.py, labels.py, run_all.py
backend/    FastAPI app and tests
frontend/   Next.js app
sql/        schema, indexes, spatial search function
reports/    evaluation results (JSON) read by the Method page
models/     trained models (joblib, scikit-learn 1.5.2)
notebooks/  exploratory analysis
deploy/     production compose file, Caddy, scripts, Azure guide
docs/       screenshots
data/       not in git — see data/README.md
```

## Licence

Data: © Crown copyright, Department for Transport, Open Government Licence v3.0.
