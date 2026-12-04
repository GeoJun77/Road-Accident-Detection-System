"""Hotspot map: where collisions concentrate, filtered by period, road user and light, with a detail card."""
import altair as alt
import folium
import numpy as np
import pandas as pd
import streamlit as st
from folium.plugins import HeatMap
from streamlit_folium import st_folium

from lib.db import hotspot_counts, query
from lib.model import results
from lib.labels import (DAY_OF_WEEK, DAY_ORDER, LIGHT_FILTER, RISK_COLOR, RISK_LEVELS, ROAD_USER_FILTER, SEVERITY,
                        SEVERITY_TREND_NOTE, TRAFFIC_NOTE, district_name)
from lib.maps import base_map, clicked_point, hex_color

SEV_HEX = {1: "#7f1d1d", 2: "#e15759", 3: "#f28e2b"}
FORECAST_RAMP = ["#7f1d1d", "#e15759", "#f28e2b", "#edc948"]     # highest forecast quarter first

st.title("Road accident hotspots in Great Britain")
HC = hotspot_counts()
N_FORECAST = results("hotspot_forecast_results").get("forecast_hotspots")
st.caption(f"{HC['hotspots']:,} hotspots found by HDBSCAN in each local authority district: places of about "
           "300 m with at least 20 collisions over 2015-2025, ranked by a severity-weighted score.")
ss = st.session_state

# ------------------------------------------------------------------ filters
with st.sidebar:
    st.header("Filters")
    years = st.slider("Years", 2015, 2025, (2015, 2025))
    levels = st.multiselect("Risk level", RISK_LEVELS, default=["Critical"],
                            help=f"Critical = top 5% of hotspots by severity-weighted score ({HC['critical']:,} places).")
    road_user = st.selectbox("Road user", list(ROAD_USER_FILTER))
    light = st.selectbox("Light", list(LIGHT_FILTER))
    colour_by = st.radio("Colour hotspots by", ["Risk level (past)", "Forecast 2026-2028"],
                         help=f"The forecast exists for {HC['with_forecast']:,} hotspots that were still active in 2021-2025.")
    heat = st.toggle("Show all collisions as a heatmap", value=False)

if not levels:
    st.info("Pick at least one risk level in the sidebar.")
    st.stop()

where = f"c.accident_year BETWEEN :y0 AND :y1 AND {ROAD_USER_FILTER[road_user]} AND {LIGHT_FILTER[light]}"
params = dict(y0=years[0], y1=years[1], levels=list(levels))

hot = query(f"""
    SELECT h.cluster_id, h.district, h.risk_level, h.risk_score, h.n_accidents, h.diameter_m,
           h.forecast_rank, h.forecast_score_per_year,
           ST_X(h.geom::geometry) AS lon, ST_Y(h.geom::geometry) AS lat,
           count(*) AS n_period,
           count(*) FILTER (WHERE c.accident_severity = 1) AS fatal,
           count(*) FILTER (WHERE c.accident_severity = 2) AS serious
    FROM hotspot h JOIN collision c USING (cluster_id)
    WHERE h.risk_level = ANY(:levels) AND {where}
    GROUP BY h.cluster_id""", **params)
hot["district_name"] = hot.district.map(district_name)

# ------------------------------------------------------------------ headline numbers
c1, c2, c3, c4 = st.columns(4)
c1.metric("Hotspots shown", f"{len(hot):,}")
c2.metric(f"Collisions in them ({years[0]}-{years[1]})", f"{int(hot.n_period.sum()):,}")
c3.metric("Fatal", f"{int(hot.fatal.sum()):,}")
c4.metric("Serious", f"{int(hot.serious.sum()):,}")

if hot.empty:
    st.warning("No hotspot matches these filters.")
    st.stop()

# ------------------------------------------------------------------ map (same OpenStreetMap base as Search)
selected = ss.get("map_selected")
if selected not in set(hot.cluster_id):          # filters changed and the hotspot is no longer shown
    selected = ss["map_selected"] = None

if colour_by.startswith("Risk"):
    hot["color"] = hot.risk_level.map(lambda r: hex_color(RISK_COLOR[r]))
else:
    pct = hot.forecast_rank.rank(pct=True)       # small = highest forecast among those shown
    hot["color"] = [FORECAST_RAMP[min(int(p * 4), 3)] if p == p else "#a0a0a0" for p in pct]
hot["px"] = np.clip(3 + np.sqrt(hot.n_period) / 1.5, 3, 16)   # marker size grows with the collisions
hot["forecast_txt"] = hot.forecast_score_per_year.map(lambda v: "no forecast" if v != v else f"{v:.1f} / year")

if selected is not None:
    sel = hot.loc[hot.cluster_id == selected].iloc[0]
    fmap = base_map((sel.lat, sel.lon), 16)
