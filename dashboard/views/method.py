"""Method & limits: how the system is built, how it was validated, and what it cannot say."""
import streamlit as st

from lib.labels import SEVERITY_TREND_NOTE, TRAFFIC_NOTE
from lib.db import hotspot_counts
from lib.model import results

st.title("Method & limits")
st.caption("Riga Technical University · Information Retrieval course project · "
           "Geoffroy-Junior Gankoue-Dzon & Meganath Nandhakumar")

st.subheader("Pipeline")
N_HOT = hotspot_counts()["hotspots"]
st.graphviz_chart(f"""
digraph {{
  rankdir=LR; node [shape=box, style="rounded,filled", fillcolor="#f5f5f5", color="#999999", fontname="Helvetica", fontsize=11];
  edge [color="#888888"];
  raw   [label="STATS19 CSV\\n3 tables, 1979-2025\\n4.3 GB, 37.5 M rows"];
  spark [label="PySpark\\ningest, clean,\\naggregate + join"];
  feat  [label="features.parquet\\n1,251,627 collisions\\n2015-2025"];
  clu   [label="HDBSCAN per district\\n(metres, max 500 m)\\n{N_HOT:,} hotspots"];
  risk  [label="Risk score\\npercentile of\\nseverity-weighted count"];
  sev   [label="Severity model\\ngradient boosting"];
  fc    [label="Hotspot forecast\\n2026-2028"];
  db    [label="PostgreSQL + PostGIS\\nGIST spatial index", fillcolor="#fde2e2"];
  app   [label="Streamlit dashboard\\nmap · search · stats\\nprediction", fillcolor="#fde2e2"];
  raw -> spark -> feat; feat -> clu -> risk -> db; feat -> sev -> app; clu -> fc -> db; feat -> db; db -> app;
}}""", use_container_width=True)

st.subheader("The retrieval component")
st.markdown("""
The **Search** page is an information-retrieval query over 1.25 M geo-referenced documents (collisions):
given a point and a radius, PostGIS selects the candidates with `ST_DWithin` on a **GIST spatial index**
(an R-tree, so the search does not scan the whole table), then ranks them: **most severe first, then
closest, then most recent**. A search answers in tens of milliseconds. The same function,
`collisions_near(lon, lat, radius_m)`, can be called from SQL or any client.
""")

st.subheader("How we know it works")
stab = results("clustering_stability")
sev = results("severity_model_results").get("test_results", {})
fc = results("hotspot_forecast_results")
g = sev.get("Gradient boosting", {})
d = sev.get("Baseline: always 'slight'", {})
c1, c2, c3 = st.columns(3)
with c1:
    st.markdown("**Hotspots are real places**")
    if stab:
        st.markdown(f"""
Fitted on 2015-2022, checked on 2023-2025:
- top-100 hotspots: **{stab['counts_only: top100_lift']:.1f}×** the average hotspot's later collision rate
- they kept **{100 * stab['counts_only: top100_persistence']:.0f}%** of their earlier rate
  (all of GB: {100 * stab['counts_only: national_trend (all collisions)']:.0f}%)
- reproduced on a second machine: 98.5% of collisions grouped the same way""")
with c2:
    st.markdown("**Severity model**")
    if g:
        st.markdown(f"""
Trained 2015-2022, tested on 2023-2025:
- macro-F1 **{g['macro_F1']:.2f}** vs {d.get('macro_F1', 0):.2f} for "always slight"
- fatal recall **{100 * g['recall_fatal']:.0f}%**, AUC fatal **{g['AUC_fatal']:.2f}**
- but only {100 * g['precision_fatal']:.1f}% of "fatal" flags are fatal: it ranks risk, it does not
  predict a single collision""")
with c3:
    st.markdown("**Hotspot forecast**")
    if fc:
        rm = fc["ranking_metrics"]
        st.markdown(f"""
History 2018-2022 → outcome 2023-2025:
- level error **{fc['mae']['model']:.2f}** vs {fc['mae']['same_as_past']:.2f} ("same as the past") and
  {fc['mae'].get('always_the_average', float('nan')):.2f} (average)
- ranking: **{rm['Model (gradient boosting)']['spearman']:.2f}**, the same as counting past
  collisions ({rm['Baseline: past collision count']['spearman']:.2f}): a negative result we report""")

st.subheader("Limits")
st.markdown(f"""
- **No exposure data.** {TRAFFIC_NOTE} Adding DfT traffic counts is the natural next step.
- **Severity drift.** {SEVERITY_TREND_NOTE} The serious-or-fatal share rises from 15% (2015) to 26% (2025)
  while collisions fall.
- **Reported collisions only.** STATS19 covers injury collisions reported to the police; many slight
  injuries are never reported.
- **One test period.** Each model is validated on a single later period (2023-2025).
- **Coded categories.** Some STATS19 codes (part of the junction types) are not labelled yet.
""")

st.subheader("Data and tools")
st.markdown("""
- **Data:** UK STATS19 road safety data, Department for Transport, Open Government Licence v3.0
  ([gov.uk](https://www.gov.uk/government/statistics/road-safety-data)).
- **Stack:** PySpark, pandas, scikit-learn (HDBSCAN, gradient boosting), PostgreSQL + PostGIS, Streamlit,
  pydeck, folium, Altair, Docker.
- **Code:** [github.com/GeoJun77/Road-Accident-Detection-System](https://github.com/GeoJun77/Road-Accident-Detection-System)
""")
