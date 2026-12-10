# Road Accident Detection System

Context file for Claude Code. Save this at the repo root as `CLAUDE.md`.

Repo: https://github.com/GeoJun77/Road-Accident-Detection-System
Live site: https://roadsafety-rtu.austriaeast.cloudapp.azure.com

## What this project is

A university project for the **Information Retrieval** course at Riga Technical
University (RTU), taught by Asst. Prof. Padmaraj Nidagundi. Despite the course
name, the course content is Big Data processing, visualization and predictive
analytics, and the professor expects a full pipeline with a live demo:
ingestion → storage → processing → ML → dashboard.

The system detects **road accident hotspots** in Great Britain from open
government data, ranks them by risk, predicts collision severity, and serves
all of it through an interactive map and dashboards.

**Team (2 people):**

| Who | Owns |
|---|---|
| Geoffroy-Junior Gankoue-Dzon | ingestion, cleaning, feature joins, the severity and forecast models, database, backend, front end, deployment |
| Meganath Nandhakumar | EDA, clustering, STATS20 label tables |

## Data

**Source:** UK STATS19, published by the Department for Transport.
Page: https://www.gov.uk/government/statistics/road-safety-data
Licence: Open Government Licence v3.0.

Three tables linked by `accident_index`, 1979 to 2025, 4.3 GB of CSV:

| Table | Rows | Columns | Grain |
|---|---|---|---|
| collision | 9,116,625 | 44 | one row per collision |
| vehicle | 16,283,094 | 32 | one row per vehicle involved |
| casualty | 12,102,133 | 24 | one row per casualty |

Download links are in `data/README.md`. **The data is not in git** and must
never be committed. Each developer downloads it locally.

After cleaning and the 2015+ filter: **1,251,627 collisions, 395 districts.**

Severity distribution: 79.1% slight, 19.6% serious, 1.4% fatal.

## Pipeline

Each stage reads a Parquet file and writes the next one, so a failing stage can
be re-run alone and the two of us can work in parallel. Run from the repo root
(`python pipeline/0X_....py`).

| Script | Does |
|---|---|
| `01_ingest.py` | CSV → Parquet, column-name normalisation |
| `02_clean.py` | types, bad coordinates, duplicates, unknown codes, sanity checks |
| `03_features.py` | aggregate + join the 3 tables, derived features, grain check |
| `04_clustering.py` | HDBSCAN per district on metric coordinates → hotspots, out-of-time stability check |
| `04b_risk_score.py` | percentile-based risk score and risk levels |
| `05_load_db.py` | Parquet/CSV → PostgreSQL + PostGIS (COPY), fills `collision.cluster_id` |
| `06_severity_model.py` | severity classification (class-weighted gradient boosting) |
| `06b_calibrate.py` | calibrated twin of the severity model: train 2015-2021, Platt on 2022, test 2023-2025 |
| `07_hotspot_forecast.py` | 3-year forecast per hotspot |
| `08_ranking_eval.py` | the hotspot ranking scored as IR: precision@k, recall@k, nDCG@k, harm@k |
| `labels.py` | official STATS20 label tables (Meganath); `--check` finds unlabelled codes |
| `run_all.py` | runs the stages in order, stops at the first failure (`--from 04`, `--only 06 06b`, `--list`) |

`pipeline/config.py` holds every parameter. `DATASET` switches between `"dev"`
(small last-5-years files) and `"full"`. Always develop on `"dev"`.

Results land in `reports/*.json` (in git), which the API serves to the Method page.

## Results

**Clustering.** DBSCAN on lat/lon originally chained all of central London into
one cluster of 70,157 collisions. Replaced with HDBSCAN run per local authority
district on metric coordinates, plus a split of any cluster wider than ~500 m.

| | Before | After |
|---|---|---|
| Hotspots | 1,336 | **10,915** (545 Critical = top 5%) |
| Largest | 70,157 collisions | 156 |
| Median | — | 28 collisions, 313 m wide |

(Older notes say 10,700 or 10,683: earlier runs / other scikit-learn versions. 10,915 is what is in the database and on the site.)

Validated out of sample: hotspots fitted on 2015–2022 and tested on 2023–2025.
The top-100 hotspots had 3.4x the average later collision rate and kept 92% of
their earlier rate, so they are real places rather than noise.

**Ranking evaluation (IR).** 11,483 hotspots re-found on 2015-2022, judged on
2023-2025 harm; relevant = top 5% by later harm (574). Ranked by the map's
severity-weighted score: precision@100 **0.78** (random 0.05), nDCG@100 0.81.
Plain collision count ranks as well or slightly better (nDCG@10 0.905 vs 0.818):
fatal collisions are rare and scattered, so severity weighting adds noise to the
order. Present this honestly.