elif hot.lat.max() - hot.lat.min() > 1.5:
    fmap = base_map()
else:
    fmap = base_map((hot.lat.mean(), hot.lon.mean()), 11)

if heat:
    cells = query(f"""
        SELECT round(ST_Y(c.geom::geometry)::numeric, 2)::float AS lat,
               round(ST_X(c.geom::geometry)::numeric, 2)::float AS lon, count(*) AS n
        FROM collision c WHERE {where} GROUP BY 1, 2""", y0=years[0], y1=years[1])
    HeatMap(cells[["lat", "lon", "n"]].values.tolist(), radius=10, blur=12, min_opacity=0.25,
            max_zoom=10, name="All collisions").add_to(fmap)

features = [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [r.lon, r.lat]},
             "properties": {"id": int(r.cluster_id), "color": r.color, "px": float(r.px),
                            "label": f"<b>Hotspot {r.cluster_id}</b> · {r.risk_level} · {r.district_name}<br>"
                                     f"{r.n_period} collisions in the period ({r.fatal} fatal, {r.serious} serious)"
                                     f"<br>Forecast 2026-2028: {r.forecast_txt}"}}
            for r in hot.itertuples()]
folium.GeoJson(
    {"type": "FeatureCollection", "features": features}, name="Hotspots",
    marker=folium.CircleMarker(),
    style_function=lambda f: {"radius": f["properties"]["px"], "fillColor": f["properties"]["color"],
                              "color": "#ffffff", "weight": 1, "fillOpacity": 0.85},
    tooltip=folium.GeoJsonTooltip(fields=["label"], labels=False),
).add_to(fmap)

if selected is not None:                         # draw the hotspot's own collisions, like the Search map
    folium.Circle([sel.lat, sel.lon], radius=float(sel.diameter_m) / 2 + 30, color="#1f3b57", weight=2,
                  fill=False).add_to(fmap)
    pts = query(f"""SELECT ST_Y(c.geom::geometry) AS lat, ST_X(c.geom::geometry) AS lon, accident_severity,
                           accident_ts FROM collision c WHERE cluster_id = :id AND {where}""",
                id=int(selected), y0=years[0], y1=years[1])
    for r in pts.itertuples():
        folium.CircleMarker([r.lat, r.lon], radius=5 if r.accident_severity < 3 else 3,
                            color=SEV_HEX[r.accident_severity], fill=True, fill_opacity=0.8, weight=0,
                            tooltip=f"{SEVERITY[r.accident_severity]} · {r.accident_ts:%d %b %Y %H:%M}").add_to(fmap)

out = st_folium(fmap, height=560, use_container_width=True, returned_objects=["last_object_clicked"],
                key="hotspot_map")
st.caption(f"Marker size = collisions in {years[0]}-{years[1]}. Click a hotspot to zoom in and see its "
           f"details. {TRAFFIC_NOTE}")

click = clicked_point(out, "map_last_click", "last_object_clicked")
if click:                                        # nearest hotspot to the clicked marker
    d2 = (hot.lat - click[0]) ** 2 + ((hot.lon - click[1]) * np.cos(np.radians(click[0]))) ** 2
    nearest = int(hot.cluster_id.iloc[int(np.argmin(d2.values))])
    if nearest != selected:
        ss["map_selected"] = nearest
        st.rerun()

# ------------------------------------------------------------------ no selection: top list
if selected is None:
    st.info("Click a hotspot on the map to see why it is dangerous.")
    top = hot.sort_values(["n_period", "fatal"], ascending=False).head(15)
    st.subheader("Most collisions in the selected period")
    st.dataframe(top[["cluster_id", "district_name", "risk_level", "n_period", "fatal", "serious", "forecast_rank"]]
                 .rename(columns={"cluster_id": "Hotspot", "district_name": "District", "risk_level": "Risk level",
                                  "n_period": "Collisions", "fatal": "Fatal", "serious": "Serious",
                                  "forecast_rank": "Forecast rank"}),
                 hide_index=True, use_container_width=True,
                 column_config={"Hotspot": st.column_config.NumberColumn(format="%d"),
                                "Forecast rank": st.column_config.NumberColumn(format="%d")})
    st.stop()

# ------------------------------------------------------------------ detail card
hid = int(selected)
if st.button("← Back to all hotspots"):
    ss["map_selected"] = None
    st.rerun()
h = query("""SELECT h.*, ST_X(h.geom::geometry) AS lon, ST_Y(h.geom::geometry) AS lat
             FROM hotspot h WHERE cluster_id = :id""", id=hid).iloc[0]
st.subheader(f"Hotspot {hid} · {h.risk_level} · {district_name(h.district)}")

