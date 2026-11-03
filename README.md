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