**Severity model.** Trained on 2015–2022, tested on 2023–2025, 23 scene-only
features. macro-F1 0.38 (always-slight baseline scores 0.29), fatal recall 0.62,
AUC 0.81 for fatal. Only 4.9% of the collisions it flags as fatal truly are, so
**the model ranks risk, it does not predict an individual collision.** Never
show an accuracy figure: always-slight would score 79%.

**Calibration.** The class weights inflate scores (mean "fatal" score 20.7% vs a
real 1.46%). The calibrated twin gives 1.45%; ECE fatal 0.19 → 0.001, serious-or-
fatal 0.30 → 0.018. Serious-or-fatal is under-predicted more each test year
(2025: 23% vs 26%) because of the reporting change below; fatal is unaffected.
The site shows calibrated probabilities plus the percentile among real collisions.

**Forecast model.** Ranks hotspots no better than the naive rule "most
collisions in the past" (both 0.52 Spearman). It is better at the level of harm
(error 1.42 against 1.70). This is a genuine negative result and should be
presented as a finding, not hidden: hotspots are persistent places, and road or
vehicle detail adds almost nothing beyond the past count.

## Decisions already made, with their reasons

Do not undo these without a reason. They are each defended in the report.

**Never use `casualty_severity` as a model feature.** In STATS19 the severity of
a collision is *defined* as the severity of its most severely injured casualty.
Feeding it to a model that predicts `accident_severity` hands over the answer.
Same for `casualty_adjusted_severity_*` and `enhanced_casualty_severity`.

**Cluster on `location_easting_osgr` / `location_northing_osgr`, not lat/lon.**
These are British National Grid coordinates, in metres. At UK latitude 0.001°
of latitude is ~111 m but 0.001° of longitude is only ~65 m, so a grid in
degrees gives rectangles and a DBSCAN `eps` in degrees is an ellipse.

**Aggregate before clustering.** scikit-learn's DBSCAN/HDBSCAN hold neighbour
lists in memory and do not scale to 1.25 M raw points on a laptop. Collisions
are snapped to a 100 m grid, counted per cell, and only dense cells are
clustered.

**Aggregate before joining the three tables.** They have different grains, so a
direct join multiplies rows. Each table is reduced to one row per
`accident_index` first. `03_features.py` asserts the row count stays at
1,251,627; if it changes, an aggregation is wrong.

**No encoding or scaling in `03_features.py`.** The categorical columns stay
readable for the EDA, and the encoder must be fitted on the training split only
to avoid leaking the test set. Encoding lives inside the model pipeline.

**Severity is not comparable across years.** The serious-or-fatal share rises
from 15.4% (2015) to 26.2% (2025) while total collisions fall from 140k to 101k.
This is a police reporting-system change (CRASH/COPA), not roads getting more
dangerous. Any long-term severity trend must say so. The DfT publishes
`collision_adjusted_severity_*` columns for this reason; they are not yet in
`features.parquet`.

**Hotspots measure where collisions concentrate, not risk per vehicle.** There
is no traffic-volume data in STATS19, so a busy junction naturally records more
collisions without necessarily being more dangerous per vehicle. Stated as a
limit on the Method page; DfT traffic counts are the natural extension (decided
2026-12-08 not to add them in this project).

**`junction_detail` changed format in 2024.** Missing share: 0% (2015), 2.3%
(2023), 6.9% (2024), 8.0% (2025). Listed as a limit.

**API labels are short forms of `pipeline/labels.py`.** A test checks that every
code the API offers exists in the official tables (old surface codes 6 "oil" and
7 "mud" never occur in 2015-2025 and were removed).

## Tech stack

- **Processing:** PySpark (local mode), pandas
- **ML:** scikit-learn 1.5.2 (HDBSCAN, gradient boosting, calibration), scipy.
  The joblib models in `models/` must be loaded with the same scikit-learn version.
- **Storage:** Parquet for intermediates, PostgreSQL 16 + PostGIS 3.4 for serving
  (`sql/01_schema.sql`, `02_indexes.sql`, `03_search.sql` with `collisions_near`)
- **API:** FastAPI (`backend/`), routes under `/api`: meta, results, hotspots,
  heatmap, search, geocode (postcodes.io proxy), stats, model, predict, predict/check, area, forecast.
  Tests: `python -m pytest backend/tests -q` (database tests skip without data).