a, b, c, d = st.columns(4)
a.metric("Collisions 2015-2025", f"{h.n_accidents}")
b.metric("Fatal / serious", f"{h.n_fatal} / {h.n_serious}")
c.metric("Risk score", f"{h.risk_score:.1f} / 100", help="Percentile of the severity-weighted score.")
d.metric("Forecast 2026-2028", "none" if pd.isna(h.forecast_rank) else f"rank {int(h.forecast_rank):,}",
         help="Severity-weighted collisions per year expected in 2026-2028, ranked among the "
              + (f"{N_FORECAST:,} " if N_FORECAST else "") + "hotspots active in 2021-2025 (1 = highest).")

per_year = query("""SELECT accident_year AS year,
                           count(*) FILTER (WHERE accident_severity = 3) AS "Slight",
                           count(*) FILTER (WHERE accident_severity = 2) AS "Serious",
                           count(*) FILTER (WHERE accident_severity = 1) AS "Fatal"
                    FROM collision WHERE cluster_id = :id GROUP BY 1 ORDER BY 1""", id=hid)
per_year = per_year.set_index("year").reindex(range(2015, 2026), fill_value=0).reset_index()
long = per_year.melt("year", var_name="Severity", value_name="Collisions")
left, right = st.columns(2)
with left:
    st.markdown("**Collisions per year**")
    st.altair_chart(alt.Chart(long).mark_bar().encode(
        x=alt.X("year:O", title=None), y=alt.Y("Collisions:Q", title=None),
        color=alt.Color("Severity:N", scale=alt.Scale(domain=["Fatal", "Serious", "Slight"],
                                                      range=["#7f1d1d", "#e15759", "#f28e2b"])),
        order=alt.Order("Severity:N", sort="descending"), tooltip=["year", "Severity", "Collisions"]),
        use_container_width=True)
    st.caption(SEVERITY_TREND_NOTE)

when = query("""SELECT day_of_week, hour, count(*) AS n FROM collision
                WHERE cluster_id = :id AND hour IS NOT NULL GROUP BY 1, 2""", id=hid)
when["day"] = when.day_of_week.map(DAY_OF_WEEK)
with right:
    st.markdown("**When collisions happen**")
    st.altair_chart(alt.Chart(when).mark_rect().encode(
        x=alt.X("hour:O", title="Hour"), y=alt.Y("day:O", sort=DAY_ORDER, title=None),
        color=alt.Color("n:Q", title="Collisions", scale=alt.Scale(scheme="orangered")),
        tooltip=["day", "hour", "n"]), use_container_width=True)

prof = query("""
    SELECT avg((light_conditions IN (4,5,6,7))::int) AS dark, avg((road_surface_conditions = 2)::int) AS wet,
           avg(pedestrian_involved) AS pedestrian, avg(has_bicycle) AS bicycle, avg(has_motorcycle) AS motorcycle,
           avg(has_hgv) AS hgv, avg((junction_detail <> 0)::int) AS junction,
           mode() WITHIN GROUP (ORDER BY speed_limit) AS speed
    FROM collision WHERE cluster_id = :id""", id=hid).iloc[0]
nat = query("""
    SELECT avg((light_conditions IN (4,5,6,7))::int) AS dark, avg((road_surface_conditions = 2)::int) AS wet,
           avg(pedestrian_involved) AS pedestrian, avg(has_bicycle) AS bicycle, avg(has_motorcycle) AS motorcycle,
           avg(has_hgv) AS hgv, avg((junction_detail <> 0)::int) AS junction
    FROM collision""").iloc[0]
st.markdown(f"**Profile of its collisions** (usual speed limit: {int(prof.speed) if pd.notna(prof.speed) else '?'} mph)")
names = {"dark": "In darkness", "wet": "Wet road", "pedestrian": "Pedestrian involved", "bicycle": "Bicycle involved",
         "motorcycle": "Motorcycle involved", "hgv": "HGV involved", "junction": "At a junction"}
profile = pd.DataFrame({"Factor": list(names.values()),
                        "This hotspot": [100 * float(prof[k] or 0) for k in names],
                        "All of GB": [100 * float(nat[k] or 0) for k in names]})
st.altair_chart(alt.Chart(profile.melt("Factor", var_name="Where", value_name="Share (%)")).mark_bar().encode(
    y=alt.Y("Factor:N", title=None, sort=list(names.values())), x=alt.X("Share (%):Q"),
    yOffset=alt.YOffset("Where:N", sort=["This hotspot", "All of GB"]),
    color=alt.Color("Where:N", sort=["This hotspot", "All of GB"],
                    scale=alt.Scale(domain=["This hotspot", "All of GB"], range=["#e15759", "#9ecae9"])),
    tooltip=["Factor", "Where", alt.Tooltip("Share (%):Q", format=".1f")]), use_container_width=True)

if st.button(f"Search all collisions within 500 m of hotspot {hid}", type="primary"):
    ss["search_target"] = (float(h.lat), float(h.lon))
    st.switch_page("views/search.py")