- **Front end:** Next.js 16 + React 19 + Tailwind v4 (`frontend/`), Leaflet used
  imperatively through `useLeaflet` (react-leaflet crashed under Next's Activity),
  Recharts. Pages: map, search, statistics, prediction, method. Shareable URLs
  (`/?hotspot=8943`, `/search?lat=&lon=&radius=`), night mode (palette swap in
  `globals.css`), mobile layout. The Streamlit dashboard was removed (in git history).
- **Prediction vs reality** (added 2026-12-09): hotspot detail shows expected 2023-25 (its 2015-22
  harm/year) vs actual, and recent 2021-25 vs forecast 2026-28; map colour mode "Expected vs actual
  2023-25" (as expected = within max(1, 25%)); Prediction page compares the calibrated chances with
  real 2023-25 collisions of the same kind (`/api/predict/check`, conditions dropped until n >= 300);
  Method page shows the forecast backtest (`backtest` block written by `07_hotspot_forecast.py`).
  The per-hotspot check is slightly favourable (hotspots were found on all years); the strict test
  is `08_ranking_eval.py`.
- **Retrieval component:** PostGIS "collisions within R m of a point, ranked by
  severity then distance" on the Search page, plus the hotspot ranking evaluated
  with IR measures. Do not drop it: it ties the project to the course title.
- **Deployment:** Azure for Students VM (Austria East, Standard_B2als_v2, ~$31/month
  from the $100 credit), `docker-compose.prod.yml` = PostGIS + API + web + Caddy
  (HTTPS). Guide: `deploy/DEPLOY_AZURE.md`. Update the live site after a commit:
  `./deploy/update.sh` (keeps database and models).
- **CI:** `.github/workflows/ci.yml` — pytest, compileall, tsc, eslint, next build.

## Environment gotchas

These cost hours to discover. Respect them.

**Run everything in WSL, not Windows.** PySpark on Windows needs `winutils.exe`
and a Hadoop install. In WSL a plain `pip install pyspark` is enough.

**WSL needs memory.** The default is half the host RAM, which was 3.7 GB on an
8 GB machine, and Spark got OOM-killed repeatedly. `C:\Users\<user>\.wslconfig`:

```ini
[wsl2]
memory=5GB
swap=6GB
```

Then `wsl --shutdown` and reopen. Spark driver memory is set to `2g` in
`pipeline/utils/spark_session.py`; do not raise it above what WSL has.

**Work inside the WSL filesystem** (`~/projects/...`), not under `/mnt/c/`.
Reading 4 GB across the Windows filesystem boundary is several times slower.

**Do not use `partitionBy` when writing Parquet.** With 46 years it opens too
many output files at once and the JVM gets OOM-killed. Parquet row-group
statistics still allow Spark to skip blocks when filtering on `accident_year`.

**`mode("overwrite")` deletes the target directory before writing.** A killed
write therefore destroys the previous output. Never delete a source CSV until
the derived Parquet has been read back successfully — `ls` showing a directory
proves nothing.

**The DfT column names changed.** Recent files use `collision_index`,
`collision_year`, `collision_severity`. `01_ingest.py` renames them to
`accident_*` right after ingestion, so the rest of the pipeline sees one set of
names. This is the place to add any new source's naming.

**The DfT download server refuses byte-range requests**, so `curl -C -` cannot
resume. It also drops connections regularly. Use:

```bash
curl -L --http1.1 --retry 10 --retry-delay 5 --retry-all-errors -O <url>
```

**`setuptools` and `pyarrow` are required** on Python 3.12. PySpark 3.5 imports
`distutils`, which 3.12 removed, and pandas needs pyarrow for Parquet.

**The categorical columns are numeric STATS19 codes, not text.** Unknown values
(-1, 9, 99) are converted to NULL in `02_clean.py`.

**Node in WSL:** use the nvm Node (`~/.nvm/versions/node/v22.*/bin`); a bare
`npx` may resolve to the Windows npm.

**Docker Desktop on Geoffroy's PC:** image builds fail on pip SSL
(`CERTIFICATE_VERIFY_FAILED`, likely antivirus HTTPS inspection) — build on the VM.
If Docker Desktop will not start because of a stale `.sock` file in
`AppData\Local\Docker\run` or `AppData\Local\docker-secrets-engine`, quit Docker
and rename that folder.

**Azure for Students** only allows norwayeast, spaincentral, francecentral,
austriaeast, italynorth (`RequestDisallowedByAzure` elsewhere). Hugging Face
Docker Spaces need a paid plan; Oracle Free Tier sign-up failed.

## Open tasks

- Add the DfT adjusted-severity columns to `03_features.py` so a fair long-term
  severity trend becomes possible.
- README (Geoffroy).
- Final PR `feature-react` → `main`, reviewed by Meganath.

## Working conventions

- One branch per task, one pull request reviewed by the other person, no direct
  commits to `main`.
- `data/` is gitignored. Check `git status` shows no `.csv`, `.parquet`, `.dump`
  or `.env` before committing.
- Pipeline scripts are numbered and run in order. Each reads a Parquet and
  writes the next.
- Every pipeline stage ends with sanity checks that fail loudly rather than
  passing wrong data downstream. Keep that pattern in anything new.
